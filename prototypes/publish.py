"""Publish the Burrow demo using an isolated cloudflared HOME."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
import uuid

from login import detect

domain = os.environ['BURROW_DOMAIN']
hostname = 'test.' + domain
origin = 'http://127.0.0.1:18743'
config = Path.home() / '.cloudflared'


def cli(*args):
    return subprocess.check_output([sys.argv[1], 'tunnel', *args], text=True)


def publish():
    pem = (config / 'cert.pem').read_bytes()
    if detect(pem) != 'Selected domain: ' + domain:
        sys.exit('Expected a login for the configured zone')
    token = json.loads(base64.b64decode(pem.split(b'-----BEGIN ARGO TUNNEL TOKEN-----')[1].split(b'-----END')[0]))
    url = 'https://api.cloudflare.com/client/v4/zones/' + token['zoneID']
    request = urllib.request.Request(url + '/dns_records?name=' + hostname,
                                     headers={'Authorization': 'Bearer ' + token['apiToken']})
    with urllib.request.urlopen(request, timeout=15) as response:
        records = json.load(response)
    if not records['success'] or records['result']:
        sys.exit('DNS check failed or hostname occupied')
    with urllib.request.urlopen(origin, timeout=5) as response:
        if b'Hello from Burrow' not in response.read():
            sys.exit('Unexpected local app')
    state = config / 'tunnel-id'
    if not state.exists():
        cli('create', 'burrow-test-' + uuid.uuid4().hex[:8])
        credentials, = config.glob('*.json')
        state.write_text(str(uuid.UUID(credentials.stem)))
    tunnel = state.read_text()
    path = config / 'config.yml'
    path.write_text(f"""tunnel: {tunnel}
credentials-file: {config / (tunnel + '.json')}
ingress:
  - hostname: {hostname}
    service: {origin}
  - service: http_status:404
""")
    cli('--config', str(path), 'ingress', 'validate')
    cli('route', 'dns', tunnel, hostname)
    print('Published', hostname, flush=True)
    os.execv(sys.argv[1], [sys.argv[1], 'tunnel', '--config', str(path), 'run', tunnel])


if __name__ == '__main__':
    publish()
