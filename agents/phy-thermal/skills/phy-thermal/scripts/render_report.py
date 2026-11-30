"""Offline thermal evidence presentation; never solve, assess, finalize or install.

Only installed-CLI status, verify and study-status are permitted. Native stores
are inputs, not destinations. No numerical packages, external solver code, keys,
external assets or supplied SVG markup are imported or copied.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import itertools
import json
import math
import os
import stat
import subprocess
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from types import ModuleType

_policy_file = Path(__file__).resolve().with_name("project_results.py")
if not _policy_file.is_file():
    raise FileNotFoundError("The complete phy-thermal skill must include scripts/project_results.py")
results_policy = ModuleType("phy_thermal_report_results_policy")
results_policy.__file__ = str(_policy_file)
exec(compile(_policy_file.read_text(encoding="utf-8"), str(_policy_file), "exec"), results_policy.__dict__)

MAX_JSON = 8 * 1024 * 1024
MAX_RECORDS = 64
MAX_FIELD_NODES = 250000
MAX_FIELD_CELLS = 500000
MAX_PLOT_NODES = 1000
MAX_PLOT_CELLS = 1200
INSPECTIONS = frozenset({"status", "verify", "study-status"})
FILES = ("report.html", "evidence-snapshot.json", "report-receipt.json")
INSPECTION_ERRORS = (OSError, ValueError, RuntimeError, subprocess.SubprocessError)


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def formatted(value: object) -> str:
    if isinstance(value, (dict, list, tuple)) or value is None or isinstance(value, bool):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    return str(value)


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON value is not evidence: {value}")


def _json_object(text: str) -> dict:
    result = json.loads(text, parse_constant=_reject_constant)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON evidence object")
    return result


def read_json_artifact(path: Path, limit: int = MAX_JSON) -> tuple[dict, str]:
    """Return the record and SHA-256 of the SAME bounded, stable file read."""
    path = results_policy.lexical(path)
    # Read a selected JSON artifact, never enumerate an operator directory or
    # follow a key/credential path disguised as an optional presentation input.
    if (path.suffix.casefold() != ".json"
            or any(p.casefold() in {"keys", ".ssh", ".gnupg"} for p in path.parts)
            or path.stem.casefold() in {"key", "private-key", "private_key", "credentials", "secrets"}):
        raise ValueError("Select a data-only JSON artifact, not keys or credentials")
    results_policy.no_links(path, Path(path.anchor))
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise ValueError("Evidence input must be an unlinked regular JSON file")
    if info.st_size > limit:
        raise ValueError("JSON input exceeds the bounded report read limit")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if (not os.path.samestat(info, opened) or not stat.S_ISREG(opened.st_mode)
                or opened.st_nlink > 1 or opened.st_size > limit):
            raise ValueError("Evidence file changed while opening it")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    if len(data) > limit:
        raise ValueError("JSON input exceeds the bounded report read limit")
    results_policy.no_links(path, Path(path.anchor))
    current = path.lstat()
        # Windows path-stat ctime is creation time while handle-stat ctime can be
        # metadata-change time. Compare portable content metadata across APIs;
        # compare ctime only within the SAME API, where its semantics are stable.
    if (not os.path.samestat(opened, current) or current.st_nlink > 1
            or any((entry.st_size, entry.st_mtime_ns) != (opened.st_size, opened.st_mtime_ns)
               for entry in (info, after, current))
            or after.st_ctime_ns != opened.st_ctime_ns or current.st_ctime_ns != info.st_ctime_ns):
        raise ValueError("Evidence file changed during the bounded read")
    return _json_object(data.decode("utf-8-sig")), hashlib.sha256(data).hexdigest()


def read_json(path: Path, limit: int = MAX_JSON) -> dict:
    return read_json_artifact(path, limit)[0]


def inside(base: Path, relative: str) -> Path:
    candidate = PurePosixPath(relative)
    if (not relative or "\\" in relative or ":" in relative or candidate.is_absolute()
            or ".." in candidate.parts):
        raise ValueError("Asset path must be a contained relative path")
    base = results_policy.lexical(base).resolve(strict=True)
    path = results_policy.lexical(base / relative)
    results_policy.no_links(path, base)
    resolved = path.resolve()
    if not resolved.is_relative_to(base):
        raise ValueError("Asset resolves outside its source directory")
    return resolved


def resolve_cli(explicit: str | None = None) -> str:
    return results_policy.cli_path(explicit)


def native(cli: str, root: Path, operation: str, identifier: str) -> dict:
    if operation not in INSPECTIONS:
        raise ValueError("Report generation only permits read-only native inspection")
    results_policy.valid_identifier(identifier)
    env = os.environ.copy()
    env["DISCOVERY_THERMAL_RUNS"] = str(root)
    process = subprocess.run([cli, operation, identifier], env=env, capture_output=True,
                             text=True, encoding="utf-8", timeout=600, check=False)
    if len(process.stdout.encode("utf-8")) > MAX_JSON:
        raise ValueError("Native inspection response exceeds the report limit")
    result = _json_object(process.stdout)
    identity = "study_id" if operation == "study-status" else "run_id"
    if identity in result and result[identity] != identifier:
        raise ValueError("Native inspection returned a different record identifier")
    # A failed integrity audit is evidence to retain, not a packaging exception.
    failed_verification = operation == "verify" and result.get("ok") is False
    if (process.returncode or result.get("error")) and not failed_verification:
        raise RuntimeError(f"Native {operation} inspection failed; no execution or repair was attempted")
    return result


def assessment(status: dict) -> dict:
    value = status.get("assessment")
    return value if isinstance(value, dict) else {}


def check_records(value: object) -> list[dict]:
    if isinstance(value, dict):
        return [({"id": name, **record} if isinstance(record, dict)
                 else {"id": name, "record": record}) for name, record in value.items()]
    if isinstance(value, list):
        return [record if isinstance(record, dict) else {"record": record} for record in value]
    return []


def final_label(item: dict) -> str:
    status, verification = item.get("status", {}), item.get("verification", {})
    if not isinstance(status, dict) or not isinstance(verification, dict):
        return "UNKNOWN"
    after_assets = item.get("verification_after_assets", verification)
    verified = status.get("verified")
    if (verification.get("ok") is not True or verified is False
            or not isinstance(after_assets, dict) or after_assets.get("ok") is not True
            or item.get("asset_integrity") is False
            or (isinstance(verified, dict) and verified.get("ok") is False)):
        return "UNVERIFIED"
    final = status.get("final")
    if not isinstance(final, dict):
        return "NOT FINAL" if final is None else "UNKNOWN"
    verdict = final.get("final_verdict")
    if verdict == "ACCEPT":
        current = assessment(status)
        checks = check_records(current.get("checks"))
        if (final.get("live_acceptance") is True and current.get("verdict") == "ACCEPT"
                and current.get("live_acceptance") is True
                and status.get("live_acceptance") is not False
                and not current.get("unresolved")
                and ("checks" not in current or isinstance(current["checks"], (dict, list)))
                and all(check.get("state") == "PASS" for check in checks)):
            return "ACCEPT"
        return "UNKNOWN"
    return verdict if isinstance(verdict, str) and verdict in {"REJECT", "INCONCLUSIVE", "CORRECT_AND_RERUN"} else "UNKNOWN"


def _finite(value: object) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _sample_indexes(total: int, maximum: int) -> list[int]:
    if total <= maximum:
        return list(range(total))
    return [i * (total - 1) // (maximum - 1) for i in range(maximum)]


def temperature_svg(fields: dict, run_id: str) -> dict | None:
    """Draw only bounded literal nodal samples, never extrapolate a temperature.

    The native verifier owns journal/output pin validation. The renderer reads
    only the fixed output/fields.json artifact after that audit and fingerprints
    its bytes separately. Supplied temperature.svg is never opened or embedded.
    """
    points, temperatures, cells = fields.get("points"), fields.get("T"), fields.get("cells")
    if (not isinstance(points, list) or not 2 <= len(points) <= MAX_FIELD_NODES
            or not isinstance(temperatures, list) or len(temperatures) != len(points)
            or not isinstance(cells, list) or not 1 <= len(cells) <= MAX_FIELD_CELLS
            or fields.get("converged") is not True):
        return None
    if not isinstance(points[0], list) or len(points[0]) not in (1, 2, 3):
        return None
    dimensions = len(points[0])
    if (any(not isinstance(p, list) or len(p) != dimensions or not all(_finite(v) for v in p)
            for p in points) or not all(_finite(t) for t in temperatures)):
        return None
    for cell in cells:
        if (not isinstance(cell, list) or len(cell) != dimensions + 1
                or any(type(i) is not int or not 0 <= i < len(points) for i in cell)
                or len(set(cell)) != len(cell)):
            return None
    lower = [min(p[axis] for p in points) for axis in range(dimensions)]
    spans = [max(p[axis] for p in points) - lower[axis] for axis in range(dimensions)]
    if any(not math.isfinite(s) for s in spans) or not any(s > 0 for s in spans):
        return None
    axes = sorted(range(dimensions), key=lambda a: spans[a], reverse=True)[:2]
    low, high = min(temperatures), max(temperatures)
    extent = high - low
    if not math.isfinite(extent):
        return None

    def project(point):
        x = 70 + 760 * ((point[axes[0]] - lower[axes[0]]) / spans[axes[0]])
        y = (280 - 170 * ((point[axes[1]] - lower[axes[1]]) / spans[axes[1]])
             if len(axes) > 1 and spans[axes[1]] > 0 else 195)
        return x, y

    node_indexes = _sample_indexes(len(points), MAX_PLOT_NODES)
    cell_indexes = _sample_indexes(len(cells), MAX_PLOT_CELLS)
    drawing = []
    for index in cell_indexes:
        for a, b in itertools.combinations(cells[index], 2):
            x1, y1 = project(points[a])
            x2, y2 = project(points[b])
            drawing.append(f'<path d="M{x1:.2f},{y1:.2f} L{x2:.2f},{y2:.2f}" stroke="#344b65" stroke-width="0.7"/>')
    for index in node_indexes:
        x, y = project(points[index])
        ratio = (temperatures[index] - low) / extent if extent else 0.5
        red, blue = round(45 + 195 * ratio), round(235 - 170 * ratio)
        drawing.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="rgb({red},145,{blue})"/>')
    unit = fields.get("temperature_unit", "units unavailable")
    length_unit = fields.get("length_unit", "units unavailable")
    stamp = fields.get("time_s")
    time_label = f"{stamp} s" if _finite(stamp) else "unavailable"
    caption = f"T [{formatted(unit)}] · source run {run_id} · recorded field time {time_label}"
    projection = "/".join("xyz"[axis] for axis in axes)
    sampling = (f"Nodal samples {len(node_indexes)}/{len(points)}; cell outlines {len(cell_indexes)}/{len(cells)}. "
                f"{dimensions}D projected on {projection} [{formatted(length_unit)}]; not a slice; aspect adjusted.")
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 390" role="img" '
           'aria-label="Recorded numerical temperature samples, illustrative only">'
           '<rect width="900" height="390" rx="16" fill="#10233d"/>'
           f'<text x="30" y="34" fill="#eff6ff" font-family="sans-serif" font-size="16">{esc(caption)}</text>'
           '<text x="30" y="61" fill="#bbd3ec" font-family="sans-serif" font-size="13">Recorded numerical nodal field · illustrative, not acceptance evidence</text>'
           + "".join(drawing)
           + f'<text x="30" y="328" fill="#eff6ff" font-family="sans-serif" font-size="14">Recorded T range: {esc(low)} to {esc(high)} [{esc(formatted(unit))}]</text>'
           f'<text x="30" y="355" fill="#bbd3ec" font-family="sans-serif" font-size="12">{esc(sampling)}</text>'
           '</svg>')
    return {"svg": svg, "caption": caption, "sampling": sampling, "nodes": len(points),
            "cells": len(cells), "sampled_nodes": len(node_indexes), "sampled_cells": len(cell_indexes),
            "field": "T", "temperature_unit": unit, "length_unit": length_unit,
            "time_s": stamp, "converged": fields.get("converged")}


def geometry_svg(bundle: dict) -> str | None:
    """Literal tensor-domain extents, without BC/initial/guessed temperatures."""
    problem = bundle.get("problem")
    mesh = problem.get("mesh") if isinstance(problem, dict) else None
    if not isinstance(mesh, dict) or mesh.get("kind", "tensor") != "tensor":
        return None
    axes = mesh.get("axes")
    if not isinstance(axes, list) or not 1 <= len(axes) <= 3:
        return None
    for axis in axes:
        if (not isinstance(axis, list) or not 2 <= len(axis) <= 10001
                or not all(_finite(x) for x in axis)
                or any(b <= a for a, b in zip(axis, axis[1:]))):
            return None
    bounds = "; ".join(f"{name}: {axis[0]} to {axis[-1]} m" for name, axis in zip("xyz", axes))
    if len(axes) == 1:
        drawing = '<path d="M140 185 H760"/><circle cx="140" cy="185" r="5"/><circle cx="760" cy="185" r="5"/>'
    elif len(axes) == 2:
        drawing = '<rect x="160" y="100" width="580" height="160"/>'
    else:
        drawing = ('<path d="M160 140 H650 V270 H160 Z M160 140 L240 90 H730 V220 L650 270 '
                   'M650 140 L730 90 M160 270 L240 220 H730 M240 90 V220"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 370" role="img" '
            'aria-label="Input tensor-domain schematic, NOT a simulation">'
            '<rect width="900" height="370" rx="16" fill="#10233d"/>'
            '<text x="30" y="35" fill="#eff6ff" font-family="sans-serif" font-size="17">Input tensor-domain schematic · NOT a simulation</text>'
            '<text x="30" y="63" fill="#bbd3ec" font-family="sans-serif" font-size="13">No simulated temperature; material interfaces not shown; projection/aspect adjusted</text>'
            f'<g stroke="#8ed8eb" stroke-width="2" fill="none">{drawing}</g>'
            f'<text x="30" y="330" fill="#bbd3ec" font-family="sans-serif" font-size="13">{esc(bounds)}</text></svg>')


def _members(status: dict) -> tuple[list[tuple[str, str]], list[str]]:
    members = status.get("members")
    if isinstance(members, (dict, list)) and len(members) > MAX_RECORDS:
        raise ValueError("Study exceeds the bounded report member limit")
    entries = members.items() if isinstance(members, dict) else enumerate(members) if isinstance(members, list) else []
    found, notes = [], []
    for name, member in entries:
        if isinstance(member, str):
            identifier = member
        elif isinstance(member, dict):
            identifier = next((member[k] for k in ("leaf_run", "leaf_run_id", "run_id", "run") if k in member), None)
        else:
            identifier = None
        try:
            results_policy.valid_identifier(identifier)
        except ValueError:
            notes.append(f"Member {name}: no usable current native run identifier; original member record retained.")
        else:
            found.append((str(name), identifier))
    if not isinstance(members, (dict, list)):
        notes.append("No usable member collection was returned; no members were inferred.")
    if len(found) > MAX_RECORDS:
        raise ValueError("Study exceeds the bounded report member limit")
    return found, notes


def _optional_record(root: Path, identifier: str, relative: str, notes: list[str]) -> dict:
    try:
        return read_json(inside(root, identifier + "/" + relative))
    except INSPECTION_ERRORS as exc:
        notes.append(f"Optional {relative} unavailable or refused ({type(exc).__name__}); no substitute was generated.")
        return {}


def _fields_pin(status: dict, verification: dict) -> str | None:
    # When a native response supplies an explicit file digest, enforce it in
    # addition to the CLI's journal audit. Never infer a digest from editable
    # convenience files or read keys to reimplement native authentication.
    for record in (verification, status, status.get("verified"), status.get("runtime")):
        if isinstance(record, dict) and "fields_sha256" in record:
            value = record["fields_sha256"]
            if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
                raise ValueError("Native fields digest is malformed")
            return value
    return None


def collect(cli: str, root: Path, run_ids: list[str], study_ids: list[str]) -> dict:
    if len(run_ids) > MAX_RECORDS or len(study_ids) > MAX_RECORDS:
        raise ValueError("Too many selected native records for one report")
    studies, identifiers = [], list(run_ids)
    for sid in dict.fromkeys(study_ids):
        results_policy.valid_identifier(sid)
        notes = []
        try:
            current = native(cli, root, "study-status", sid)
        except INSPECTION_ERRORS as exc:
            current = {}
            notes.append(f"study-status unavailable ({type(exc).__name__}); assessment remains UNKNOWN.")
        members, member_notes = _members(current)
        notes.extend(member_notes)
        identifiers.extend(rid for _, rid in members)
        recorded = current.get("assessment")
        stale = False
        if isinstance(recorded, dict) and "members" in recorded:
            assessed_members, _ = _members(recorded)
            stale = dict(assessed_members) != dict(members)
            if stale:
                notes.append("Recorded assessment members differ from current leaves; it is not a current study conclusion.")
        studies.append({"study_id": sid, "status": current, "assessment": recorded,
                        "assessment_stale": stale, "members": members, "notes": notes})
    if len(set(identifiers)) > MAX_RECORDS:
        raise ValueError("Selected study leaves exceed the bounded report run limit")
    runs = []
    for rid in dict.fromkeys(identifiers):
        results_policy.valid_identifier(rid)
        notes = []
        try:
            verification = native(cli, root, "verify", rid)
        except INSPECTION_ERRORS as exc:
            verification = {"ok": None, "inspection_error": type(exc).__name__}
            notes.append("Integrity inspection unavailable; verification is UNKNOWN, not passed.")
        try:
            status = native(cli, root, "status", rid)
        except INSPECTION_ERRORS as exc:
            status = {}
            notes.append(f"Native status unavailable ({type(exc).__name__}); no verdict or measurements were inferred.")
        item = {"run_id": rid, "verification": verification, "status": status,
                "contract": status.get("contract"), "plan": status.get("plan"),
                "image": None, "geometry": None, "notes": notes}
        status_verified = status.get("verified")
        if (verification.get("ok") is True and status_verified is not False
                and not (isinstance(status_verified, dict) and status_verified.get("ok") is False)):
            source_bundle = _optional_record(root, rid, "bundle.json", notes)
            item["geometry"] = geometry_svg(source_bundle)
            if not isinstance(item["contract"], dict):
                item["contract"] = source_bundle.get("contract")
            if not isinstance(item["plan"], dict):
                item["plan"] = _optional_record(root, rid, "plan.json", notes)
            image, field_digest = None, None
            item["error_indicators"] = _optional_record(root, rid, "output/error-indicators.json", notes)
            try:
                expected = _fields_pin(status, verification)
                path = inside(root, rid + "/output/fields.json")
                fields, field_digest = read_json_artifact(path)
                if expected is not None and field_digest != expected:
                    item["asset_integrity"] = False
                    raise ValueError("Native fields do not match their recorded digest")
                image = temperature_svg(fields, rid)
                if image is not None and assessment(status).get("solver_invoked") is not False:
                    image.update(source=f"{rid}/output/fields.json", sha256=field_digest,
                                 explicit_native_digest=expected)
                else:
                    image = None
                    notes.append("No usable converged numerical temperature field; no solution image was fabricated.")
            except INSPECTION_ERRORS as exc:
                notes.append(f"Temperature field unavailable or refused ({type(exc).__name__}); supplied SVG was not used.")
            # Fence ALL native asset reads (including bundle/plan fallbacks).
            # A second failed/unavailable audit must not leave the first PASS
            # as the report's current acceptance authority.
            try:
                after = native(cli, root, "verify", rid)
            except INSPECTION_ERRORS as exc:
                after = {"ok": None, "inspection_error": type(exc).__name__}
            item["verification_after_assets"] = after
            if after.get("ok") is not True or item.get("asset_integrity") is False:
                item["geometry"] = None
                item["error_indicators"] = None
                notes.append("Asset integrity or verification changed/unknown during collection; native images withheld.")
            elif image is not None:
                try:
                    if read_json_artifact(path)[1] != field_digest:
                        raise ValueError("Field bytes changed during the native integrity audit")
                except INSPECTION_ERRORS:
                    item["asset_integrity"] = False
                    item["geometry"] = None
                    notes.append("Temperature field changed or became unavailable during verification; image withheld.")
                else:
                    item["image"] = image
        else:
            notes.append("Native assets were not read because source integrity is unverified.")
        item["label"] = final_label(item)
        runs.append(item)
    return {"runs": runs, "studies": studies}


def table(headings: list[str], rows: list[list[object]]) -> str:
    return ('<div class="table-scroll"><table><thead><tr>'
            + "".join(f'<th scope="col">{esc(h)}</th>' for h in headings)
            + '</tr></thead><tbody>'
            + "".join('<tr>' + "".join(f'<td>{esc(formatted(v))}</td>' for v in row) + '</tr>' for row in rows)
            + '</tbody></table></div>')


def _pre(value: object) -> str:
    return '<pre>' + esc(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)) + '</pre>'


def _tone(label: str) -> str:
    return "good" if label == "ACCEPT" else "bad" if label in {"REJECT", "FAIL"} else "warn"


def _metric_scope(name: str) -> str:
    if name.startswith("error."):
        return "Advisory residual/jump indicator; not an error bound, GCI or acceptance ruling"
    if "fourier" in name or name in {"energy.imbalance_W", "energy.imbalance_relative", "energy.max_imbalance_relative", "energy.outward_W"}:
        return "Independent constitutive-gradient flux / closure"
    if "reaction" in name or "algebraic" in name:
        return "Assembled reaction / storage closure (not independent gradient flux)"
    if ".law_" in name:
        return "Prescribed boundary-law flux (not independent gradient flux)"
    return "Recorded metric; see native source"


def render(data: dict, title: str, blocked: str | None = None,
           bundle: dict | None = None) -> str:
    runs, studies = data["runs"], data["studies"]
    labels = [final_label(item) for item in runs]
    accepted = labels.count("ACCEPT")
    if blocked:
        heading = "BLOCKED · NOT RUN" if not runs and not studies else "BLOCKED · EXISTING EVIDENCE RETAINED"
        conclusion = blocked
    elif len(runs) == 1:
        heading = labels[0]
        conclusion = f"Native run {runs[0]['run_id']}: {heading}. This presentation cannot upgrade its frozen contract or verification."
    else:
        heading = "VERIFIED FINAL RUNS" if runs and accepted == len(runs) else "REVIEW REQUIRED"
        conclusion = f"{accepted} of {len(runs)} selected runs have verified final and live acceptance. No campaign acceptance or winning design is inferred."
    gallery = []
    for item in runs:
        image = item.get("image")
        if isinstance(image, dict) and image.get("svg") and len(gallery) < 2:
            gallery.append('<figure>' + image["svg"] + f'<figcaption>{esc(image["caption"])}<br>{esc(image["sampling"])}'
                           f'<br>Source: {esc(image["source"])} · SHA-256 {esc(image["sha256"])}</figcaption></figure>')
    geometry = next((item.get("geometry") for item in runs if item.get("geometry")), None)
    if not geometry and bundle:
        geometry = geometry_svg(bundle)
    if not gallery:
        gallery = [('<figure>' + geometry + '<figcaption>Input schematic only; NOT simulated temperature. No solution field has been invented.</figcaption></figure>')
                   if geometry else '<div class="empty-visual"><h3>No numerical temperature image is available</h3>'
                   '<p>No temperature field or geometry has been invented. Safe input schematic unavailable.</p></div>']
    checks = [check for item in runs for check in check_records(assessment(item["status"]).get("checks"))]
    check_count = f"{sum(c.get('state') == 'PASS' for c in checks)} / {len(checks)}" if checks else "Not run" if blocked and not runs else "Unavailable"
    walls = [item["status"].get("runtime", {}).get("wall_s")
             if isinstance(item["status"].get("runtime"), dict) else None for item in runs]
    wall_label = (f"{sum(walls)} s" if walls and all(_finite(w) and w >= 0 for w in walls) and _finite(sum(walls))
                  else "Not run" if blocked and not runs else "Unavailable")
    cards = [("Selected native runs", len(runs)), ("Final/live/verified ACCEPT", accepted),
             ("Recorded checks PASS / returned", check_count), ("Displayed-run wall time", wall_label)]
    sections = []
    for item, label in zip(runs, labels):
        status = item["status"]
        current = assessment(status)
        contract = item.get("contract") if isinstance(item.get("contract"), dict) else {}
        metrics = status.get("metrics")
        rows = []
        if isinstance(metrics, dict):
            for name, metric in metrics.items():
                if isinstance(metric, dict):
                    rows.append([name, metric.get("value"), metric.get("unit", "not recorded"),
                                 metric.get("status", "not recorded"), metric.get("source", "not recorded"), _metric_scope(name)])
                else:
                    rows.append([name, metric, "not recorded", "unparsed native value", "not recorded", _metric_scope(name)])
        returned_checks = check_records(current.get("checks"))
        check_rows = [[c.get("id"), c.get("state", "UNKNOWN"), c.get("metric"), c.get("value"),
                       c.get("threshold"), c.get("unit", "not recorded"), c.get("reason", c.get("record"))]
                      for c in returned_checks]
        notes = '<ul>' + "".join(f'<li>{esc(note)}</li>' for note in item.get("notes", [])) + '</ul>'
        sections.append(
            '<section class="panel"><div class="section-heading">'
            f'<h2>{esc(contract.get("title", item["run_id"]))}</h2><span class="badge {_tone(label)}">{esc(label)}</span></div>'
            f'<p class="mono">Run {esc(item["run_id"])} · recorded state: {esc(formatted(status.get("state")))}</p>'
            '<h3>Native final decision and live assessment</h3>'
            + _pre({"final": status.get("final"), "assessment_verdict": current.get("verdict"),
                    "live_acceptance": current.get("live_acceptance"), "verified": status.get("verified"),
                    "verification": item["verification"],
                    "verification_after_assets": item.get("verification_after_assets"),
                    "asset_integrity": item.get("asset_integrity")})
            + '<h3>Native checks — failures and UNKNOWN retained</h3>'
            + (table(["Check", "State", "Metric", "Value", "Threshold", "Units", "Reason"], check_rows)
               if check_rows else '<p>Checks unavailable; no passing checks were inferred.</p>')
            + '<h3>Unresolved conditions</h3>' + _pre(current.get("unresolved", "not returned"))
            + '<h3>Measured quantities and distinct energy diagnostics</h3>'
            + (table(["Metric", "Recorded value", "Units", "Status", "Native source", "Diagnostic scope"], rows)
               if rows else '<p>No native metrics returned; missing values are not zero.</p>')
            + '<p class="notice">Independent constitutive-gradient flux, prescribed boundary-law flux and assembled reaction/storage '
            'closure are different diagnostics. A passing algebraic closure does not replace independent boundary-flux evidence.</p>'
            + '<details><summary>Generic error indicators and bounded localization (advisory)</summary>'
            + _pre(item.get("error_indicators") or "Unavailable: no complete pinned indicator artifact was read")
            + '<p>Cell source/storage residuals, interior normal-flux jumps and natural-boundary mismatches '
            'guide review only. They do not replace either energy gate, establish a certified error bound, '
            'or authorize a refinement. Maxima cover attempted steps; localization uses the worst total-indicator step.</p></details>'
            + '<details><summary>Frozen objectives, assumptions, reference and limitations</summary>' + _pre(contract) + '</details>'
            + '<details><summary>Recorded plan, budget and cost scope</summary>'
            + _pre({"plan": item.get("plan"), "budget": status.get("budget"), "runtime": status.get("runtime")})
            + '<p>Displayed wall time covers these recorded runs, not automatically total lineage cost, CPU time or human effort. '
            'A budget is an allocation limit, not measured usage.</p></details>'
            + '<details><summary>Complete returned native status (including unknown fields)</summary>' + _pre(status) + '</details>'
            + notes + '</section>'
        )
    study_sections = []
    for study in studies:
        recorded = study.get("assessment")
        verdict = (recorded.get("verdict", "UNKNOWN") if isinstance(recorded, dict)
                   else recorded if recorded is not None else "NOT RETURNED")
        if study.get("assessment_stale"):
            verdict = "STALE · NOT A CURRENT CONCLUSION"
        study_sections.append(
            '<section class="panel"><h2>Study ' + esc(study["study_id"]) + '</h2>'
            f'<p>Recorded study assessment: <strong>{esc(formatted(verdict))}</strong>. '
            'No assessment was performed by this report. Accepted members do not imply study acceptance, '
            'space/time independence, physical validation or a winning design.</p>'
            + _pre({"assessment": recorded, "status": study["status"], "notes": study.get("notes", [])}) + '</section>'
        )
    input_section = ('<section class="panel"><h2>Unexecuted input context</h2><p>Input metadata only; not a native verdict.</p>'
                     + _pre({k: bundle[k] for k in ("name", "contract", "budget") if k in bundle}) + '</section>') if bundle else ""
    css = """
    :root{color-scheme:light;--ink:#172b44;--muted:#52677e;--line:#dce7ef;--accent:#007d91}
    *{box-sizing:border-box}body{margin:0;background:#eef4f7;color:var(--ink);font:16px/1.6 'Segoe UI',system-ui,sans-serif}
    header{background:#10233d;color:#e9f4ff;padding:22px max(4vw,24px);letter-spacing:.1em;font-size:13px}
    main{max-width:1280px;margin:30px auto;padding:0 24px}h1{font-size:clamp(28px,4vw,44px);line-height:1.15;letter-spacing:-.03em}h2{font-size:23px;margin:0 0 14px}h3{font-size:17px;margin-top:24px}
    .hero,.panel{background:white;border:1px solid var(--line);border-radius:18px;padding:30px;margin:24px 0;box-shadow:0 10px 28px #16324f08}.hero{border-top:5px solid var(--accent)}
    .eyebrow{font-size:12px;color:var(--accent);font-weight:750;letter-spacing:.15em;text-transform:uppercase}.lead{font-size:18px;color:#425870;overflow-wrap:anywhere}
    .badge{display:inline-block;padding:6px 12px;border-radius:20px;font-size:12px;font-weight:800}.good{color:#116545;background:#dcf7ed}.bad{color:#972828;background:#ffebe9}.warn{color:#805600;background:#fff0ca}
    .cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:24px 0}.card{padding:16px;border:1px solid var(--line);border-radius:12px;background:#f7fbfd}.card span{display:block;color:var(--muted);font-size:12px}.card strong{font-size:20px}
    .gallery{display:grid;gap:18px}figure{margin:0;border:1px solid var(--line);border-radius:14px;overflow:hidden}figure svg{width:100%;height:auto;display:block}figcaption{padding:12px 18px;font-size:12px;overflow-wrap:anywhere;background:#f7fbfd}
    .empty-visual{padding:26px;background:#10233d;color:#dceeff;border-radius:14px}.notice{border-left:4px solid #e8ad41;background:#fff8e9;padding:14px 18px;font-size:14px}.section-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}
    .table-scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th{text-align:left;color:#48617b;background:#f1f7fc}td,th{padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}td{overflow-wrap:anywhere}tbody tr:nth-child(even){background:#fafcfe}
    pre{background:#f3f7fa;padding:18px;border-radius:10px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}.mono{font-family:ui-monospace,monospace;font-size:12px;overflow-wrap:anywhere}details{border-top:1px solid var(--line);padding:16px 0;margin-top:12px}summary{cursor:pointer;color:var(--accent);font-weight:650}footer{font-size:12px;color:var(--muted);padding:16px 0 40px}
    @media(max-width:720px){main{padding:0 12px}.panel,.hero{padding:20px}.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.section-heading{display:block}}
    @media print{body{background:white}header{background:white;color:#172b44}.panel,.hero{box-shadow:none}details>*{display:block!important}summary{list-style:none}main{max-width:none;padding:0}}
    """
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'; object-src \'none\'">'
            f'<title>{esc(title)}</title><style>{css}</style></head><body><header>PHY-THERMAL / ENGINEERING EVIDENCE</header><main>'
            '<section id="executive-summary" class="hero"><div class="eyebrow">Executive summary and conclusion</div>'
            f'<h1>{esc(title)}</h1><span class="badge {_tone(heading)}">{esc(heading)}</span><p class="lead">{esc(conclusion)}</p>'
            '<div class="cards">' + "".join(f'<div class="card"><span>{esc(k)}</span><strong>{esc(v)}</strong></div>' for k, v in cards)
            + '</div><div class="gallery">' + "".join(gallery) + '</div>'
            '<p class="notice">Images illustrate recorded fields or inputs; they never decide acceptance. '
            'Numerical health, independent energy closure, assembled energy closure, spatial/time convergence, '
            'reference agreement, physical validation and ranking remain separate scopes.</p></section>'
            + input_section + "".join(study_sections) + "".join(sections)
            + '<section class="panel"><h2>Evidence provenance</h2>' + _pre(data.get("project_results")) + '</section>'
            '<footer>Generated read-only from existing evidence at ' + esc(data["created_utc"])
            + '. Only status, verify and study-status inspection is allowed. No solver, assessment, ruling, finalization or installation was performed. '
            'HTML and snapshot SHA-256 hashes accompany this presentation. Hashes fingerprint this delivery; they do not authenticate scientific truth. '
            'Native HMAC verification is same-user tamper evidence, not independent authorization or public authentication. '
            'Operator configuration and signing keys remain in their original store.</footer></main></body></html>')


def _selection(run_ids: list[str], study_ids: list[str], blocked: str | None) -> None:
    if blocked is not None and (not isinstance(blocked, str) or not blocked.strip()):
        raise ValueError("A blocked reason must explain the actual blocker")
    if not (run_ids or study_ids) and not blocked:
        raise ValueError("Select existing runs/studies or supply an explicit blocked reason")
    if len(run_ids) > MAX_RECORDS or len(study_ids) > MAX_RECORDS:
        raise ValueError("Too many selected native records for one report")
    for identifier in [*run_ids, *study_ids]:
        results_policy.valid_identifier(identifier)


def generate(*, project: Path, results: Path, out: Path | None = None,
             root: Path | None = None, cli: str | None = None,
             run_ids: list[str] | None = None, study_ids: list[str] | None = None,
             title: str = "Thermal investigation · evidence and outcome",
             blocked: str | None = None, bundle: Path | None = None) -> dict:
    run_ids, study_ids = list(run_ids or []), list(study_ids or [])
    _selection(run_ids, study_ids, blocked)
    project = results_policy.project_root(project)
    results = results_policy.validate_container(project, results)
    out = results_policy.validate_output(project, results, out if out is not None else results, allow_root=True)
    if out.exists() and out != results:
        raise FileExistsError("Report destination must be new; existing reports are never overwritten")
    for name in FILES:
        results_policy.validate_output(project, results, out / name, new=True)
    if root is not None:
        original_root = results_policy.lexical(root)
        results_policy.no_links(original_root, Path(original_root.anchor))
        root = original_root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("An existing explicit runs root is required")
        if out.is_relative_to(root) or out.is_relative_to((root.parent / "studies").resolve()):
            raise ValueError("Report output must be outside original native run and study stores")
    if (run_ids or study_ids) and root is None:
        raise ValueError("An existing explicit original runs root is required")
    bundle_digest = None
    if bundle is not None:
        bundle = results_policy.lexical(bundle, base=results)
        input_bundle, bundle_digest = read_json_artifact(bundle)
    else:
        input_bundle = None
    data = collect(resolve_cli(cli), root, run_ids, study_ids) if run_ids or study_ids else {"runs": [], "studies": []}
    data.update(schema="phy-thermal-report-evidence/1", created_utc=results_policy.now(),
                blocked_reason=blocked, title=title)
    data["project_results"] = {"project_root": str(project), "results_root": str(results),
                               "source_runs_root": str(root) if root else None,
                               "results_manifest_sha256": sha(results / results_policy.MARKER)}
    data["input_bundle"] = ({"source": str(bundle), "sha256": bundle_digest,
                             "contract": input_bundle.get("contract"), "budget": input_bundle.get("budget")}
                            if input_bundle is not None else None)
    document = render(data, title, blocked, input_bundle)
    snapshot = json.loads(json.dumps(data, ensure_ascii=False, allow_nan=False))
    for item in snapshot["runs"]:
        item.pop("geometry", None)
        if isinstance(item.get("image"), dict):
            item["image"].pop("svg", None)
    if out != results:
        out.parent.mkdir(parents=True, exist_ok=True)
        results_policy.validate_output(project, results, out, new=True)
        out.mkdir(exist_ok=False)
    # Reserve all three fresh files before writing any report contents. A failed
    # reservation preserves existing bytes; no partial report is a success.
    with ExitStack() as stack:
        handles = []
        for name in FILES:
            path = results_policy.validate_output(project, results, out / name, new=True)
            handles.append(stack.enter_context(path.open("x", encoding="utf-8", newline="\n")))
        handles[0].write(document)
        handles[0].close()
        handles[1].write(json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        handles[1].close()
        receipt = {
            "schema": "phy-thermal-report-receipt/1", "created_utc": data["created_utc"],
            "presentation_only": True, "solver_executed": False, "assessment_performed": False,
            "report_sha256": sha(out / FILES[0]), "snapshot_sha256": sha(out / FILES[1]),
            "renderer_sha256": sha(Path(__file__)), "path_policy_sha256": sha(_policy_file),
            "project_results": data["project_results"], "blocked_reason": blocked,
            "run_ids": [item["run_id"] for item in data["runs"]],
            "study_ids": [item["study_id"] for item in data["studies"]],
            "original_native_stores_modified": False,
        }
        handles[2].write(json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    return {"report": str(out / FILES[0]), "snapshot": str(out / FILES[1]),
            "receipt": str(out / FILES[2]), "presentation_only": True, "solver_executed": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    selected = parser.add_mutually_exclusive_group(required=True)
    selected.add_argument("--results-dir", type=Path, help="Existing marked direct project-child results folder")
    selected.add_argument("--slug", help="Initialize a new project-owned results container")
    parser.add_argument("--runs-root", type=Path, help="Original existing native store; read-only input")
    parser.add_argument("--run", action="append", default=[])
    parser.add_argument("--study", action="append", default=[])
    parser.add_argument("--blocked-reason")
    parser.add_argument("--bundle", type=Path, help="Existing data-only bundle for an input schematic; never executed")
    parser.add_argument("--out", type=Path, help="Fresh subdirectory inside results and outside native stores")
    parser.add_argument("--title", default="Thermal investigation · evidence and outcome")
    parser.add_argument("--cli", help="Installed discovery-thermal executable; no source or physics fallback")
    args = parser.parse_args(argv)
    try:
        _selection(args.run, args.study, args.blocked_reason)
        project = results_policy.project_root(args.project_root)
        results = (Path(results_policy.initialize(project, args.slug)["results_root"])
                   if args.slug is not None else results_policy.validate_container(project, args.results_dir))
        result = generate(project=project, results=results, out=args.out, root=args.runs_root,
                          cli=args.cli, run_ids=args.run, study_ids=args.study, title=args.title,
                          blocked=args.blocked_reason, bundle=args.bundle)
    except INSPECTION_ERRORS as exc:
        print(json.dumps({"error": type(exc).__name__, "detail": str(exc)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())