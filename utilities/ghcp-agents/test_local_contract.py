import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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


class CatalogCli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cli = self.root / 'utilities/ghcp-agents/convert_agents.py'
        self.cli.parent.mkdir(parents=True)
        shutil.copyfile(c.__file__, self.cli)
        (self.root / 'agents').mkdir()

    def agent(self, slug):
        folder = self.root / 'agents' / slug
        folder.mkdir()
        (folder / 'agent.yaml').write_text(f'name: {slug}\ninstructions: Print the label.\n', encoding='utf-8')
        return folder

    def run_cli(self, *args, code=0):
        result = subprocess.run([sys.executable, '-I', '-B', str(self.cli), *args], cwd=self.root,
                                capture_output=True, text=True, timeout=30)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        return output

    def snapshot(self):
        # Include directory membership, bytes and write times: even an identical rewrite is a mutation.
        return {p.relative_to(self.root): (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
                for p in self.root.rglob('*')}

    def test_unknown_selection_rejects_the_entire_request(self):
        self.agent('keep')
        before = self.snapshot()
        for args in [('typo',), ('keep', 'typo'), ('--check', 'typo'), ('--check', 'keep', 'typo')]:
            with self.subTest(args=args):
                self.assertIn('Unknown catalog agent(s): typo', self.run_cli(*args, code=2))
                self.assertEqual(self.snapshot(), before)

    def test_late_overwrite_refusal_leaves_prior_output_recoverable(self):
        first = self.agent('alpha') / 'agent.yaml'
        conflict = self.agent('zulu') / 'zulu.agent.md'
        self.run_cli()
        first.write_bytes(b'name: alpha\ninstructions: Second revision.\n')
        conflict.write_bytes(b'My handwritten companion.\n')
        before = self.snapshot()
        for args in [(), ('alpha', 'zulu')]:
            with self.subTest(args=args):
                self.assertIn('Refusing to overwrite', self.run_cli(*args, code=1))
                self.assertEqual(self.snapshot(), before)

        # Removing only the conflict must suffice, even if the earlier source changes again.
        conflict.unlink()
        first.write_bytes(b'name: alpha\ninstructions: Third revision.\n')
        self.run_cli()
        self.assertIn(b'Third revision.', first.with_name('alpha.agent.md').read_bytes())
        self.run_cli('--check')

    def test_late_source_validation_writes_nothing(self):
        first = self.agent('alpha')
        last = self.agent('zulu') / 'agent.yaml'
        self.run_cli()
        (first / 'agent.yaml').write_bytes(b'name: alpha\ninstructions: Changed.\n')
        for bad, reason in [(b'name: alpha\n', 'two agents share the name'), (b'name: [\n', 'ParserError')]:
            with self.subTest(reason=reason):
                last.write_bytes(bad)
                before = self.snapshot()
                self.assertIn(reason, self.run_cli(code=1))
                self.assertEqual(self.snapshot(), before)

    def test_directory_in_place_of_output_or_inventory_writes_nothing(self):
        self.agent('alpha')
        last = self.agent('zulu') / 'zulu.agent.md'
        for path in [last, self.cli.with_name('catalog-companions.json')]:
            with self.subTest(path=path.name):
                path.mkdir()
                before = self.snapshot()
                self.assertIn('Not a regular file', self.run_cli(code=1))
                self.assertEqual(self.snapshot(), before)
                path.rmdir()

    @unittest.skipUnless(sys.platform == 'win32', 'tests the Windows read-only file attribute')
    def test_readonly_output_or_inventory_refuses_without_mutation(self):
        first = self.agent('alpha') / 'agent.yaml'
        last = self.agent('zulu') / 'agent.yaml'
        self.run_cli()
        for src in (first, last):
            src.write_bytes(src.read_bytes().replace(b'Print the label.', b'Print a different label.'))
        for path in (last.with_name('zulu.agent.md'), self.cli.with_name('catalog-companions.json')):
            with self.subTest(path=path.name):
                original_mode = path.stat().st_mode
                path.chmod(stat.S_IREAD)
                try:
                    before = self.snapshot()
                    self.assertIn(path.name, self.run_cli(code=1))
                    self.assertEqual(self.snapshot(), before)
                finally:
                    path.chmod(original_mode)
        self.run_cli()
        self.run_cli('--check')

    def test_late_publish_error_restores_outputs_and_inventory(self):
        first = self.agent('alpha') / 'agent.yaml'
        self.run_cli()
        first.write_bytes(b'name: alpha\ninstructions: Second revision.\n')
        self.agent('beta')  # The batch has both a replacement and a creation before the manifest.
        old = first.with_name('alpha.agent.md')
        new = self.root / 'agents/beta/beta.agent.md'
        inv = self.cli.with_name('catalog-companions.json')
        before = {p: v[0] if v else None for p, v in self.snapshot().items()}
        replace = Path.replace

        def refuse_manifest(temp, dest):
            if dest == inv:
                self.assertIn(b'Second revision.', old.read_bytes())
                self.assertTrue(new.is_file())
                raise PermissionError('simulated publish refusal')
            return replace(temp, dest)

        with patch.object(c, 'ROOT', self.root), patch.object(c, 'AGENTS', self.root / 'agents'), \
             patch.object(sys, 'argv', [str(self.cli)]), patch.object(Path, 'replace', refuse_manifest):
            with self.assertRaisesRegex(SystemExit, 'simulated publish refusal'):
                c.main()
        # A rollback can change mtimes; membership and contents, including the old hashes, must match.
        self.assertEqual({p: v[0] if v else None for p, v in self.snapshot().items()}, before)
        first.write_bytes(b'name: alpha\ninstructions: Third revision.\n')
        self.run_cli()
        self.assertIn(b'Third revision.', old.read_bytes())
        self.run_cli('--check')

    def test_removed_source_full_check_is_read_only(self):
        old = self.agent('retired')
        self.agent('keep')
        self.run_cli()
        (old / 'agent.yaml').unlink()
        before = self.snapshot()
        self.run_cli('--check', 'keep')
        self.assertIn('agents/retired/retired.agent.md', self.run_cli('--check', code=1))
        self.assertEqual(self.snapshot(), before)

    def test_directory_rename_then_single_agent_refresh(self):
        old = self.agent('before')
        self.run_cli('before')
        new = old.rename(old.with_name('after'))  # carries before.agent.md into the new folder
        orphan = new / 'before.agent.md'
        orphan.write_bytes(orphan.read_bytes().replace(b'\n', b'\r\n'))
        (new / 'agent.yaml').write_text('name: after\ninstructions: Print a new label.\n', encoding='utf-8')
        self.run_cli('after')
        self.run_cli('--check', 'after')
        before = self.snapshot()
        self.assertIn('agents/after/before.agent.md', self.run_cli('--check', code=1))
        self.assertEqual(self.snapshot(), before)
        orphan = orphan.rename(new / 'archived.agent.md')  # the filename alone is not the ownership signal
        before = self.snapshot()
        self.assertIn('agents/after/archived.agent.md', self.run_cli(code=1))
        self.assertEqual(self.snapshot(), before)
        orphan.unlink()  # owner's decision, not the converter's
        self.assertIn('catalog-companions.json', self.run_cli('--check', code=1))
        self.run_cli()  # now it can forget the retired catalog entry
        self.run_cli('--check')

    def test_missing_and_handwritten_expected_output_are_not_clobbered(self):
        live = self.agent('example')
        path = live / 'example.agent.md'
        before = self.snapshot()
        self.assertIn('agents/example/example.agent.md', self.run_cli('--check', code=1))
        self.assertEqual(self.snapshot(), before)
        self.run_cli()
        text = path.read_bytes()
        (live / 'agent.yaml').write_text('name: example\ninstructions: A revised label.\n', encoding='utf-8')
        self.run_cli('example')  # a known generated output can still be refreshed normally
        self.assertNotEqual(path.read_bytes(), text)
        path.write_bytes(text.replace(b'Print the label.', b'Handwritten prompt.'))
        before = self.snapshot()
        self.assertIn('agents/example/example.agent.md', self.run_cli('--check', code=1))
        self.assertIn('Refusing to overwrite', self.run_cli('example', code=1))
        self.assertEqual(self.snapshot(), before)

    def test_legacy_root_marker_not_filename_or_project_frontmatter(self):
        live = self.agent('keep')
        self.run_cli()
        wrapper = (live / 'keep.agent.md').read_bytes()
        front, body = wrapper.split(b'\n---\n', 1)
        marker = (b'<!-- Generated by utilities/ghcp-agents/convert_agents.py from '
                  b'agents/retired/agent.yaml. Do not edit by hand. -->\n')
        installed = self.root / '.github/agents'
        installed.mkdir(parents=True)
        (installed / 'keep.agent.md').write_bytes(wrapper)  # byte-identical installed copy is project-owned
        custom = front + b'\n---\n\nMy own instructions. Example:\n' + marker
        (installed / 'batteries-included.agent.md').write_bytes(custom)
        project = self.root / 'consumer/.github/agents'
        project.mkdir(parents=True)
        (project / 'retired.agent.md').write_bytes(front + b'\n---\n' + marker + body)
        handwritten = self.root / 'agents/handwritten'
        handwritten.mkdir()
        (handwritten / 'handwritten.agent.md').write_bytes(custom)  # same conventional name and four fields
        (live / 'extra.agent.md').write_bytes(custom)
        before = self.snapshot()
        self.run_cli('--check')
        self.run_cli()
        self.assertEqual(self.snapshot(), before)

        legacy = installed / 'retired.agent.md'
        legacy.write_bytes((front + b'\n---\n' + marker + body).replace(b'\n', b'\r\n'))
        before = self.snapshot()
        self.run_cli('--check', 'keep')
        output = self.run_cli('--check', code=1)
        self.assertIn('.github/agents/retired.agent.md', output)
        self.assertNotIn('handwritten', output)
        self.assertNotIn('batteries-included', output)
        self.assertNotIn('.github/agents/keep.agent.md', output)
        self.assertEqual(self.snapshot(), before)
