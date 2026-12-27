import json
from pathlib import Path
import plistlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from prototypes import recovery


class RecoveryTest(unittest.TestCase):
    def test_cold_start(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work) / "source"
            config = base / '.cloudflared'
            config.mkdir(parents=True)
            tunnel = str(uuid.uuid4())
            (config / 'tunnel-id').write_text(tunnel)
            (config / (tunnel+'.json')).write_text(json.dumps({'TunnelID': tunnel}))
            ports = []
            with socket.socket() as reserved, socket.socket() as external:
                for sock in (reserved, external):
                    sock.bind(('127.0.0.1', 0))
                    ports.append(sock.getsockname()[1])
                external.listen()
                reserved.close()
                lines = f'tunnel: {tunnel}\ncredentials-file: fake\ningress:\n'
                for label, port in zip(('one', 'two'), ports):
                    lines += f'  - hostname: {label}.example.org\n    service: http://127.0.0.1:{port}\n'
                (config / 'base.yml').write_text(lines + '  - service: http_status:404\n')
                recovery.write(base/'routes.json', dict(config='base.yml', tunnel=tunnel, domain='example.org', apps={}))
                binary = base/'fake'
                binary.write_text('#!/bin/sh\nif [ "$4" = run ]; then exec sleep 12; fi\n')
                binary.chmod(0o700)
                target = Path(work)/'persistent'
                cli = [sys.executable, 'burrow', '--root', str(base), '--binary', str(binary), 'recovery']
                subprocess.run(cli + ['prepare', str(target)], check=True)
                args = plistlib.loads((target/'io.burrow.recovery.plist').read_bytes())['ProgramArguments']
                subprocess.run(args[:-1]+['manage','one.example.org','--',sys.executable,'-m','http.server',
                                         str(ports[0]),'--bind','127.0.0.1','--directory',work],check=True)
                command = """from prototypes import recovery
import runpy
recovery.public_ok=lambda host: True
runpy.run_path('burrow',run_name='__main__')"""
                try:
                    def reconcile():
                        subprocess.run([sys.executable,'-c',command,*args[2:]],check=False)
                        return json.loads((target/'recovery.json').read_text())
                    first = reconcile()
                    time.sleep(.5)
                    second = reconcile()
                    self.assertEqual(first['apps']['one.example.org']['process']['pid'],
                                     second['apps']['one.example.org']['process']['pid'])
                    self.assertTrue(second['apps']['one.example.org']['local'])
                    self.assertEqual(second['apps']['two.example.org']['mode'], 'external')
                    self.assertNotIn('process', second['apps']['two.example.org'])
                finally:
                    import os, signal
                    if (target/'recovery.json').exists():
                        report = json.loads((target/'recovery.json').read_text())
                        for item in [report, *report['apps'].values()]:
                            if 'process' in item:
                                os.killpg(item['process']['pid'], signal.SIGTERM)


class DashboardRecovery(unittest.TestCase):
    def test_boot_health(self):
        from prototypes.recovery_ui import summary
        host = 'app.example.org'
        url = 'http://127.0.0.1:3000'
        plan = {'origin': url, 'argv': ['app']}
        entry = dict(origin=url, plan=plan, local=True, public=True)
        report = dict(boot='old', apps={host: entry})
        with patch('prototypes.recovery_ui.boot_id', return_value='current'):
            def check():
                return summary(({host: plan}, report), host, url)
            self.assertEqual(check(), (True, 'Unchecked'))
            report['boot'] = 'current'
            self.assertEqual(check(), (True, 'Online'))
            entry['local'] = False
            self.assertEqual(check(), (True, 'Local fail'))
            entry['local'], entry['public'] = True, False
            self.assertEqual(check(), (True, 'HTTPS fail'))
            self.assertEqual(summary(({}, report), host, url), (False, 'Unchecked'))
            self.assertEqual(summary(({host: plan}, report), host, url+'1'), (False, 'Unchecked'))
