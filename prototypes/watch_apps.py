"""Sample the three surviving demos concurrently during a route change."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
import time
import sys


def check(host):
    result = subprocess.run(['curl', '-sS', '--max-time', '6', '-w', '%{http_code}',
                             'https://' + host + '/'], capture_output=True)
    ok = result.stdout.endswith(b'200') and (host + ' &middot;').encode() in result.stdout
    print(time.time(), host, 'OK' if ok else 'FAIL', result.returncode, result.stdout[-3:], flush=True)


with ThreadPoolExecutor(max_workers=3) as pool:
    for _ in range(100):
        list(pool.map(check, sys.argv[1:] or ['test.example.com', 'test2.example.com', 'test3.example.com']))
        time.sleep(0.5)
