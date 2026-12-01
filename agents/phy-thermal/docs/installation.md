# Installation and project results

**Installation is explicit, never automatic.** The workspace installer copies
instructions; the runtime installer installs the host package and optionally
builds the Linux worker. Neither starts a scientific campaign. The current
source candidate has [qualification pending execution](validation.md).

## Prerequisites and source selection

- Initial target: Windows x64, PowerShell 7+, host Python 3.11+; worker Python
  3.12 slim Linux/AMD64. This is not a passed platform-qualification claim.
- Acquire the **complete phy-thermal entry** from an approved exact source
  revision. Do not assume an unmerged candidate is on upstream main. Preserve
  license/notices and record that revision; do not substitute another backend.
- Keep acquired source, existing user project, and private runtime data distinct.
  Do not copy virtual environments, private keys, vendor binaries, configuration,
  native sessions, or another user's scientific evidence.
- Independently install/initialize/start Podman or Docker. The operator owns
  engine licensing, virtualization, authentication, connection choice and cgroup
  delegation. No supplied script changes a host/VM or starts/repairs an engine.
- Builds/dependency installation can use network; normal scientific execution
  cannot. Reserve output/scratch capacity separately from any post-run size check.

Read [security](../SECURITY.md) and [notices](../THIRD_PARTY_NOTICES.md) first.
An installation request is not permission to publish images or deploy services.

## 1. Host runtime — separate operator action

Run the reviewed [runtime installer](../scripts/install-runtime.ps1) from the
acquired entry only after explicit installation authorization. Its default is a
normal **non-editable** installation of `discovery-physics-thermal`; it never
modifies another runtime's environment or the target workspace.

| Parameter | Default / behavior |
|---|---|
| `-InstallRoot` | `DISCOVERY_THERMAL_HOME`, else current user's local application data under DiscoveryThermal |
| `-PythonExecutable` | `python`; requires host Python 3.11+ |
| `-Runtime` | Preserve existing thermal selection if omitted; otherwise `auto`, `podman`, `docker`, or approved absolute engine executable |
| `-Image` | Preserve existing thermal selection if omitted; otherwise `localhost/phy-thermal:0.1.0` initially |
| `-SkipImage` | Explicitly omit build; does not establish image compatibility or readiness |
| `-Development` | Add test/lint/schema dependencies; installation remains non-editable |
| `-WhatIf` | Preflight and show selected installation action without installing |

The installer checks a complete source, refuses overlap with protected
application-data roots, uses a dedicated thermal virtual environment, checks
dependencies and schema outside source, and records the actual built image ID
when a build occurs. It preserves safety/concurrency keys and does not enable
an unenforced-limit option. Configuration writes are limited to the selected
thermal installation root; configure an external policy file manually rather
than using the installer to overwrite it. No editable-install switch is supplied.

The local installer and the catalog deployer both build the [worker image](../tools/thermal/Dockerfile)
from the [tool directory](../tools/thermal/). It contains the package sources and
copies of the entry's license and third-party notices. The recipe installs the
package normally, runs dependency/import checks, uses UID
and GID 10001, and records Python/Debian package inventories. It does not install
Matplotlib unless separately requested for optional plotting; safe SVG output
does not need it. The Python base tag and transitive ranges are not immutable
pins: record actual resolved versions, hashes and base/image identities.

Default identities are:

| Role | Selection |
|---|---|
| Distribution | `discovery-physics-thermal==0.1.0` |
| Namespace / executable | `discovery_thermal` / `discovery-thermal` |
| Host environment | DiscoveryThermal, dedicated `venv` subdirectory |
| Local image | `localhost/phy-thermal:0.1.0` |
| Catalog image template | `{name}.azurecr.io/phy-thermal:0.1.0`; not a deployed image |

Do not reuse another runtime's keys, operator configuration, CLI or image. A
source change does not update a non-editable installed package or image;
deliberately review/reinstall/rebuild only when authorized. A skill/report-only
change is not permission for runtime replacement. `-SkipImage` is appropriate
only after independently verifying an existing image's source/version identity;
its install receipt intentionally records no new image-build qualification.

## 2. Workspace integration — separate project action

Use the reviewed [workspace installer](../scripts/install-workspace.ps1) with
`-ProjectPath` set to the **explicit absolute existing user project**. Add
`-IncludeAgent` only if the prepared companion is desired. The target cannot
be the acquired entry. No runtime, project-wide instruction file, or unrelated
customization is installed or modified by this script.

The script copies the **complete supplied skill folder**, preserving layout
and including both stdlib helpers. It excludes caches, bytecode, environments,
and build artifacts. The prepared companion's source is
[the supplied agent file](../skills/phy-thermal/phy-thermal.agent.md); do not
generate a different local companion from the cloud manifest.

The selected target contains the skill instructions, both supplied helper
scripts, all other supplied skill resources, and optionally the companion in
the project's plural skills/agents customization locations. The companion
also remains in the complete skill folder as a supplied resource; only
`-IncludeAgent` places it in the agent-picker directory.

Every selected source/destination is preflighted. Missing required instructions,
results helper or report helper refuses **before copying**. Differing files or
blocked/linked parents also refuse before copying. Identical files remain
unchanged. Explicit `-Force` permits replacing only reviewed differing selected
files; it is not a routine workaround or permission to replace unrelated
customizations. No whole-directory deletion, root-instruction overwrite or
automatic registration occurs. This is collision preflight, not a filesystem
transaction against concurrent changes or later I/O failures.

`-RuntimeExecutable` only validates an installed absolute thermal CLI path and
prints a launch-environment reminder. It does not persist the path or rewrite
the skill. For manual integration, copy the same complete folder and optional
prepared companion with the same collision/privacy rules. A Markdown-only copy
is incomplete: obtain both helpers before starting a new campaign.

Actual Discovery skill/agent visibility must be checked separately. Neither
copied files nor manifest parsing demonstrates native Scientific Researcher
dispatch. Do not install into a user's active workspace merely to test packaging.

## 3. Thermal launch environment

| Variable | Meaning |
|---|---|
| `DISCOVERY_THERMAL_HOME` | Thermal private data/config/key root; not a user results destination |
| `DISCOVERY_THERMAL_CONFIG` | Thermal operator JSON path; keep distinct from other agents |
| `DISCOVERY_THERMAL_CLI` | Explicit installed CLI executable used by workflow/helpers |
| `DISCOVERY_THERMAL_IMAGE` | Approved local image override where supported by installed runtime |
| `DISCOVERY_THERMAL_RUNS` | Original store for read-only inspection, or **child-only** results routing for approved new commands |

CLI lookup resolves the explicit thermal CLI, then the command on PATH, then
the dedicated thermal installation. Never fall back to another CLI or
an unrelated image. Process-environment changes affect only that process and
future children; an already-running Discovery app does not inherit them
retroactively. Arrange a deliberate operator launch environment for custom
roots rather than assuming a terminal setting changes the app.

The [operator example](../config/operator.example.json) is illustrative, not
automatically installed. Keep all existing runtime/resource/concurrency choices
unchanged unless a separate operator action authorizes a change. The retained
false `allow_unenforced_limits` setting documents fail-closed intent; it is
not an agent opt-in surface. Thermal execution has no unenforced fallback.

## 4. Readiness is more than installation

Source generic error-control changes require a deliberately reviewed matching
host/image update. The local `recommend-refinement` command is read-only and
needs the new pinned diagnostic artifact; older records explicitly lack it.
It cannot backfill native evidence, authorize a retry or release a campaign.
See [error-control scope](error-control.md). The input schema is unchanged;
capability parsing alone does not qualify the new numerical measurements.

Retain distinct evidence for each completed gate:

1. Installed module/CLI and dependency consistency **outside** the source tree.
2. Source/version identity of both host code and actual worker image.
3. Capability/schema/example data and lint checks, with no scientific execution.
4. The **actual solving child** runs nonroot, no-network and read-only with
   requested CPU/memory/PID controls observed and behavior controls qualified.
5. Actual Discovery visibility, then a separately authorized native Scientific
   Researcher smoke route, if that route is required.

The image recipe alone cannot enforce runtime isolation. Trusted launchers must
apply no-network/read-only input/root, dropped capabilities,
`no-new-privileges`, bounded writable work/output and resource controls. An
outer-service limit or `platform-enforced` label does not prove child limits.
Do not claim these controls passed because an image built, an import succeeded,
or a configuration has the right strings. **Child enforcement has not yet been
fully validated for a numerical thermal solve.** Local non-scientific image and
launcher controls do not establish an installed-host or scientific-run route.
A failure blocks execution; do not change a VM,
switch engines, disable controls, or solve on the host as a fallback.

`wall_seconds` covers the launcher's wait on the runtime command, including
container/worker startup and worker imports, assembly, solve and output. Prelaunch
metadata inspection and queueing are separate; timeout cleanup can add elapsed
time and has no exact completion guarantee. `max_output_mb` is a post-run
assessment, not live disk enforcement or a maximum peak-storage guarantee.
Explain these meanings before approval;
if a user requires stricter semantics, report the blocker rather than silently
relax the requirement. See [architecture](architecture.md).

## 5. Initialize project results before authoring/freezing

The parent-supplied results helper is installed with the complete skill. The
following is an interface example, **not installation or solve authorization**.
It uses an explicit project, never CWD, Git, the acquired source or app-data root.

```powershell
$project = Read-Host 'Existing absolute target user project, not acquired source'
if (-not [IO.Path]::IsPathFullyQualified($project)) { throw 'An explicit absolute project is required.' }
$project = (Resolve-Path -LiteralPath $project -ErrorAction Stop).Path
$paths = Join-Path $project '.github/skills/phy-thermal/scripts/project_results.py'
$layout = python $paths init --project-root $project --slug thermal-investigation | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Results initialization failed; stop before authoring/freezing.' }
$results = $layout.results_root
python $paths check --project-root $project --results-dir $results
```

The helper creates a unique marked `results-<slug>-<utc>-<suffix>` direct child
and inputs/analysis/logs/exports/runs/studies subdirectories. Slugs use lowercase
letters/digits with single hyphens. Optional `--exact` requests the exact slug
folder and refuses collisions. Never reuse an unmarked folder or overwrite
existing outputs. All generated inputs, scripts, logs, analyses, native records,
exports and reports stay in that container; no outputs belong under agents or
anywhere in acquired source. Curated examples/test fixtures remain source assets.

For an explicitly authorized native command, the helper's interface is
`run --project-root <absoluteproject> --results-dir <markedresults>
[--cli <installedCLI>] -- <nativecommand> <args>`. It uses the installed
thermal CLI, child-only `DISCOVERY_THERMAL_RUNS=<results>/runs`, results CWD,
and retained results-local CLI logs. Relative inputs resolve there; `example`
and `export` outputs must remain in results outside signed stores. The wrapper
does not automatically lint, prepare, confirm, execute, propose, or authorize
anything. HOME, operator policy, keys, image, caps and shared slots stay unchanged.

Record source revision, original native paths and run/study IDs in the unsigned
results manifest; do not edit signed records or copy signing keys. No new
configuration-model properties or global run-store override are needed.

## 6. HTML delivery and manual status

After authorized finalization, verify and use the installed report helper with
required `--project-root` plus exactly one of existing marked `--results-dir`
or a fresh `--slug`. Select existing evidence using original `--runs-root` and
repeatable `--run`/`--study`; study selection includes current leaf members.
Fresh report, snapshot and receipt files default to the marked results root.
Optional `--out` stays inside existing results, outside signed stores, and must
not overwrite report files. Use a fresh reports/v2 subdirectory for a rerender.

No-run outcomes use `--blocked-reason` and optional existing `--bundle` with
the required project/results selection; no runtime is needed and no native
verdict is invented. The helper reads only `status`, `verify`, `study-status`:
no solve, reassessment, ruling, recovery, installation or image update. Use
existing native visuals or a labeled input schematic, not fabricated fields.
Failures and uncertainty remain visible; derivative analysis cannot upgrade
a native verdict. No JavaScript, CDN or remote assets are allowed.

If a complete helper is unavailable, obtain it before a new campaign. A report-
only fallback must still use escaped offline HTML in validated marked project
results, with actual evidence, limits and provenance; otherwise disclose a
report-packaging blocker. An accessible HTML link is required for a completed
final delivery, not for each status reply.

**Status-only is read-only:** inspect original recorded paths/IDs directly,
including an older thermal store if applicable. Do not initialize results, use
the logging run wrapper, create HTML, reassess, finalize, retry or change stores.
Corroborate liveness with an exact live executor/container and bounded fresh
logs, or say it is uncertain. Stop after one snapshot; no timers or polling.

## Catalog route is separate

The [tool manifest](../tools/thermal/tool.yaml) exposes only `lint`, `evaluate`,
and `study`, with a deployer-substituted registry template. It does not deploy
itself or configure actual child limits. Encoded bundles/studies are gzip plus
base64, at most 65536 encoded characters; confirmations are a base64 JSON list,
with `W10=` for none. Study members with pending confirmation are refused before
staging; never auto-confirm or silently switch to a local job. Platform-managed
`/output` needs real publication into host project results. Cloud dispatch,
enforcement, retention and durable key custody remain pending qualification.