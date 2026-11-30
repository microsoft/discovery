"""Documentation regressions only: no numerical imports, solver or installation."""

from __future__ import annotations

import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
SVG = "{http://www.w3.org/2000/svg}"


def section(text: str, heading: str) -> str:
    tail = text.split("## " + heading + "\n", 1)[1]
    return tail.split("\n## ", 1)[0]


class ThermalReadmeTests(unittest.TestCase):
    def setUp(self):
        self.text = README.read_text(encoding="utf-8")

    def test_setup_heading_order_and_prompt_layout(self):
        headings = re.findall(r"^#{2,3} .+$", self.text, re.M)
        expected = ["## Architecture", "## Setup", "## Prerequisites",
            "### Prompt 1 — Acquire and install", "### Prompt 2 — Test the Scientific Researcher workflow",
            "## Configuration", "## Usage"]
        positions = [headings.index(value) for value in expected]
        self.assertEqual(positions, sorted(positions))
        install = self.text.split(expected[3] + "\n", 1)[1].split(expected[4] + "\n", 1)[0]
        self.assertIn("Paste this prompt into your project's chat.", install)
        self.assertIn("> Install **phy-thermal**", install)
        self.assertIn("<summary>Plain text — copy the installation prompt</summary>", install)
        self.assertIn("```text\nInstall phy-thermal", install)

    def test_architecture_has_local_svg_and_correct_thermal_identities(self):
        text = section(self.text, "Architecture")
        for value in ("media/architecture.svg", "Scientific Researcher", "deterministic",
                "discovery-physics-thermal", "discovery_thermal", "discovery-thermal",
                "skills/phy-thermal/phy-thermal.agent.md", "skills/phy-thermal/SKILL.md"):
            self.assertIn(value, text)
        self.assertNotIn("```mermaid", text)
        self.assertNotIn("OpenFOAM", text)
        self.assertEqual(len(re.findall(r"^- ", text, re.M)), 4)

    def test_architecture_svg_is_accessible_inert_and_thermal_specific(self):
        graphic = ET.parse(ROOT / "media/architecture.svg").getroot()
        self.assertEqual(graphic.attrib["viewBox"], "0 0 760 766")
        self.assertEqual(graphic.attrib["role"], "img")
        self.assertTrue(graphic.find(SVG + "title").text)
        self.assertTrue(graphic.find(SVG + "desc").text)
        text = " ".join(graphic.itertext())
        for label in ("Thermal prompt", "phy-thermal agent", "phy-thermal skill",
                "discovery-thermal CLI", "scikit-fem 12.0.2", "Private run record"):
            self.assertIn(label, text)
        for node in graphic.iter():
            self.assertNotIn(node.tag.removeprefix(SVG), {"script", "foreignObject", "image"})
            for name in node.attrib:
                self.assertFalse(name.lower().startswith("on"))
                self.assertFalse(name.endswith("href"))

    def test_two_sample_prompts_have_identical_ascii_downloads(self):
        text = self.text.split("### Two bounded thermal prompts\n", 1)[1].split("## Architecture\n", 1)[0]
        self.assertEqual(len(re.findall(r"^\*\*Thermal prompt [12] —", text, re.M)), 2)
        blocks = re.findall(r"```text\n(.*?)\n```", text, re.S)
        self.assertEqual(len(blocks), 2)
        names = ("01-block-verification.txt", "02-transient-cooling.txt")
        for content, name in zip(blocks, names):
            self.assertTrue(content.isascii())
            self.assertEqual((ROOT / "examples/prompts" / name).read_bytes().decode("ascii").replace("\r\n", "\n"), content + "\n")
            self.assertIn("Start with a proposal only.", content)
            self.assertIn("Fourier and algebraic", content)
            self.assertIn("frozen 1-watt normalization floor", content)

    def test_shared_example_guidance_preserves_approval_results_and_scope_limits(self):
        text = self.text.split("### Two bounded thermal prompts\n", 1)[1].split("## Architecture\n", 1)[0]
        intro = " ".join(text.split("**Thermal prompt 1 —", 1)[0].replace("**", "").split())
        for value in ("authoring-and-verification workflow examples, not claims",
                "current source, installed package, image or Scientific Researcher route has executed them",
                "one execution only after approval",
                "No hidden pilot, extra grid, automatic retry or study is included",
                "marked results container directly under the explicitly selected user project",
                "never under `agents` or acquired source",
                "runtime configuration and signing keys remain in private app data"):
            self.assertIn(value, intro)
        prose = " ".join(text.split())
        self.assertIn("A pass qualifies only the frozen smoke-test scope.", prose)
        self.assertIn("It is not a mesh/time-refinement study.", prose)

    def test_sample_physics_and_scope_are_not_cfd_or_unexecuted_acceptance(self):
        block = (ROOT / "examples/prompts/01-block-verification.txt").read_text(encoding="ascii")
        transient = (ROOT / "examples/prompts/02-transient-cooling.txt").read_text(encoding="ascii")
        for value in ("960 tetrahedra and 275 nodes", "2.18181818 watts", "347.6954545 kelvin",
                "all four lateral faces", "not native measurements"):
            self.assertIn(value, block)
        for value in ("consistent-capacity backward Euler", "100 steps and one execution",
                "including storage", "not a lumped-capacitance replacement", "time-step independence"):
            self.assertIn(value, transient)
        for text in (block, transient):
            self.assertIn("supplied", text)
            self.assertIn("fluid flow", text)
            self.assertIn("contact resistance", text)

    def test_setup_preserves_source_readiness_and_route_gates(self):
        text = self.text.split("## Setup\n", 1)[1].split("## Configuration\n", 1)[0]
        for value in ("only after publication", "approved fork/ref", "normal, non-editable",
                "complete phy-thermal skill folder", "-IncludeAgent", "project-results",
                "terminal-only", "actual application visibility"):
            self.assertIn(value, text)
        self.assertIn("no host-solve fallback", text)
        self.assertIn("Do not run a thermal simulation yet.", text)
        usage = " ".join(section(self.text, "Usage").split())
        self.assertIn("Copied files and application visibility do not prove native Scientific Researcher dispatch", usage)
        self.assertIn("report a route blocker rather than silently substitute a direct CLI job when that native route is requested", usage)

    def test_arbitrary_prompt_heading_has_thermal_scope_not_a_scenario_router(self):
        heading = "### Arbitrary prompts, not a fixed menu of flow families\n"
        self.assertEqual(self.text.count(heading), 1)
        text = self.text.split(heading, 1)[1].split("### Two bounded thermal prompts\n", 1)[0]
        prose = " ".join(text.split())
        for value in ("pre-registered thermal family", "data-only geometry", "new family router",
                "not a closed scenario list", "not weaker acceptance", "not arbitrary executable input",
                "explicit human confirmation", "cannot relax frozen checks"):
            self.assertIn(value, prose)
        self.assertIn("not arbitrary", prose.replace("—not", "not"))

    def test_usage_mirrors_manual_install_results_and_agent_workflow(self):
        text = section(self.text, "Usage")
        for value in ("Start with [installation]", "equivalent manual route",
                r".\scripts\install-runtime.ps1", r".\scripts\install-workspace.ps1",
                "-ProjectPath $project -IncludeAgent", "discovery-thermal.exe",
                "init --project-root $project", "--results-dir $results --cli $dt -- example slab inputs/slab.json",
                "--results-dir $results --cli $dt -- lint inputs/slab.json", "DISCOVERY_THERMAL_RUNS",
                "**Scientific Researcher**", "`phy-thermal` companion", "`final_verdict: ACCEPT`",
                "`live_acceptance: true`", "native integrity verification"):
            self.assertIn(value, text)
        self.assertNotIn("discovery-physics.exe", text)
        self.assertNotIn("DISCOVERY_PHYSICS_RUNS", text)
        self.assertLess(text.index("init --project-root"), text.index("-- example slab"))
        self.assertNotIn("-- execute", text)

    def test_usage_report_manual_status_and_complete_skill_guards_remain(self):
        text = " ".join(section(self.text, "Usage").split())
        for value in ("self-contained HTML", "Both energy closures", "--project-root",
                "--results-dir <existingmarkedresults>", "--slug <newslug>", "--runs-root",
                "outside signed stores", "fresh `reports/v2`", '"status"', '"progress"',
                '"is it still running?"', "read-only snapshot", "no results initialization",
                "periodic monitoring is opt-in", "complete skill folder",
                ".github/skills/phy-thermal/SKILL.md", "Copied files", "route blocker"):
            self.assertIn(value, text)

    def test_all_readme_relative_links_are_entry_local_and_exist(self):
        for target in re.findall(r'!?\[[^\]\n]*\]\(([^\s)]+)\)', self.text):
            parsed = urlsplit(target)
            if parsed.scheme or not parsed.path:
                continue
            path = (ROOT / unquote(parsed.path)).resolve()
            self.assertTrue(path.is_relative_to(ROOT.resolve()), target)
            self.assertTrue(path.exists(), target)


if __name__ == "__main__":
    unittest.main()