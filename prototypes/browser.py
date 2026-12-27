"""Launch a separate Chrome session with one temporary hostname mapping."""
from pathlib import Path
import ipaddress
import re
import subprocess
import tempfile
import secrets
import select
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def proxy_for(host, address):
    path = '/' + secrets.token_hex(16) + '.pac'

    class Proxy(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != path:
                self.send_error(404)
                return
            pac = ('function FindProxyForURL(url, host) { return host === "' + host +
                   '" ? "PROXY 127.0.0.1:' + str(self.server.server_port) + '" : "DIRECT"; }').encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/x-ns-proxy-autoconfig')
            self.send_header('Content-Length', str(len(pac)))
            self.end_headers()
            self.wfile.write(pac)

        def do_CONNECT(self):
            if self.path != host + ':443':
                self.send_error(403)
                return
            with socket.create_connection((address, 443), timeout=10) as upstream:
                self.send_response_only(200)
                self.end_headers()
                self.connection.settimeout(10)
                peers = [self.connection, upstream]
                while True:
                    ready, _, _ = select.select(peers, [], [], 120)
                    if not ready:
                        return
                    for source in ready:
                        data = source.recv(65536)
                        if not data:
                            return
                        destination = upstream if source is self.connection else self.connection
                        destination.sendall(data)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f'http://127.0.0.1:{server.server_port}{path}'


from .verify_dns import lookup, probe


def preview(host, expected=None, headless=False):
    host = host.lower()
    if len(host) > 253 or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', host):
        raise SystemExit('Enter a full hostname without a path or port')
    if not headless and probe(host, expected=expected):
        subprocess.run(['open', 'https://' + host + '/'], check=True)
        return
    chrome = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    if not chrome.exists():
        raise SystemExit('Google Chrome is required for this preview')
    for server in ('1.1.1.1', '8.8.8.8'):
        _, addresses = lookup(server, host, 'A')
        address = next((ip for ip in addresses if ipaddress.IPv4Address(ip).is_global
                        and probe(host, ip, expected)), None)
        if address:
            break
    if not address:
        raise SystemExit('No public IPv4 address passed HTTPS verification')
    server, pac = proxy_for(host, address)
    with server, tempfile.TemporaryDirectory(prefix='burrow-preview-') as profile:
        cmd = [str(chrome), '--user-data-dir=' + profile, '--no-first-run',
               '--no-default-browser-check', '--disable-sync',
               '--proxy-pac-url=' + pac]
        if headless:
            cmd.extend(['--headless', '--dump-dom'])
        print('Opening https://' + host + ' via ' + address, flush=True)
        try:
            result = subprocess.run(cmd + ['https://' + host + '/'], capture_output=headless)
        finally:
            server.shutdown()
        if result.returncode:
            raise SystemExit('Chrome exited with an error')
        if headless:
            if not expected or expected.encode() not in result.stdout:
                raise SystemExit('Expected page missing in Chrome')
            print('Chrome rendered:', expected)
