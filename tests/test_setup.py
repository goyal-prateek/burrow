import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch, Mock
import uuid

from prototypes import setup


class SetupTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.entry = runpy.run_path('burrow')['main']
        self.tunnel = str(uuid.uuid4())
        self.binary = '/fake/cloudflared'

    def cli(self, *commands):
        with patch.object(sys, 'argv', ['burrow', '--root', str(self.home),
                                        '--binary', self.binary, *commands]):
            self.entry()

    def test_first_run_and_publish(self):
        def fake_cli(cmd, **kwargs):
            if cmd[-1] == 'login':
                cert = Path(kwargs['env']['HOME']) / '.cloudflared/cert.pem'
                cert.parent.mkdir()
                cert.write_bytes(b'fake-login')
            if 'create' in cmd:
                dest = Path(cmd[cmd.index('--credentials-file')+1])
                dest.write_text(json.dumps(dict(TunnelID=self.tunnel)))
            return Mock(returncode=0)

        def output(cmd, **kwargs):
            if cmd[0] == 'ps':
                return ''
            return b'fake-login'

        def start(cmd, **kwargs):
            kwargs['stdout'].write(b'Registered tunnel connection')
            kwargs['stdout'].flush()
            return Mock(poll=lambda: None)

        with patch.object(setup, 'detect', return_value='Selected domain: example.org'), \
                patch.object(setup, 'keychain', return_value=self.home/'keychain'), \
                patch('shutil.which', return_value=self.binary), \
                patch.object(subprocess, 'run', side_effect=fake_cli), \
                patch.object(subprocess, 'check_output', side_effect=output), \
                patch.object(subprocess, 'Popen', side_effect=start) as launched:
            self.cli('setup')
            config = self.home / '.cloudflared/config.yml'
            self.assertIn('http_status:404', config.read_text())
            self.assertFalse(list(self.home.rglob('*.pem')))
            running = ' '.join(launched.call_args.args[0])
            with patch.object(subprocess, 'check_output', return_value=running):
                self.cli('setup')
            launched.assert_called_once()
            api = Mock(side_effect=[[], {'id': 'route'}])
            with patch.dict(self.entry.__globals__, dns_client=lambda *args: api,
                            rollout=Mock(), verify=Mock(return_value=0)), self.assertRaises(SystemExit) as exit:
                self.cli('publish', '3000')
            self.assertEqual(exit.exception.code, 0)
            state = json.loads((self.home/'routes.json').read_text())
            self.assertIn('app-3000.example.org', state['apps'])
            self.assertIn('http://127.0.0.1:3000', (config.parent/state['config']).read_text())

    def test_conflicting_state(self):
        (self.home/'.cloudflared').mkdir()
        (self.home/'.cloudflared/tunnel-id').write_text(self.tunnel)
        with patch('shutil.which', return_value=self.binary), self.assertRaisesRegex(ValueError, 'Existing tunnel'):
            self.cli('setup')

    def test_short_names(self):
        self.assertEqual(setup.publish_target('blog', 4000, 'example.org'), ('blog.example.org', 4000))
        self.assertEqual(setup.publish_target('blog.example.org', 4000, 'example.org'), ('blog.example.org', 4000))
        for invalid in ['0', '65536', 'blog']:
            with self.assertRaises(ValueError):
                setup.publish_target(invalid, None, 'example.org')


    def test_timeout_is_retryable(self):
        credentials = self.home / '.cloudflared'
        credentials.mkdir()
        (self.home/'zone').write_text('example.org')
        (credentials/'connector.json').write_text(json.dumps({'TunnelID': self.tunnel}))
        process = Mock(poll=lambda: None)
        with patch('shutil.which', return_value=self.binary), patch.object(subprocess, 'run'), patch.object(subprocess, 'check_output', return_value=''), \
                patch.object(subprocess, 'Popen', return_value=process), patch('time.sleep'), \
                self.assertRaisesRegex(ValueError, 'not ready'):
            self.cli('setup')
        process.terminate.assert_called_once()
        self.assertTrue((self.home / 'routes.json').exists())

    def test_existing_dashboard_uses_saved_zone(self):
        config = self.home / '.cloudflared'
        config.mkdir()
        (config/'tunnel-id').write_text(self.tunnel)
        (config/'updated.yml').write_text('tunnel: '+self.tunnel+'\ningress:\n  - service: http_status:404\n')
        (self.home/'routes.json').write_text(json.dumps(dict(
            config='updated.yml', domain='example.org', apps={}, tunnel=self.tunnel)))
        with patch.object(subprocess, 'check_output', return_value=''), patch.object(
                subprocess, 'run'), patch.object(subprocess, 'Popen') as start:
            start.return_value.poll.return_value = 1
            with self.assertRaisesRegex(ValueError, 'Connector exited'):
                self.cli('setup')
            self.assertIn(str(config/'updated.yml'), start.call_args.args[0])
