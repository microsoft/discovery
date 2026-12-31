#!/usr/bin/env python3
"""run.py -- entrypoint wrapper for the Discovery chip tool 'soc-integration'.

PARAMS MODE: single-line JSON via sys.argv[1]. FILE MODE: /input/*.json with a
'scenario' key. Results always written to /output/final_results.json (Common
Design Envelope), even on error.
"""
import html, json, os, sys, traceback

# --- tool-call contract normalization (rec-1) ---
SUPPORTED_SCENARIOS = ['assemble', 'partition_budget', 'interconnect', 'boundary_abstract']
_SCENARIO_HINT = ("Missing or unusable top-level 'scenario' key; params_json must be one JSON "
                  "object with \"scenario\" set to one of: " + ", ".join(SUPPORTED_SCENARIOS) + ". ")
_OBJECT_PARAMS = ("pdk_binding", "deck_vars")


def _normalize_params(p):
    """Accept common caller slips without guessing: nested/aliased scenario and
    object params passed as JSON text or a .json path. Never invents values."""
    import json as _j, os as _o
    if not isinstance(p, dict):
        return p
    if not p.get("scenario"):
        tool = p.get("tool")
        cand = None
        if isinstance(tool, dict) and tool.get("scenario"):
            cand = tool.get("scenario")
        elif p.get("tool.scenario"):
            cand = p.get("tool.scenario")
        else:
            for k in ("mode", "action", "task"):
                if p.get(k) in SUPPORTED_SCENARIOS:
                    cand = p.get(k)
                    break
        if isinstance(cand, str) and cand:
            p = dict(p)
            p["scenario"] = cand
            p.pop("tool.scenario", None)
            if isinstance(tool, dict) and set(tool) <= {"scenario", "name"}:
                p.pop("tool", None)
            print(f"[run.py] normalized scenario alias -> {cand!r}", flush=True)
    for k in _OBJECT_PARAMS:
        v = p.get(k)
        if isinstance(v, str):
            s = v.strip()
            try:
                if s.startswith("{"):
                    p[k] = _j.loads(s)
                    print(f"[run.py] parsed JSON-string {k} into an object", flush=True)
                elif s.lower().endswith(".json"):
                    path = _input_path(s)
                    if not _o.path.isfile(path):
                        continue
                    with open(path, encoding="utf-8-sig") as _fh:
                        p[k] = _j.load(_fh)
                    print(f"[run.py] loaded {k} object from {path}", flush=True)
            except Exception as _e:
                print(f"[run.py] could not coerce {k} to an object: {_e}", flush=True)
    return p
# --- tool-call contract normalization (rec-1) --- end


TOOL = "soc-integration"
_INPUT_DIR, _APP_INPUT_DIR = "/input", "/app/input"
_OUTPUT_DIR, _APP_OUTPUT_DIR = "/output", "/app/outputs"


def log(msg):
    print(f"[run.py:{TOOL}] {msg}", flush=True)


def _clean_arg(arg):
    arg = html.unescape(arg)
    return (arg.replace("\u201c", '"').replace("\u201d", '"')
               .replace("\u2018", "'").replace("\u2019", "'"))


def _mount_dir(standard, alternate):
    """Use the alternate for a missing/empty image directory, not an active standard mount."""
    if (not os.path.isdir(alternate) or os.path.islink(standard)
            or os.path.ismount(standard)):
        return standard
    if not os.path.exists(standard):
        return alternate
    try:
        if os.listdir(standard):
            return standard
    except OSError:
        return standard  # Not an unused directory we can identify.
    # ismount() cannot distinguish a same-filesystem bind mount on Linux. An
    # explicitly mounted but still empty /output belongs to the caller, too.
    if sys.platform == "linux":
        try:
            with open("/proc/self/mountinfo", "rb") as mounts:
                if any(line.split()[4:5] == [os.fsencode(standard)] for line in mounts):
                    return standard
        except OSError:
            pass
    return alternate


def _output_dir():
    # Match the worker's existing output overrides for both writing and readback.
    return (os.environ.get("CHIP_OUTPUT_DIR") or os.environ.get("OUTPUT_DIR")
            or _mount_dir(_OUTPUT_DIR, _APP_OUTPUT_DIR))


def _input_path(value):
    # A params file at /app/input can still refer to /input/<attachment>.
    prefix = _INPUT_DIR + os.sep
    if isinstance(value, str) and value.startswith(prefix):
        return os.path.join(_mount_dir(_INPUT_DIR, _APP_INPUT_DIR), value[len(prefix):])
    return value


def _find_params_file():
    directory = _mount_dir(_INPUT_DIR, _APP_INPUT_DIR)
    for name in ("input.json", "params.json", "parameters.json", "tool_input.json"):
        path = os.path.join(directory, name)
        if os.path.exists(path):
            try:
                with open(path) as f:
                    data = _normalize_params(json.load(f))
                if isinstance(data, dict) and "scenario" in data:
                    return data
            except Exception as e:
                log(f"Error reading {path}: {e}")
    return None


def _authoritative_exit_code(path=None):
    # save_final_results writes common_design_envelope.json; older builds
    # wrote final_results.json. Read whichever exists so the exit code
    # reflects the REAL status (a missing file must never read as success).
    _candidates = ([path] if path else
                   ["/output/common_design_envelope.json", "/output/final_results.json"])
    for _p in _candidates:
        try:
            with open(_p, encoding="utf-8") as stream:
                result = json.load(stream)
            code = 0 if (result.get("status") == "completed" and
                         result.get("validation", {}).get("verdict") in
                         ("pass", "pass_with_caveats", "review")) else 1
            if code:
                print("CDE_JSON=" + json.dumps(result, separators=(",", ":")), flush=True)
            return code
        except Exception:
            continue
    return 1


def run_from_params(params):
    import soc_integration_utils as utils
    output_dir = _output_dir()
    utils.quick_setup(output_dir=output_dir, work_dir="/workdir")
    results = {}
    try:
        results = utils.dispatch(params, resolve_input_path=_input_path)
    except Exception as e:
        results = {"tool": TOOL, "status": "failed", "error": str(e),
                   "validation": {"verdict": "fail", "note": str(e)},
                   "traceback": traceback.format_exc(),
                   "input_parameters": dict(params)}
    finally:
        utils.save_final_results(results)
    if output_dir == "/output":
        return _authoritative_exit_code()
    path = os.path.join(output_dir, "common_design_envelope.json")
    if not os.path.exists(path):
        path = os.path.join(output_dir, "final_results.json")
    return _authoritative_exit_code(path)


def _fail_closed(error, params=None):
    """Always emit a well-formed failed CDE, then exit non-zero.

    Fail-closed contract: a bad or absent argument must never crash the container
    without leaving `/output/final_results.json` (status=failed, verdict=fail,
    non-empty error). Routes through the tool's save_final_results when possible
    (so the results/reports/logs split + SUMMARY are still produced) and falls
    back to a direct minimal write if the utils module itself cannot load."""
    results = {
        "tool": TOOL, "status": "failed",
        "validation": {"verdict": "fail", "note": error},
        "error": error,
    }
    if params is not None:
        results["input_parameters"] = (
            params if isinstance(params, dict) else {"raw": str(params)})
    output_dir = _output_dir()
    try:
        import soc_integration_utils as utils
        utils.quick_setup(output_dir=output_dir, work_dir="/workdir")
        utils.save_final_results(results)
    except Exception as _e:
        try:
            os.makedirs(output_dir, exist_ok=True)
            with open(os.path.join(output_dir, "final_results.json"), "w", encoding="utf-8") as _f:
                json.dump(results, _f, indent=2, default=str)
        except Exception:
            pass
    log("FAIL-CLOSED: " + str(error))
    sys.exit(1)


def main():
    log("=== CHIP SOC-INTEGRATION RUN.PY STARTING ===")
    if len(sys.argv) > 1:
        arg = _clean_arg(sys.argv[1].strip())
        if arg.startswith("{"):
            try:
                params = _normalize_params(json.loads(arg))
                if "scenario" in params:
                    sys.exit(run_from_params(params))
            except json.JSONDecodeError as e:
                log(f"argv[1] JSON parse failed: {e}")
    data = _find_params_file()
    if data is not None:
        sys.exit(run_from_params(data))
    _fail_closed(_SCENARIO_HINT + "No usable params: sys.argv[1] was missing, unparseable, "
                 "or lacked a 'scenario' key, and no /input/*.json params "
                 "file was found. Emitting a fail-closed CDE.")


if __name__ == "__main__":
    main()
