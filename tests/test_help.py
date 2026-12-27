"""Exercise the installed command shape without contacting Cloudflare."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class HelpTests(unittest.TestCase):
    def run_cli(self, *args):
        cli = Path(__file__).resolve().parents[1] / 'burrow'
        return subprocess.run([str(cli), *args], text=True, capture_output=True,
                              env=dict(os.environ, BURROW_HOME=str(self.home)))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name) / 'unused'

    def test_reference(self):
        result = self.run_cli('help')
        self.assertEqual(result.returncode, 0, result.stderr)
        for flag in ('--root', '--binary', '--config', '--domain', '--expect', '--wait',
                     '--cpu', '--ram', '--storage', '--directory', '--docker', '--cwd', '--container'):
            self.assertIn(flag, result.stdout)
        for topic in ('setup', 'list', 'demo', 'publish', 'remove', 'open', 'check', 'resources',
                      'recovery prepare', 'recovery manage', 'recovery detach',
                      'recovery run', 'recovery status'):
            self.assertIn('burrow ' + topic, result.stdout)
        self.assertFalse(self.home.exists())

    def test_topic_matches_native_help(self):
        for topic in [('publish',), ('resources',), ('recovery', 'manage')]:
            result = self.run_cli('help', *topic)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, self.run_cli(*topic, '--help').stdout)
        self.assertFalse(self.home.exists())

    def test_unknown_topic(self):
        result = self.run_cli('help', 'recovery', 'missing')
        self.assertEqual(result.returncode, 2)
        self.assertIn('burrow help', result.stderr)
