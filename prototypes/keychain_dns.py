"""Run with the private prototype directory and cloudflared path as arguments."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

from login import detect
import base64
import json
import urllib.request
import urllib.error
import re


root = Path(sys.argv[1]).resolve()
binary = sys.argv[2]
config = root / '.cloudflared'
domain = os.environ['BURROW_DOMAIN']
helper = [str(root / 'keychain'), 'read', domain]
source = config / 'cert.pem'
if source.exists():
    pem = source.read_bytes()
    if detect(pem) != 'Selected domain: ' + domain:
        sys.exit('Unexpected zone')
    subprocess.run([str(root / 'keychain'), 'save', domain], input=pem, check=True)
    if subprocess.check_output(helper) != pem:
        sys.exit('Keychain verification failed')
    source.unlink()
    print("Verified Keychain import and removed source certificate.", flush=True)
    os.execv(sys.executable, [sys.executable, "-B", *sys.argv])

credential = subprocess.check_output(helper)
if detect(credential) != 'Selected domain: ' + domain:
    sys.exit('Cannot verify saved zone')
label = sys.argv[3]
if not re.fullmatch(r'test[2-4]?', label):
    sys.exit('Expected a demo hostname')
hostname = label + '.' + domain
token = json.loads(base64.b64decode(credential.split(b'-----BEGIN ARGO TUNNEL TOKEN-----')[1].split(b'-----END')[0]))
url = 'https://api.cloudflare.com/client/v4/zones/' + token['zoneID']
request = urllib.request.Request(url + '/dns_records?name=' + hostname,
                                 headers={'Authorization': 'Bearer ' + token['apiToken']})
try:
    with urllib.request.urlopen(request, timeout=15) as response:
        records = json.load(response)
except urllib.error.HTTPError as error:
    sys.exit(f'DNS preflight failed: HTTP {error.code}')
if not records['success']:
    sys.exit('Cloudflare DNS lookup failed')
if records['result']:
    sys.exit('DNS conflict: ' + hostname)
print('Available:', hostname, flush=True)
if '--check-only' in sys.argv:
    sys.exit(0)
with tempfile.TemporaryDirectory(dir=root) as work:
    cert = Path(work) / 'cert.pem'
    with open(cert, 'xb', opener=lambda path, flags: os.open(path, flags, 0o600)) as output:
        output.write(credential)
    tunnel = (config / 'tunnel-id').read_text().strip()
    subprocess.run([binary, 'tunnel', '--origincert', str(cert), 'route', 'dns',
                    tunnel, hostname], check=True, env=dict(os.environ, HOME=work))

from verify_dns import verify

sys.exit(verify(hostname, wait=20))
