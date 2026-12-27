import os
"""Add the second demo hostname after the two-app connector is ready."""
from pathlib import Path
import subprocess
import sys
import urllib.request

from login import detect

config = Path.home() / '.cloudflared'
certificate = config / 'cert.pem'
domain = os.environ['BURROW_DOMAIN']
hostname = 'test2.' + domain
if detect(certificate.read_bytes()) != 'Selected domain: ' + domain:
    sys.exit('Unexpected domain')
with urllib.request.urlopen('http://127.0.0.1:18744/', timeout=5) as response:
    if b'Hello from the second app' not in response.read():
        sys.exit('Unexpected local app')
tunnel = (config / 'tunnel-id').read_text().strip()
# Default route dns behavior refuses to overwrite an existing record.
subprocess.run([sys.argv[1], 'tunnel', 'route', 'dns', tunnel, hostname], check=True)
certificate.unlink()
