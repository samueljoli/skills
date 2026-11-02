import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/cli_guidelines.py'
FIXTURE = ROOT / 'fixtures/synthetic_guidelines.md'
spec = importlib.util.spec_from_file_location('guides', SCRIPT)
guides = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guides)


class ParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = FIXTURE.read_text(encoding='utf8')
        cls.index = guides.build_index(cls.text)

    def test_parses_sections_and_rules(self):
        self.assertGreaterEqual(len(self.index['chunks']), 20)
        self.assertIn('the-basics', {c['anchor'] for c in self.index['chunks']})
        self.assertIn('output', {c['anchor'] for c in self.index['chunks']})
        self.assertTrue(all(c['start_line'] <= c['end_line'] for c in self.index['chunks']))
        self.assertTrue(all(c['url'] == 'https://clig.dev/#' + c['anchor'] for c in self.index['chunks']))

    def test_rule_ids_stable(self):
        first = [c['id'] for c in self.index['chunks']]
        second = [c['id'] for c in guides.build_index(self.text)['chunks']]
        self.assertEqual(first, second)
        self.assertEqual(len(first), len(set(first)))

    def test_no_sections_in_fenced_code(self):
        source = '# Command Line Interface Guidelines\n## Guidelines {#guidelines}\n### Help {#help}\n**Real rule.** Good.\n```markdown\n### Fake {#fake}\n**Other fake.** Not a heading.\n```\n' + '\n'.join('**Extra %d rule.** Good.' % i for i in range(12))
        chunks = guides.build_index(source)['chunks']
        self.assertTrue(all(c['anchor'] != 'fake' for c in chunks))

    def test_search_targets_interactivity(self):
        results = guides.rank(self.index, 'non tty interactive prompt', 'interactivity')[:3]
        self.assertIn('interactivity', [c['anchor'] for _, c in results])

    def test_raw_hash(self):
        self.assertEqual(self.index['source_sha256'], hashlib.sha256(self.text.encode()).hexdigest())


class CLITests(unittest.TestCase):
    def test_help_exit_code(self):
        p = subprocess.run([sys.executable, str(SCRIPT), '--help'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertIn('sync', p.stdout)

    def test_local_sync_and_commands(self):
        # Use a temp copy so this test never mutates the distributable cache.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'scripts').mkdir()
            (root / 'scripts/cli_guidelines.py').write_text(SCRIPT.read_text(encoding='utf-8'))
            script = root / 'scripts/cli_guidelines.py'
            cmd = lambda *a: subprocess.run([sys.executable, str(script), *a], capture_output=True, text=True)
            unavailable = cmd('search', 'hello')
            self.assertEqual(unavailable.returncode, 2)
            self.assertIn('sync', unavailable.stderr)
            synced = cmd('sync', '--source', str(FIXTURE), '--json')
            self.assertEqual(synced.returncode, 0, synced.stderr)
            self.assertGreater(json.loads(synced.stdout)['chunk_count'], 10)
            result = cmd('search', 'prompt from noninteractive job', '--topic', 'interactivity', '--max-chars', '2200', '--json')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertLessEqual(len(result.stdout.strip()), 2200)
            self.assertIn('interactivity', [x['section'].lower() for x in json.loads(result.stdout)['results']])
            found = json.loads(result.stdout)['results'][0]
            one = cmd('get', found['id'])
            self.assertEqual(one.returncode, 0, one.stderr)
            self.assertIn('https://clig.dev/', one.stdout)
            full = cmd('full')
            self.assertIn('## Guidelines', full.stdout)
            self.assertNotIn('This small synthetic fixture', full.stdout)
            self.assertEqual(cmd('full', '--all').stdout, FIXTURE.read_text())
            stats = cmd('stats')
            self.assertEqual(json.loads(stats.stdout)['reviewer_guidelines_chars'], len(full.stdout))
            self.assertEqual(json.loads(stats.stdout)['full_source_chars'], len(cmd('full', '--all').stdout))
            too_small = cmd('get', 'interactivity', '--max-chars', '110')
            self.assertEqual(too_small.returncode, 2)
            self.assertIn('increase', too_small.stderr)

    def test_input_validation(self):
        p = subprocess.run([sys.executable, str(SCRIPT), 'search', 'bad', '--limit', '0'], capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('positive', p.stderr)

if __name__ == '__main__':
    unittest.main()
