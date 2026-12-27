"""Per-route resource budgets and verified Docker limits."""
import fcntl
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit


def command(*args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=10)
    if result.returncode:
        raise ValueError(result.stderr.strip() or 'Command failed: ' + args[0])
    return result.stdout.strip()


def listener(url):
    origin = urlsplit(url)
    if origin.hostname not in ('127.0.0.1', 'localhost') or not origin.port:
        raise ValueError('Requires a loopback HTTP service')
    pids = command('lsof', '-nP', f'-iTCP:{origin.port}', '-sTCP:LISTEN', '-t').split()
    if len(set(pids)) != 1:
        raise ValueError('Cannot identify one listener')
    return pids[0]


def usage(url, directory=None):
    pid = listener(url)
    cpu, rss = command('ps', '-p', pid, '-o', '%cpu=,rss=').split()
    values = [float(cpu) / 100, int(rss) / 1024, None]
    if directory:
        values[2] = int(command('du', '-sk', directory).split()[0]) / 1024
    return pid, values


def container(name, url):
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]*', name) or not shutil.which('docker'):
        raise ValueError('Provide a Docker container name and install Docker')
    import os
    endpoint = os.getenv('DOCKER_HOST') or command('docker', 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}')
    if not endpoint.startswith('unix://'):
        raise ValueError('Requires a local Docker socket')
    info = json.loads(command('docker', 'inspect', '--type', 'container', name))[0]
    port = str(urlsplit(url).port)
    if not info['State']['Running'] or not any(
            key.endswith('/tcp') and binding['HostPort'] == port
            and binding['HostIp'] in ('127.0.0.1', '0.0.0.0')
            for key, bindings in info['NetworkSettings']['Ports'].items()
            for binding in bindings or []):
        raise ValueError('Container does not serve this port')
    return info


def read(root):
    file = root / 'resources.json'
    return json.loads(file.read_text()) if file.exists() else {}


def settings(root, host, url):
    item = read(root).get(host, {})
    return item if item.get('origin') == url else {}


def save(root, host, url, values, directory='', docker=''):
    cpu, ram, storage = [float(v or 0) for v in values]
    if not all(math.isfinite(n) and n >= 0 for n in (cpu, ram, storage)):
        raise ValueError('Enter nonnegative numbers')
    if not ram.is_integer() or not storage.is_integer():
        raise ValueError('RAM and storage require whole MiB')
    if directory:
        path = Path(directory).expanduser().resolve()
        if not path.is_dir():
            raise ValueError('Data directory missing')
        directory = str(path)
    if storage and not directory:
        raise ValueError('Choose a data directory for storage alerts')
    with (root / 'resources.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read(root)
        item = dict(origin=url, values=[cpu, int(ram), int(storage)], directory=directory, docker=docker)
        if docker:
            info = container(docker, url)
            if cpu < .01 or ram < 6:
                raise ValueError('Docker requires at least 0.01 CPU and 6 MiB RAM')
            item['id'] = info['Id']
            previous = data.get(host, {}).get('id')
            if previous and previous != item['id']:
                raise ValueError('Container identity changed')
            command('docker', 'update', '--cpus', str(cpu), '--memory', f'{int(ram)}m',
                    '--memory-swap', f'{int(ram)}m', item['id'])
        else:
            if data.get(host, {}).get('id'):
                raise ValueError('Existing Docker limits require a container')
            listener(url)
        data[host] = item
        tmp = root / 'resources.tmp'
        tmp.write_text(json.dumps(data, indent=2))
        tmp.replace(root / 'resources.json')
    return item


def describe(item, url):
    limits = item.get('values', [0, 0, 0])
    if item.get('docker'):
        info = container(item['docker'], url)
        if info['Id'] != item['id']:
            raise ValueError('Container identity changed')
        stats = json.loads(command('docker', 'stats', '--no-stream', '--format', '{{json .}}', item['id']))
        current = [stats['CPUPerc'], stats['MemUsage'].split('/')[0], None]
        if item['directory']:
            current[2] = int(command('du', '-sk', item['directory']).split()[0]) / 1024
        return ['Container: ' + item['docker'], 'CPU: ' + current[0] + ' / ' + str(limits[0]) +
                ' cores cap', 'RAM: ' + current[1] + ' / ' + str(limits[1]) + ' MiB cap',
                metric('Storage', current[2], limits[2], 'MiB')]
    pid, current = usage(url, item.get('directory'))
    return ['Listener PID ' + pid + '  ·  Usage alerts only'] + [
        metric(name, value, limit, unit) for name, value, limit, unit in
        zip(('CPU', 'RAM', 'Storage'), current, limits, ('cores', 'MiB', 'MiB'))]


def metric(name, value, limit, unit):
    if value is None:
        return name + ': choose a data directory'
    suffix = f' / {limit:g} {unit} alert' if limit else ' · alert off'
    return f'{name}: {value:.2f} {unit}' + suffix + ('  OVER' if limit and value >= limit else '')
