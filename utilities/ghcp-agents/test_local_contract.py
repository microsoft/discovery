import re
import tempfile
import unittest
from pathlib import Path

import yaml
import convert_agents as c


class LocalContract(unittest.TestCase):
    def test_catalog_wrappers(self):
        for folder in sorted(c.AGENTS.iterdir()):
            source = folder / 'agent.yaml'
            if not source.is_file():
                continue
            wrapper = folder / (folder.name + '.agent.md')
            contexts = sorted(folder.glob('tools/*/Dockerfile'))
            rows = [(p.parent.name.lower() + ':latest', p.parent.relative_to(c.ROOT).as_posix()) for p in contexts]
            pattern = r'^\| `([^`]+)` \| `([^`]+)` \|$'
            body = wrapper.read_text('utf8').split('\n---\n', 1)[1]
            prefix, body = body.split('\n---\n', 1) if rows else ('', body)
            self.assertEqual(re.findall(pattern, prefix, re.M), rows, folder.name)
            instructions = yaml.safe_load(source.read_bytes()).get('instructions') or '(No instructions defined in agent.yaml.)'
            self.assertEqual(body.strip('\n'), instructions.strip('\n'), folder.name)

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'discovery_catalog/example'
            tool = folder / 'tools/Printer'
            tool.mkdir(parents=True)
            (tool / 'Dockerfile').touch()
            (tool / 'tool.yaml').write_text('name: different')
            (folder / 'agent.yaml').write_text('name: Example\ndescription: >\n  First line\n  second line\ninstructions: |\n  Print the label.\n')
            _, text = c.render(folder, root)
            _, front, body = text.split('---', 2)
            self.assertEqual(yaml.safe_load(front), {'name': 'Example', 'description': 'First line', 'argument-hint': 'Query or input for the Example agent', 'user-invocable': True})
            self.assertIn('| `printer:latest` | `discovery_catalog/example/tools/Printer` |', body)
            for newline in ('\n', '\r\n'):
                self.assertEqual(re.sub(r'^\s*#\s*Container image bootstrap.*?\r?\n---\r?\n', '', body.replace('\n', newline), flags=re.S).strip(), 'Print the label.')
            (tool / 'Dockerfile').unlink()
            (folder / 'mcp').mkdir()
            self.assertTrue(c.needs_connector(folder))
            self.assertEqual(c.render(folder, root)[1].split('---', 2)[2].strip(), 'Print the label.')

    def test_project_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ('.github/agents/example.agent.md', 'discovery_catalog/example/tests/inputs/example.txt'):
                p = root / rel
                c.stage(root, p, b'original', [])
                owned = []
                c.stage(root, p, b'original', owned)
                with self.assertRaises(FileExistsError):
                    c.stage(root, p, b'replacement', owned)
                self.assertEqual((owned, p.read_bytes()), ([], b'original'))
            with self.assertRaises(ValueError):
                c.stage(root, root / '../outside', b'', [])