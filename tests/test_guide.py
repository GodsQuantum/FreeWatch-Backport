"""Keep the numbered reader journey and commands aligned across languages."""
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = [ROOT / 'README.md', ROOT / 'docs/README.en.md', ROOT / 'docs/README.zh-CN.md']


class GuideTests(unittest.TestCase):
    def test_steps_and_commands(self):
        blocks = []
        for path in GUIDES:
            text = path.read_text(encoding='utf-8')
            self.assertEqual(re.findall(r'^## ([1-8])\. ', text, re.M), list('12345678'))
            blocks.append(re.findall(r'```sh\n(.*?)\n```', text, re.S))
        self.assertEqual(len(blocks[0]), 14)
        self.assertEqual(blocks[0], blocks[1])
        self.assertEqual(blocks[0], blocks[2])
        for command in blocks[0]:
            subprocess.run(['sh', '-n'], input=command, text=True, check=True)

    def test_navigation_and_assets(self):
        for path in GUIDES:
            text = path.read_text(encoding='utf-8')
            for target in re.findall(r'(?:href|src)="([^"#]+)"', text):
                if '://' not in target:
                    self.assertTrue((path.parent / target).is_file(), (path, target))
        self.assertIn('../README.md', (ROOT / 'docs/README.fr.md').read_text())

    def test_documented_cli(self):
        command = [sys.executable, '-B', str(ROOT / 'freewatch.py')]
        version = subprocess.check_output(command + ['--version'], text=True).strip()
        self.assertEqual(version, '5.3.0')
        for sub in ('status', 'check', 'apply', 'restore'):
            subprocess.run(command + [sub, '--help'], stdout=subprocess.DEVNULL, check=True)


if __name__ == '__main__':
    unittest.main()
