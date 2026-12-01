"""Offline packaging checks; no engine, dependencies or solver required."""

import shlex
import unittest
from pathlib import Path


ENTRY = Path(__file__).resolve().parents[1]
CONTEXT = ENTRY / "tools" / "thermal"


class CatalogBuildContextTests(unittest.TestCase):
    def test_worker_copy_inputs_are_in_catalog_context(self):
        # This worker uses literal shell-form COPY instructions.
        lines = (CONTEXT / "Dockerfile").read_text(encoding="utf-8").splitlines()
        copies = [shlex.split(line) for line in lines if line.lstrip().upper().startswith("COPY ")]
        self.assertTrue(copies, "expected the worker recipe to copy its sources")
        for copy in copies:
            for name in copy[1:-1]:
                with self.subTest(source=name):
                    source = (CONTEXT / name).resolve()
                    self.assertTrue(source.is_relative_to(CONTEXT) and source.exists(), name)

    def test_image_notices_match_the_entry(self):
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            with self.subTest(notice=name):
                self.assertEqual((ENTRY / name).read_bytes(), (CONTEXT / name).read_bytes())

    def test_installer_passes_tool_dir_as_build_context(self):
        installer = (ENTRY / "scripts/install-runtime.ps1").read_text(encoding="utf-8")
        self.assertIn("$tool = Join-Path $entry 'tools/thermal'", installer.splitlines())
        contexts = [line.split()[-1] for line in installer.splitlines()
                    if line.lstrip().startswith("& $selected build ")]
        self.assertEqual(contexts, ["$tool"])


if __name__ == "__main__":
    unittest.main()