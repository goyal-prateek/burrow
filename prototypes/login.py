"""Run with python3 prototypes/login.py [path-to-cloudflared]."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request


def detect(pem):
    block = pem.split(b'-----BEGIN ARGO TUNNEL TOKEN-----')[1].split(b'-----END')[0]
    data = json.loads(base64.b64decode(block))
    zone = data.get('zoneID', '')
    if not re.fullmatch('[a-fA-F0-9]{32}', zone):
        return 'Login returned no usable zone ID.'
    request = urllib.request.Request(
        'https://api.cloudflare.com/client/v4/zones/' + zone,
        headers={'Authorization': 'Bearer ' + data['apiToken']})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.load(response)['result']
    except urllib.error.HTTPError as error:
        return f'Zone ID detected. Domain lookup returned HTTP {error.code}.'
    if result['id'] != zone or result['account']['id'] != data['accountID']:
        return 'Zone or account mismatch.'
    return 'Selected domain: ' + result['name']


def main():
    with tempfile.TemporaryDirectory(prefix='burrow-') as home:
        env = dict(os.environ, HOME=home)
        binary = sys.argv[1] if len(sys.argv) > 1 else 'cloudflared'
        subprocess.run([binary, 'tunnel', 'login'], env=env, check=True, timeout=300)
        print(detect((Path(home) / '.cloudflared/cert.pem').read_bytes()))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        sys.exit('Login or lookup failed: ' + type(error).__name__)
