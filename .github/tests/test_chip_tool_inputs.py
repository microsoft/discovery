"""Offline worker contracts. No container, solver, agent, or shell entrypoint is run."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch


AGENTS = Path(__file__).resolve().parents[2] / "agents"
LOGIC = AGENTS / "chip-logic-synthesis" / "tools" / "logic-synthesis"
SOC = AGENTS / "chip-hierarchical-soc-integration" / "tools" / "soc-integration"
CDE = "common_design_envelope.json"


def load(directory, name):
    spec = spec_from_file_location(name, directory / (name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WorkerCase(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.input, self.output, self.work = (root / n for n in ("input", "output", "work"))
        for directory in (self.input, self.output, self.work):
            directory.mkdir()
        self.enterContext(patch.dict(os.environ, {"CHIP_WORK_DIR": str(self.work)}))
        for key in ("CHIP_OUTPUT_DIR", "OUTPUT_DIR"):
            os.environ.pop(key, None)

    def use_worker(self, directory, utils_name, *extra):
        modules = {n: load(directory, n) for n in (utils_name, "cde_progress", *extra)}
        self.enterContext(patch.dict(sys.modules, modules))
        self.utils = modules[utils_name]
        self.entry = load(directory, "run")
        self.entry._INPUT_DIR = str(self.input)

    def invoke(self, output, *args):
        # A previous invocation's file must not satisfy this assertion.
        envelope = output / CDE
        self.assertFalse(envelope.exists())
        with patch.object(sys, "argv", ["run.py", *args]), redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as stopped:
            self.entry.main()
        return stopped.exception.code, json.loads(envelope.read_text(encoding="utf-8"))


class SynthesisInputs(WorkerCase):
    def setUp(self):
        super().setUp()
        self.use_worker(LOGIC, "logic_synthesis_utils", "metric_classes")
        self.utils._WORK_DIR = str(self.work)
        os.environ["CHIP_OUTPUT_DIR"] = str(self.output)
        self.rtl = LOGIC.parents[1] / "test-inputs" / "mux2_reg.v"
        self.engine = self.enterContext(patch.object(
            self.utils, "_run_yosys", side_effect=AssertionError("unexpected solver call")))
        self.enterContext(patch.object(self.utils, "_yosys_version", return_value="test-double"))
        self.enterContext(patch.object(self.utils.shutil, "which", return_value="test-double"))

    def test_inline_stays_source(self):
        for source in ("module top; endmodule", self.rtl.read_text(encoding="utf-8")):
            with self.subTest(source=source):
                staged, = self.utils._stage_rtl({"rtl": source})
                self.assertEqual(Path(staged).read_text(encoding="utf-8"), source)

    def test_declared_files_and_rtl_aliases(self):
        rtl = str(self.rtl)
        for params in ({"rtl": rtl}, {"rtl": [rtl]}, {"rtl_files": [rtl]}):
            with self.subTest(field=repr(params)):
                self.assertEqual(self.utils._stage_rtl(params), [rtl])
                self.assertEqual(self.utils._stage_rtl(params), [rtl])
        helper = self.input / "helper.v"
        helper.write_text("module helper; endmodule", encoding="utf-8")
        self.assertEqual(self.utils._stage_rtl({"rtl_files": [str(helper)], "rtl": [rtl]}),
                         [str(helper), rtl])
        self.assertFalse((self.work / "design.v").exists())
        inline, declared = self.utils._stage_rtl({"rtl": "module top; endmodule", "rtl_files": [rtl]})
        self.assertEqual((Path(inline).read_text(encoding="utf-8"), declared), ("module top; endmodule", rtl))

    def test_missing_declared_file_never_synthesizes_a_subset(self):
        for field in ("rtl", "rtl_files"):
            with self.subTest(field=field):
                params = {"scenario": "generic_synth", "top": "mux2_reg",
                          field: [str(self.rtl), str(self.input / "missing.v")]}
                code, result = self.invoke(self.output, json.dumps(params))
                self.assertEqual((code, result["status"], result["validation"]["verdict"]),
                                 (1, "failed", "fail"))
                self.assertIn("missing.v", result["error"])
                self.engine.assert_not_called()
                (self.output / CDE).unlink()

    def test_non_object_and_plain_arg_fail_closed(self):
        (self.input / "params.json").write_text(json.dumps("scenario"), encoding="utf-8")
        code, result = self.invoke(self.output, "not parameters")
        self.assertEqual((code, result["status"], result["validation"]["verdict"]), (1, "failed", "fail"))
        self.assertTrue(result["error"])
        self.assertNotIn("traceback", result)
        self.engine.assert_not_called()

    def test_native_error_remains_failure(self):
        self.engine.side_effect = RuntimeError("stub solver returned nonzero")
        params = {"scenario": "generic_synth", "top": "mux2_reg", "rtl": "ordinary text, not RTL"}
        code, result = self.invoke(self.output, json.dumps(params))
        self.assertEqual((code, result["status"], result["validation"]["verdict"]), (1, "failed", "fail"))
        self.assertIn("stub solver returned nonzero", result["error"])
        self.assertEqual((self.work / "design.v").read_text(encoding="utf-8"), params["rtl"])

    def test_mapping_without_area_budget_is_not_acceptance(self):
        params = json.loads((self.rtl.parent / "params.json").read_bytes())
        params["rtl"] = [str(self.rtl)]
        params["liberty"] = str(self.rtl.parent / Path(params["liberty"]).name)
        params["pdk_binding"]["liberty"][params["corner"]] = params["liberty"]
        (self.input / "params.json").write_text(json.dumps(params), encoding="utf-8")

        def fake_yosys(script, timeout_s):
            self.assertIn(f"read_verilog {self.rtl}", script)
            # Canned solver products, not a mapping result for the shipped design.
            (self.output / "netlist_mapped.v").write_text("module mux2_reg; endmodule", encoding="utf-8")
            return ("Number of cells: 19\nNumber of cells: 3\n"
                    "Chip area for module mux2_reg: 17.5\nDelay = 200.00 ps\n", 0.1)

        self.engine.side_effect = fake_yosys
        code, result = self.invoke(self.output)
        self.engine.assert_called_once()
        self.assertEqual((code, result["status"], result["validation"]["verdict"]),
                         (1, "completed", "not_assessable"))
        self.assertEqual(result["validation"]["execution_verdict_before_acceptance_check"], "pass")
        self.assertFalse(result["progress"]["gate_closed"])
        self.assertIn("area", result["progress"]["not_assessable_families"])
        self.assertEqual(result["results"]["cell_count"]["value"], 3)
        area = result["results"]["cell_area"]
        self.assertEqual((area["value"], area["unit"], area["class"]), (17.5, "um^2", "diagnostic"))
        self.assertEqual(result["signoff_evidence"]["timing_estimate"]["measurement"], "synthesis_estimate")


class SocMounts(WorkerCase):
    def setUp(self):
        super().setUp()
        self.use_worker(SOC, "soc_integration_utils", "pad_connectivity_preflight")
        self.app_input = self.input.parent / "app" / "input"
        self.app_output = self.input.parent / "app" / "outputs"
        self.entry._OUTPUT_DIR = str(self.output)
        self.entry._APP_INPUT_DIR = str(self.app_input)
        self.entry._APP_OUTPUT_DIR = str(self.app_output)
        self.params = json.loads((SOC.parents[1] / "test-inputs" / "params.json").read_bytes())

    def alternate_volumes(self):
        self.app_input.mkdir(parents=True)
        self.app_output.mkdir()

    def assert_topology(self, output, *args):
        code, result = self.invoke(output, *args)
        self.assertEqual((code, result["status"], result["validation"]["verdict"]), (0, "completed", "pass"))
        self.assertEqual(result["pdk_binding"], self.params["pdk_binding"])
        inventory = result["signoff_evidence"]["interface_check"]
        self.assertEqual((inventory["interface_count"], inventory["endpoint_count"],
                          inventory["inconsistent_count"], inventory["under_specified_count"]), (2, 5, 0, 0))
        self.assertEqual({i["interface"]: (i["widths"], i["protocols"], i["clock_domains"])
                          for i in inventory["interfaces"]},
                         {"mem": ([32], ["AXI4"], ["sys"]), "cfg": ([32], ["APB"], ["sys"])})
        self.assertEqual({t["interface"]: (t["topology"], t["initiators"], t["targets"])
                          for t in result["signoff_evidence"]["topology"]},
                         {"mem": ("crossbar_or_noc", 2, 1), "cfg": ("point_to_point", 1, 1)})

    def test_default_mounts(self):
        (self.input / "params.json").write_text(json.dumps(self.params), encoding="utf-8")
        self.assert_topology(self.output)

    def test_explicit_json_still_precedes_the_mounted_file(self):
        (self.input / "params.json").write_text('{"scenario":"interconnect","blocks":[]}', encoding="utf-8")
        self.assert_topology(self.output, json.dumps(self.params))

    def test_alternate_mounts_on_read_only_image_root(self):
        self.alternate_volumes()
        # Preserve a documented /input file reference inside the alternate params file.
        (self.app_input / "binding.json").write_text(json.dumps(self.params["pdk_binding"]), encoding="utf-8")
        params = dict(self.params, pdk_binding=str(self.input / "binding.json"))
        (self.app_input / "params.json").write_text(json.dumps(params), encoding="utf-8")
        with patch.object(os, "rmdir", side_effect=PermissionError), patch.object(os, "symlink", side_effect=PermissionError):
            self.assert_topology(self.app_output, "not JSON; use file mode")
        self.assertEqual(list(self.output.iterdir()), [])

    def test_active_standard_volumes_win_over_alternates(self):
        self.alternate_volumes()
        (self.input / "params.json").write_text(json.dumps(self.params), encoding="utf-8")
        (self.app_input / "params.json").write_text("{}", encoding="utf-8")
        # A same-device Linux bind mount can be empty AND fail os.path.ismount().
        info = b"52 34 8:1 /data/out " + os.fsencode(self.output) + b" rw - ext4 /dev/sda1 rw\n"
        real_open = open

        def mountinfo(path, *args, **kwargs):
            if path == "/proc/self/mountinfo":
                return io.BytesIO(info)
            return real_open(path, *args, **kwargs)

        with patch.object(self.entry, "open", mountinfo, create=True), patch.object(sys, "platform", "linux"), \
                patch.object(os.path, "ismount", return_value=False):
            self.assert_topology(self.output)
        self.assertEqual(list(self.app_output.iterdir()), [])

    def test_alternate_mount_preserves_declared_netlist_path(self):
        self.alternate_volumes()
        (self.app_input / "chip.v").write_text("module top; endmodule", encoding="utf-8")
        params = {"scenario": "pad_connectivity", "mode": "core_only", "netlist_path": str(self.input / "chip.v")}
        (self.app_input / "params.json").write_text(json.dumps(params), encoding="utf-8")
        code, result = self.invoke(self.app_output)
        self.assertEqual((code, result["mode"], result["validation"]["verdict"]), (0, "core_only", "pass"))
        self.assertEqual(result["attempt_capture"]["parameters"], params)

    def test_plain_input_on_alternate_mount_fails_and_keeps_envelope(self):
        self.alternate_volumes()
        (self.app_input / "params.json").write_text(json.dumps(["scenario"]), encoding="utf-8")
        code, result = self.invoke(self.app_output, "not parameters")
        self.assertEqual((code, result["status"], result["validation"]["verdict"]), (1, "failed", "fail"))
        self.assertTrue(result["error"])
        self.assertNotIn("traceback", result)
        self.assertEqual(list(self.output.iterdir()), [])


if __name__ == "__main__":
    unittest.main()