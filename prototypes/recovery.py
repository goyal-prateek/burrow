"""Opt-in restart recovery for a local Burrow tunnel."""
import concurrent.futures
import fcntl
import json
import os
from pathlib import Path
import plistlib
import pwd
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit
import uuid

from .tui import routes, origin_ok, public_ok


def options(parser):
    actions = parser.add_subparsers(dest='operation', required=True, metavar='OPERATION', title='Operations')
    init = actions.add_parser('prepare', help='Copy tunnel runtime files to a new durable directory')
    init.add_argument('destination', type=Path)
    manage = actions.add_parser('manage', help='Register a startup command or a local container')
    manage.add_argument('host')
    manage.add_argument('--cwd', type=Path, default=Path.cwd(), help='Working directory for the native command')
    manage.add_argument('--container', help='Existing Docker container name or ID')
    manage.add_argument('command', nargs='*', help='Executable and arguments after --')
    actions.add_parser('detach', help='Stop future launches and leave the app running').add_argument('host')
    actions.add_parser('run', help='Start missing managed apps and check every route')
    actions.add_parser('status', help='Show the latest recovery report')
    return actions


def write(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def prepare(root, binary, state, lines, destination):
    dest = destination.expanduser().absolute()
    if dest == root or dest.is_relative_to(root):
        raise ValueError('Choose a new independent directory')
    binary = Path(shutil.which(binary) or binary).resolve(strict=True)
    tunnel = state['tunnel']
    credentials = tunnel + '.json'
    source = root / '.cloudflared' / credentials
    if json.loads(source.read_text())['TunnelID'] != tunnel:
        raise ValueError('Mismatched tunnel credentials')
    config = dest / '.cloudflared'
    updated = []
    for line in lines:
        if line.startswith('credentials-file:'):
            line = 'credentials-file: ' + json.dumps(str(config / credentials)) + '\n'
        updated.append(line)
    if sum(line.startswith('credentials-file:') for line in lines) != 1:
        raise ValueError('Expected one credentials path')
    dest.mkdir(mode=0o700, parents=True)
    try:
        config.mkdir(mode=0o700)
        shutil.copyfile(source, config / credentials)
        (config / credentials).chmod(0o600)
        (config / 'tunnel-id').write_text(tunnel)
        (config / state['config']).write_text(''.join(updated))
        write(dest / 'routes.json', state)
        shutil.copy2(binary, dest / 'cloudflared')
        subprocess.run([str(dest / 'cloudflared'), 'tunnel', '--config',
                        str(config / state['config']), 'ingress', 'validate'], check=True)
        job = dict(Label='io.burrow.recovery', UserName=pwd.getpwuid(os.getuid()).pw_name,
                   ProgramArguments=[sys.executable, str(Path(__file__).resolve().parents[1] / 'burrow'),
                                     '--root', str(dest), '--binary', str(dest / 'cloudflared'),
                                     'recovery', 'run'],
                   EnvironmentVariables={'HOME': str(Path.home()), 'PATH': os.environ['PATH']},
                   RunAtLoad=True, StartInterval=60, StandardErrorPath=str(dest / 'recovery.log'),
                   StandardOutPath=str(dest / 'recovery.log'))
        (dest / 'io.burrow.recovery.plist').write_bytes(plistlib.dumps(job))
    except BaseException:
        shutil.rmtree(dest)
        raise
    print('Prepared', dest, '· launchd job inactive')


def identity(pid):
    return subprocess.run(['ps', '-p', str(pid), '-o', 'lstart=,command='],
                          capture_output=True, text=True).stdout.strip()


def launch(root, name, argv, cwd):
    with (root / (name + '.log')).open('ab') as log:
        proc = subprocess.Popen(argv, cwd=cwd, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log)
    return {'pid': proc.pid, 'identity': identity(proc.pid)}


def restore(root, name, spec, last, url=None):
    if url:
        origin = urlsplit(url)
        if origin.hostname != '127.0.0.1' or not origin.port:
            raise ValueError('Only loopback ports can be managed')
        with socket.socket() as sock:
            sock.settimeout(1)
            if sock.connect_ex((origin.hostname, origin.port)) == 0:
                return 'port occupied', last
    if last.get('identity') and identity(last['pid']) == last['identity']:
        return 'running', last
    if time.time() < last.get('retry', 0):
        return 'retry pending', last
    attempt = last.get('attempt', 0) + 1
    record = dict(attempt=attempt, retry=time.time() + min(60 * 2**min(attempt-1, 4), 900))
    try:
        if 'container' in spec:
            subprocess.run(['docker', 'start', spec['container']], check=True,
                           timeout=15, capture_output=True)
        else:
            record.update(launch(root, name, spec['argv'], spec['cwd']))
        return 'started', record
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc), record


def run(args, root, state, lines, lock):
    action = args.operation
    if action == 'prepare':
        prepare(root, args.binary, state, lines, args.destination)
        return
    path = root / 'managed.json'
    managed = json.loads(path.read_text()) if path.exists() else {}
    apps = dict(routes(lines))
    report = root / 'recovery.json'
    if action == 'status':
        print(report.read_text() if report.exists() else 'No recovery run yet')
        return
    if action in ('manage', 'detach'):
        host = args.host.lower()
        if host not in apps:
            raise ValueError('Unknown route')
        if action == 'detach':
            managed.pop(host, None)
        elif args.container:
            if args.command:
                raise ValueError('Choose a command or a container')
            from .resources import container
            managed[host] = dict(container=container(args.container, apps[host])['Id'], origin=apps[host])
        else:
            if not args.command or not args.cwd.is_dir():
                raise ValueError('Supply a working directory and executable after --')
            executable = shutil.which(args.command[0], path=os.environ['PATH'])
            if not executable:
                raise ValueError('Executable missing')
            managed[host] = dict(argv=[str(Path(executable).absolute()), *args.command[1:]],
                                 cwd=str(args.cwd.absolute()), origin=apps[host])
        write(path, managed)
        print(host, 'managed' if host in managed else 'external')
        return

    runtime = (root / 'recovery.lock').open('a')
    fcntl.flock(runtime, fcntl.LOCK_EX | fcntl.LOCK_NB)
    previous = json.loads(report.read_text()) if report.exists() else {}
    config = root / '.cloudflared' / state['config']
    command = [args.binary, 'tunnel', '--config', str(config), 'run', state['tunnel']]
    processes = subprocess.check_output(['ps', '-axo', 'command='], text=True).splitlines()
    from .recovery_ui import boot_id
    boot = boot_id()
    if boot != previous.get('boot'):
        previous = {}
    result = {'boot': boot, 'time': time.time(), 'config': config.name, 'apps': {}}
    if any(line.endswith(' run ' + state['tunnel']) and ' tunnel ' in line
           and line != ' '.join(command) for line in processes):
        raise ValueError('Another connector uses this tunnel. Stop it before switching homes.')
    if ' '.join(command) in processes:
        result['connector'] = 'running'
    else:
        result['connector'], result['process'] = restore(
            root, 'connector', dict(argv=command, cwd=root), previous.get('process', {}))
    for host, url in apps.items():
        spec = managed.get(host)
        entry = result['apps'][host] = {'origin': url, 'mode': 'external'}
        if spec and spec['origin'] == url:
            entry['mode'] = 'managed'
            entry['plan'] = spec
            old = previous.get('apps', {}).get(host, {})
            last = old.get('process', {}) if old.get('plan') == spec else {}
            entry['startup'], entry['process'] = restore(root, host, spec, last, url)
    write(report, result)
    lock.close()

    def health(host):
        entry = result['apps'][host]
        for key, fn, arg in [('local', origin_ok, entry['origin']), ('public', public_ok, host)]:
            try:
                entry[key] = fn(arg)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                entry[key] = str(exc)
        if entry['local'] is True and 'process' in entry:
            entry['process'].pop('attempt', None)
            entry['process'].pop('retry', None)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(health, apps))
    write(report, result)
    for host, entry in result['apps'].items():
        print(host, entry['mode'], entry.get('startup', ''), 'local', entry['local'], 'public', entry['public'])
    if any(item['local'] is not True or item['public'] is not True for item in result['apps'].values()):
        sys.exit(2)
