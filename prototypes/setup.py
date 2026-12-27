"""First-run setup for one Cloudflare-managed zone and locally managed tunnel."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import uuid

from .login import detect


def keychain(root):
    helper = root / 'keychain'
    if helper.is_file():
        return helper
    bundled = Path(__file__).resolve().parents[1] / 'keychain'
    if bundled.is_file():
        return bundled
    if not shutil.which('swiftc'):
        raise ValueError('Install the Xcode command line tools with xcode-select --install')
    subprocess.run(['swiftc', str(Path(__file__).with_name('keychain.swift')), '-o', str(helper)],
                   check=True)
    return helper


def sign_in(binary, helper, domain):
    print('1/3  Select your Cloudflare domain in the browser.', flush=True)
    with tempfile.TemporaryDirectory(prefix='burrow-login-') as home:
        env = dict(os.environ, HOME=home)
        env.pop('TUNNEL_ORIGIN_CERT', None)
        subprocess.run([binary, 'tunnel', 'login'], env=env, check=True, timeout=300)
        cert = Path(home) / '.cloudflared/cert.pem'
        pem = cert.read_bytes()
        result = detect(pem)
        if not result.startswith('Selected domain: '):
            raise ValueError(result)
        selected = result.removeprefix('Selected domain: ').lower()
        if domain and selected != domain.lower():
            raise ValueError('Selected zone differs from --domain')
        saved = subprocess.run([str(helper), 'save', selected], input=pem, capture_output=True)
        if saved.returncode:
            raise ValueError('Keychain save failed. Check for an existing Burrow entry for ' + selected)
        if subprocess.check_output([str(helper), 'read', selected]) != pem:
            raise ValueError('Keychain verification failed')
        return selected


def create(binary, helper, domain, config):
    print('2/3  Creating a private tunnel for ' + domain, flush=True)
    pem = subprocess.check_output([str(helper), 'read', domain])
    if detect(pem) != 'Selected domain: ' + domain:
        raise ValueError('Keychain zone mismatch')
    output = config / 'connector.json'
    with tempfile.TemporaryDirectory(prefix='burrow-create-') as home:
        cert = Path(home) / 'cert.pem'
        cert.write_bytes(pem)
        cert.chmod(0o600)
        subprocess.run([binary, 'tunnel', '--origincert', str(cert), 'create',
                        '--credentials-file', str(output), 'burrow-' + uuid.uuid4().hex[:10]],
                       check=True, stdout=subprocess.DEVNULL, env=dict(os.environ, HOME=home))


def prepare(root, binary, domain, save):
    config = root / '.cloudflared'
    config.mkdir(mode=0o700, exist_ok=True)
    zone = root / 'zone'
    if not zone.exists():
        if any(config.iterdir()):
            raise ValueError('Existing tunnel files found. Restore routes.json before continuing.')
        zone.write_text(sign_in(binary, keychain(root), domain))
    selected = zone.read_text().strip()
    if domain and domain.lower() != selected:
        raise ValueError('Another zone is already connected')
    credentials = config / 'connector.json'
    if not credentials.exists():
        create(binary, keychain(root), selected, config)
    credentials.chmod(0o600)
    tunnel = str(uuid.UUID(json.loads(credentials.read_text())['TunnelID']))
    target = config / (tunnel + '.json')
    if target.exists() and target.read_bytes() != credentials.read_bytes():
        raise ValueError('Existing connector credentials differ')
    if not target.exists():
        os.link(credentials, target)
    (config / 'tunnel-id').write_text(tunnel)
    initial = config / 'config.yml'
    content = (f'tunnel: {tunnel}\ncredentials-file: {json.dumps(str(target))}\n'
               'ingress:\n  - service: http_status:404\n')
    if initial.exists() and initial.read_text() != content:
        raise ValueError('Refusing to overwrite an existing config.yml')
    initial.write_text(content)
    state = dict(tunnel=tunnel, domain=selected, config=initial.name, apps={})
    save(root / 'routes.json', state)
    credentials.unlink(missing_ok=True)
    return state


def setup(root, binary, domain, save):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / 'routes.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = root / 'routes.json'
        print('Burrow · Cloudflare setup')
        if path.exists():
            state = json.loads(path.read_text())
            if domain and state['domain'] != domain.lower():
                raise ValueError('This home already uses ' + state['domain'])
        else:
            if not shutil.which(binary):
                raise ValueError('Install cloudflared with brew install cloudflared and retry burrow setup')
            state = prepare(root, binary, domain, save)
        config = root / '.cloudflared' / state['config']
        tunnel = str(uuid.UUID(state['tunnel']))
        if (root / '.cloudflared/tunnel-id').read_text().strip() != tunnel:
            raise ValueError('Tunnel ID mismatch')
        if not config.is_file():
            raise ValueError('Missing active tunnel configuration: ' + str(config))
        print('3/3  Checking the connector for ' + state['domain'], flush=True)
        cmd = [binary, 'tunnel', '--config', str(config), 'run', tunnel]
        running = subprocess.check_output(['ps', '-axo', 'command='], text=True).splitlines()
        if ' '.join(cmd) not in running:
            if any(' tunnel ' in line and line.endswith(' run ' + tunnel) for line in running):
                raise ValueError('Another connector is using this tunnel. Check BURROW_BIN.')
            subprocess.run(cmd[:-2] + ['ingress', 'validate'], check=True)
            log = root / 'setup.log'
            with log.open('wb') as stream:
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stream,
                                        stderr=stream, start_new_session=True)
            for _ in range(100):
                if proc.poll() is not None:
                    raise ValueError('Connector exited. See ' + str(log))
                if 'Registered tunnel connection' in log.read_text():
                    break
                time.sleep(.25)
            else:
                proc.terminate()
                raise ValueError('Tunnel not ready. See ' + str(log) + ' and retry burrow setup')
        print('Connected zone:', state['domain'])
        print('Publish a local HTTP server with burrow publish 3000')
        print('Or choose a hostname with burrow publish blog 3000')


def publish_target(name, port, domain):
    if port is None:
        if not re.fullmatch('[0-9]{1,5}', name):
            raise ValueError('Use burrow publish PORT or burrow publish NAME PORT')
        port = int(name)
        name = 'app-' + str(port)
    if not 1 <= port <= 65535:
        raise ValueError('Expected a port from 1 to 65535')
    if '.' not in name:
        name += '.' + domain
    return name.lower(), port
