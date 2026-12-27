"""Read-only checks for public HTTPS, system resolution and network DNS."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import re
import socket
import subprocess
import sys
import time


def lookup(server, host, kind):
    cmd = ['dig', '@' + server, '+tries=1', '+time=2', '+noall', '+comments',
           '+answer', host + '.', kind]
    result = subprocess.run(cmd, capture_output=True, text=True)
    status = re.search(r'status: (\w+)', result.stdout)
    if not status:
        return 'unavailable', []
    addresses = []
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) == 5 and fields[2:4] == ['IN', kind]:
            addresses.append(str(ipaddress.ip_address(fields[4])))
    return status.group(1), addresses


def network_dns(host):
    # dig bypasses the macOS system cache. Scoped VPN resolvers may differ.
    config = subprocess.check_output(['scutil', '--dns'], text=True)
    default = config.split('resolver #2')[0]
    servers = re.findall(r'nameserver\[\d+\] : (\S+)', default)
    for server in servers:
        answers = []
        for kind in ('A', 'AAAA'):
            status, addresses = lookup(server, host, kind)
            answers.append((status, addresses))
            print(server, kind, status, *addresses)
        if any(status == 'NXDOMAIN' for status, _ in answers):
            if any(addresses for _, addresses in answers):
                print('Inconsistent network DNS: one address family denies the name.')
            else:
                print('Network DNS reports the hostname missing. A Mac flush cannot clear that server.')


def probe(host, address=None, expected=None):
    cmd = ['curl', '-fsS', '--max-time', '8']
    if address:
        target = f'[{address}]' if ':' in address else address
        cmd.extend(['--resolve', f'{host}:443:{target}'])
    response = subprocess.run(cmd + ['https://' + host + '/'], capture_output=True)
    return response.returncode == 0 and (expected is None or expected.encode() in response.stdout)


def verify(host, expected=None, wait=0):
    if len(host) > 253 or not all(re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', part)
                                 for part in host.split('.')):
        raise SystemExit('Invalid hostname')
    deadline = time.monotonic() + wait
    delay = 1
    with ThreadPoolExecutor(max_workers=4) as pool:
        while True:
            queries = [(server, kind) for server in ('1.1.1.1', '8.8.8.8') for kind in ('A', 'AAAA')]
            results = list(pool.map(lambda pair: lookup(pair[0], host, pair[1]), queries))
            addresses = []
            for (server, kind), (status, ips) in zip(queries, results):
                print('Public DNS', server, kind, status, *ips)
                addresses.extend(ips)
            if any(pool.map(lambda ip: probe(host, ip, expected), dict.fromkeys(addresses))):
                print('Public HTTPS OK')
                break
            if time.monotonic() >= deadline:
                print('Public verification pending. Local lookup deferred.')
                return 1
            time.sleep(max(0, min(delay, deadline - time.monotonic())))
            delay = min(delay * 2, 8)

    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        print('Mac DNS:', sorted({entry[4][0] for entry in addresses}))
    except socket.gaierror as error:
        print('Mac DNS:', error)
        network_dns(host)
        print('Public HTTPS works. Local DNS unavailable. Retry with ./burrow check', host)
        return 2
    if not probe(host, expected=expected):
        print('Mac DNS resolved but local HTTPS failed.')
        return 2
    print('Local HTTPS OK')
    return 0


def add_options(parser):
    parser.add_argument('host')
    parser.add_argument('--expect', help='Required text in the HTTPS response')
    parser.add_argument('--wait', type=int, default=0, help='Public verification retry window in seconds')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    add_options(parser)
    args = parser.parse_args()
    sys.exit(verify(args.host, args.expect, args.wait))
