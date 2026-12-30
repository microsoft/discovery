# Validated Scenario — SiPhy: CoreSPI Specification to Verified RTL

Turn Microchip's public CoreSPI handbook into a reference specification, synthesizable RTL and an independently verified design, using four Discovery chip agents. Start with the [README checklist](README.md#checklist) or use the [prompts below](#copy-paste-prompts-same-as-the-readme).

1. **Set up:** Discovery checks for a container engine, installs the four chip agents and the report skill, builds the three tool images and downloads the handbook. Discovery says what's already installed and will be reused, and what it will set up; one Yes/No approval covers both.
2. **Run the experiment:** the four agents write the specification, RTL, lint and formatting fixes, a testbench, a simulation and a waveform.
3. **Verify results:** Discovery checks every acceptance criterion, builds the offline HTML report and gives a verdict.

## Copy-paste prompts (same as the README)

Use the same chat for all three steps and stay with **Discovery**; it calls the chip agents. After Step 1, close the chat tab and reopen the same chat from **Sessions** so the new agents load.

**How to hand off in this chat:** at the end of Steps 1 and 2, show the next step's prompt from this section in its own text block, then wait. Don't start the next step yourself. Showing a prompt is not approval to install or compute.

### Step 1: Set up and confirm the environment

```text
Set up this Validated Scenario: https://github.com/faranm-stack/discovery/blob/docs/siphy-corespi-scenario/validated-scenarios/siphy/corespi-spec-to-rtl/Validated-Scenario-SiPhy-CoreSPI-Spec-to-RTL.md
Read the guide and follow its section 5 setup. Check whether this computer already has Podman or Docker, the four chip
agents, the chip-report-gen skill and the three tool images. Tell me what you found and will reuse, and what you need
to set up, then ask me once, as a Yes/No question, before using, installing, starting or building anything. Download the handbook into sources/ and
verify it as the guide's section 5 describes. Do not run the design flow. When everything is ready, tell me to close this chat tab and
reopen it from Sessions, then show the Step 2 prompt in its own text block and wait.
```

### Step 2: Run the experiment

```text
Use the verified handbook at sources/CoreSPI_HB.pdf as the only specification source; don't use a product catalog or Bookshelf.
Cover all three of the handbook's SPI protocols (Motorola modes 0-3, TI and NSC) in both master and slave roles; don't drop a protocol to simplify.
If the handbook leaves consequential behaviors open, save them with your recommended option for each to a decisions file in the results folder,
then ask me one short question (three lines at most, linking to that file) before writing RTL.

First, use hardware-spec-dev agent to create the CoreSPI specification document.
Next, create a specification markdown document in knowledge directory for the CORESPI_HB device.
Then use these three agents in order to implement and verify the design described in knowledge/CORESPI_HB.md:

chip-rtl-design: Read the specification, create synthesizable veirlog, and run the design checks.
chip-rtl-lint: Check the RTL with the default lint rules and canonical formatting check. Fix any issues before continuing.
chip-functional-verification: Create an independent, self-checking testbench from the specification, run simulation, and produce a VCD waveform.
If the RTL changes, repeat all checks on the final version. Report PASS only when design checks, lint, formatting, and simulation all pass. Otherwise, report the actual failure.

Save the RTL, testbench, waveform, and a short results summary, and provide links to them. Save all generated files—including RTL, testbench, logs, waveform, and results summaries—in a new folder named results/corespi-YYYYMMDD-HHMM/ (the current date and time) in this project, rather than under sessions/.

When finished, end with "Next: Step 3 - copy and send:" and the guide's Step 3 prompt in its own text block. Then wait.
```

### Step 3: Check your results against the acceptance criteria

```text
Verify this run against the acceptance criteria in section 6 of the guide. Don't rerun any engineering.
Show one row per criterion with PASS, FAIL or NOT VERIFIED and the evidence. Confirm the design checks, lint,
formatting and simulation all used the same final RTL hash. Then use the chip-report-gen skill to build the offline
HTML report in the run folder, and link it with the specification, RTL, testbench, waveform and results summary.
Finish with "Verification complete" and a one-sentence verdict.
```

## 1. Recipe identity — required

| Field | Value |
|---|---|
| Scenario and observable outcome | From the public CoreSPI handbook (HB0089, CoreSPI v5.2, revision 6.0), produce a reference specification, an implementation contract (`knowledge/CORESPI_HB.md`), synthesizable RTL, an independent self-checking testbench, a VCD waveform, logs, a short results summary and an offline HTML report, all under one `results/<unique-run-id>/` folder. PASS requires design checks, DEFAULT lint, canonical formatting and simulation to pass on the same final RTL. |
| Audience / vertical | Chip design and verification engineers; Silicon and Physics (SiPhy). |
| Delivery mode | App (local project). |
| Tested configuration / profile identifier | `corespi-app-local-public-v1` (Windows 11 x64; Podman or Docker; no Microchip Catalog; no Bookshelf). One fresh end-to-end run, 2026-12-29: all native gates passed (29,211 comparisons, zero mismatches, 13 configurations). |
| Owner / recipe version / last validated date | Joe Tostenrude (ai4semi); version 1.0 public variant of the owner's v1.1 scenario; validation pending. |

**Relation to the owner's internal scenario:** the owner's v1.1 run used the Microchip Catalog connection, a machine-specific agent configuration and an optional Bookshelf of design papers. This public variant drops the Catalog and Bookshelf, as agreed with the owner, downloads the handbook from Microchip's public link, and installs the four agents from the official catalog. The engineering flow, fixed prompt and pass criteria are unchanged.

## 2. Configuration matrix

| Component | Applicability | Configuration to record |
|---|---|---|
| Model | Core | **GPT-6.1-sol** for the parent chat (or its newer version or an equivalent; record which). Specialist agents inherit the app's model selection; record it if shown. |
| Agents | Core | Four agents from [`microsoft/discovery`](https://github.com/microsoft/discovery) at revision `4b0af02943d73676c08a2293cf8019732440bfee`, installed with the [agent installer](https://github.com/microsoft/discovery/blob/4b0af02943d73676c08a2293cf8019732440bfee/skills/add-example-agents/SKILL.md) (**Local Copilot** target): [`hardware-spec-dev`](https://github.com/microsoft/discovery/tree/4b0af02943d73676c08a2293cf8019732440bfee/agents/hardware-spec-dev) (specification), [`chip-rtl-design`](https://github.com/microsoft/discovery/tree/4b0af02943d73676c08a2293cf8019732440bfee/agents/chip-rtl-design) (RTL and design checks), [`chip-rtl-lint`](https://github.com/microsoft/discovery/tree/4b0af02943d73676c08a2293cf8019732440bfee/agents/chip-rtl-lint) (DEFAULT lint and canonical format), [`chip-functional-verification`](https://github.com/microsoft/discovery/tree/4b0af02943d73676c08a2293cf8019732440bfee/agents/chip-functional-verification) (independent testbench and simulation). |
| Skills | Core | [`chip-report-gen`](https://github.com/microsoft/discovery/tree/4b0af02943d73676c08a2293cf8019732440bfee/skills/chip-report-gen), copied to the project's `.github/skills/chip-report-gen`, used by the parent in Step 3 for the offline HTML report. Needs Python 3.10+ (standard library only), from the host or a tool container. |
| Orchestration | Core | Parent (Discovery) orchestrates sequentially: `hardware-spec-dev` → parent writes the implementation contract → `chip-rtl-design` → `chip-rtl-lint` → `chip-functional-verification`. Any RTL change repeats design, lint/format and simulation on the final version. Repairs and repeated simulations are kept as numbered attempts. |
| Tools / containers | Core | Three local images built from the pinned build contexts: `rtl-design:latest` (Yosys, Verible), `rtl-lint:latest` (Verible), `functional-verification:latest` (Icarus Verilog, Verilator). Each runs with `--pull=never --read-only --network=none`, up to 2 CPUs and 4 GB memory. One engine: Podman (recommended) or Docker. |
| Azure Container Apps (ACA) | N/A | Not used. |
| Sample inputs | Core | The handbook (see [sources](files/sources.json)): 502,147 bytes, SHA-256 `3089a5405f8847589a37d18e6817269faa9a9828539a3f2b2de0d77b376f4cc5`, downloaded at run time. Parameters: top module `corespi`; DEFAULT lint, indentation 2, no waivers; simulation top `tb`, generation 2012, VCD on. |

## 3. System requirements

| Applies to | Requirement | Minimum | Recommended | Actually tested |
|---|---|---|---|---|
| App | OS and version | Not validated | Windows 11 | **Pending** |
| App | CPU architecture | Not validated | x64 (images are `linux/amd64`) | **Pending** |
| App | CPU / cores | Not validated | 4 or more logical CPUs | **Pending** |
| App | RAM | Not validated | 16 GB (each container uses up to 4 GB) | **Pending** |
| App | GPU | N/A | N/A | N/A |
| App | Free storage | Not validated | 10 GB for images plus run outputs (the final VCD was about 6 MB in the owner's run) | **Pending** |
| Services | Node pools | N/A | N/A | N/A |

No Bookshelf is used.

## 4. Prerequisites

- **Access:** Discovery app with access to GPT-6.1-sol or an equivalent model; internet access to `github.com`, `raw.githubusercontent.com`, `ww1.microchip.com` and the container registries named in the three Dockerfiles (Docker Hub) for the first image build.
- **Container engine:** one running engine, Podman or Docker. If neither is installed, Discovery offers to install Podman in Step 1 and asks first. Docker Desktop is never required.
- **Authentication:** app sign-in only. No secrets, API keys or Microchip account.
- **Data:** the handbook is Microchip's; download it from Microchip for your own use and don't redistribute it. It doesn't license Microchip's CoreSPI IP. The RTL produced here is an original implementation, not vendor IP.

## 5. Setup — one reproducible reference path

**Step 1 only. Do not run the design flow.** Assume the user has nothing installed: no container engine, no agents, no images. Check what's already there, then ask one question that covers both what you'll reuse and what you'll install.

1. **Check quietly (read-only; don't ask the user anything yet):**
   - **Container engine:** Podman (`podman --version`, `podman machine list`, `podman info`), then Docker (`docker --version`, `docker info`). Note whether each is installed, running, and for Podman, its mode.
   - **Resource limits:** the chip agents always run containers with `--cpus=2 --memory=4g --pids-limit=256`. For Podman, `podman info --format "{{.Host.CgroupControllers}}"` must list `cpu`, `memory` and `pids`. An empty list means its machine runs rootless (the Windows default), which can't apply the limits; the fix is root mode.
   - **Agents:** the four companions in `.github/agents/` and their sources in `discovery_catalog/<name>/`.
   - **Report skill:** `.github/skills/chip-report-gen/`.
   - **Images:** the three tags (`podman image inspect <tag>` or `docker image inspect <tag>`).
   - **Handbook:** `sources/CoreSPI_HB.pdf`. It's verified when the first 502,147 bytes have the recorded SHA-256 and anything after them is only the app's "Made with AI" label (a small PDF metadata update containing `AI_Disclosure`). The Discovery app adds that label to files chat saves; don't remove it or download the handbook again because of it.
2. **Show what you found, then ask once.** In plain language, list two groups:
   - **Already on this computer, will be used:** for example *"Podman is installed. I'll use it."* or *"Docker is installed and running. I'll use it."* Name each existing item, including agents or images from an earlier run.
   - **Needs to be set up:** only what's missing or not usable, with what it does. For example *"Podman, the free program that runs the chip tools"*, *"switch Podman to root mode so the tools can be limited to 2 CPUs and 4 GB (this restarts Podman and affects every project on this computer)"*, *"the four chip agents"*, *"three tool images (a few GB of downloads, about 10 minutes)"*, *"the CoreSPI handbook (0.5 MB)"*.

   End with one **Yes/No** question that covers both groups, for example: *"May I use what's already here and set up the rest? This won't start the design."* If nothing is missing, ask *"May I use these to continue?"* If both engines are present, prefer one that is already running and can apply the limits; don't ask the user to choose. Don't send the user to a terminal. On **No**, stop and keep everything as it was.
3. **Set up, only after Yes:**
   - **Engine:** if neither engine is installed, install Podman for Windows from its official installer, initialize it with `podman machine init --rootful`, start its machine, and recheck `podman info`. If an engine is installed but stopped, start it instead of reinstalling.
   - **Root mode:** if Podman lacks the `cpu`, `memory` or `pids` controllers, run `podman machine stop`, `podman machine set --rootful`, `podman machine start`, and recheck the controllers. Images built in rootless mode aren't visible in root mode, so build or rebuild the three images after switching. Docker Desktop doesn't need this.
   - **Agents:** use the [agent installer](https://github.com/microsoft/discovery/blob/4b0af02943d73676c08a2293cf8019732440bfee/skills/add-example-agents/SKILL.md), **Local Copilot** target, at revision `4b0af02943d73676c08a2293cf8019732440bfee`, for exactly `hardware-spec-dev`, `chip-rtl-design`, `chip-rtl-lint` and `chip-functional-verification`. It writes `discovery_catalog/<name>/` and `.github/agents/<name>.agent.md`. Don't overwrite existing companions without asking.
   - **Report skill:** copy `skills/chip-report-gen/` at the same revision into `.github/skills/chip-report-gen/`.
   - **Images:** build each missing image from its pinned build context (`discovery_catalog/<agent>/tools/<tool>`) with the engine found above; never rebuild a present image, and never push. Record build time separately.
   - **Handbook:** download it from the URL in [sources](files/sources.json) into `sources/CoreSPI_HB.pdf` and verify it as in step 1. On a mismatch, report **Blocked**; don't substitute another edition.
4. **Recheck without running the flow:** each image runs with the agents' exact limits (`--rm --pull=never --read-only --network=none --cpus=2 --memory=4g --pids-limit=256`) and reports its tool version; the handbook hash matches; the four companions and the skill are present. Report the result as a short checklist.
5. **Hand off:** say **Setup is ready**. Tell the user to close this chat tab and reopen the same chat from **Sessions** so the new agents load, then show the Step 2 prompt in its own text block and wait. If anything is blocked, name it and the next action instead.

## 6. Fixed prompt + matching output

**Binding:** profile `corespi-app-local-public-v1`; the owner's v1.1 execution prompt, reproduced verbatim below (including the spelling "veirlog"). Step 2 prefixes it with three visible lines that fix the specification source to the downloaded handbook, keep the owner's protocol coverage (Motorola, TI and NSC in both roles) and say how to ask about open behavior, and ends with the Step 3 handoff. "Device" in the prompt refers to the project's controller specification.

**Owner's fixed prompt**

```text
First, use hardware-spec-dev agent to create the CoreSPI specification document.
Next, create a specification markdown document in knowledge directory for the CORESPI_HB device.
Then use these three agents in order to implement and verify the design described in knowledge/CORESPI_HB.md:

chip-rtl-design: Read the specification, create synthesizable veirlog, and run the design checks.
chip-rtl-lint: Check the RTL with the default lint rules and canonical formatting check. Fix any issues before continuing.
chip-functional-verification: Create an independent, self-checking testbench from the specification, run simulation, and produce a VCD waveform.
If the RTL changes, repeat all checks on the final version. Report PASS only when design checks, lint, formatting, and simulation all pass. Otherwise, report the actual failure.

Save the RTL, testbench, waveform, and a short results summary, and provide links to them. Save all generated files—including RTL, testbench, logs, waveform, and results summaries—in a new folder named results/corespi-YYYYMMDD-HHMM/ (the current date and time) in this project, rather than under sessions/.
```

**Open behavior:** this is a fresh project, so `knowledge/CORESPI_HB.md` is written new. Where the handbook leaves a consequential behavior open (for example a reset or error case), ask the user once, grouped, with a recommended option for each; record each answer in the contract as a labeled original decision. Don't silently adopt defaults. Keep the question short: save the full list with recommendations to a decisions file in the run folder, then ask one question of three lines at most that links to it, with **Approve all recommendations** as the first choice. Long questions are hard to read and answer in the app's question box.

**Matching output** — illustrative, from the owner's earlier reference run. Counts and paths differ between runs.

```text
PASS for requested native gates: final-version design checks, DEFAULT lint,
canonical formatting and independent simulation passed on identical RTL.
Final simulation: 39,753 comparisons, zero mismatches, 21 configurations
each tested in master and slave roles.

Reference specification results/<run-id>/spec/CoreSPI.md
Source handbook         sources/CoreSPI_HB.pdf
Implementation contract knowledge/CORESPI_HB.md
RTL                     results/<run-id>/run/rtl/corespi.v
Testbench               results/<run-id>/sim-NN/input/tb_corespi.v
VCD                     results/<run-id>/sim-NN/output/results/corespi.vcd
Results                 results/<run-id>/results.md
Report                  results/<run-id>/report.html
```

**Acceptance criteria.** Mark each **PASS**, **FAIL** (observed failure) or **NOT VERIFIED** (missing evidence). A passing run has every row PASS.

| # | Criterion | Evidence needed |
|---:|---|---|
| 1 | Handbook verified | `sources/CoreSPI_HB.pdf` passes the section 5 check: the first 502,147 bytes have the recorded SHA-256 and anything after them is only the app's "Made with AI" label (a small PDF metadata update containing `AI_Disclosure`). |
| 2 | Agents ran in order | `hardware-spec-dev`, `chip-rtl-design`, `chip-rtl-lint`, `chip-functional-verification` each executed, in that order. |
| 3 | Reference specification | Nonempty Markdown that cites HB0089 revision 6.0, labels vendor-defined vs original behavior, lists measurable acceptance criteria and open gaps; local links resolve. |
| 4 | Implementation contract | `knowledge/CORESPI_HB.md` exists; open behaviors are recorded as labeled user decisions. |
| 5 | Design checks | Final design run completed and passed: synthesizable, zero latches, no undriven or multidriven nets, reset/synchronizer checks clean. Illegal-parameter rejections count as expected failures, not legal-case failures. |
| 6 | DEFAULT lint | Zero violations, no waivers or overrides, exit 0. |
| 7 | Canonical format | Zero unformatted files, exit 0. |
| 8 | Simulation | Passed: one positive `COMPARISONS` count with `MISMATCHES=0`, a standalone `TEST PASSED`, no error markers, nonempty VCD. |
| 9 | Same final RTL | Design, lint/format and simulation record the same final RTL SHA-256. |
| 10 | Independent testbench | Written from the specification, not from the RTL; exercises Motorola modes 0-3, TI and NSC, each in both master and slave roles. A contract that drops a protocol fails this criterion. |
| 11 | Output location | All Step 2 files under one `results/<run-id>/`; only `knowledge/CORESPI_HB.md` and `sources/` outside it; no Step 2 files under `sessions/`. Step 1 setup scripts and logs may stay under `sessions/`. |
| 12 | Report | `chip-report-gen` rendered an offline HTML report (exit 0, or exit 2 with disclosed evidence issues) in the run folder. |
| 13 | Honest limits | Results summary states coverage gaps and that this is not vendor equivalence, timing closure or signoff. |

## 7. Expected runtime

| Stage | Measured / Estimated | Completion | Conditions |
|---|---|---|---|
| Setup (engine, agents, images) | Longest image build about 8 min | **Partial** | One run with Podman already installed (switched to root mode, all three images rebuilt). Total setup time and a fresh Podman install not timed. |
| Run (Step 2) | About 3 h 15 min | **Measured, 1 run** | 2026-12-29, images already built. First to last run file 20:54 to 00:07, including the wait for the design-decisions answer and one bug found by simulation and repaired. Full Motorola, TI and NSC scope. |
| Verify (Step 3) | Not measured | **Pending** | Excludes engineering reruns. |

Completion means a validated response, not first token. Record setup separately from the run.

## 8. Troubleshooting, cleanup and extensions

- **Chat stuck on "Cancelling…" or "Could not switch agents":** don't interrupt a running response. If it persists after the reply ends, close the chat tab and reopen the same chat from **Sessions** once.
- **The design-decisions question is too long to scroll or answer:** don't cancel. Type the first choice (for example *Approve all recommendations*) in the chat box and send it. If the question was already cancelled, nothing is lost: send *Approve the recommended decisions as proposed, write knowledge/CORESPI_HB.md, and continue Step 2 in the same results folder without redoing the specification.*
- **Agents not found in Step 2:** the chat wasn't reopened after Step 1. Close the tab and reopen the same chat from **Sessions**; don't reinstall.
- **Engine unavailable:** run `podman machine start` (or start Docker), then retry the step. Don't install a second engine.
- **`crun: open memory.max ... No such file or directory`, or `controller cpu/pids is not available`:** Podman's machine is rootless and can't apply the agents' resource limits. Switch it to root mode (`podman machine stop`, `podman machine set --rootful`, `podman machine start`), rebuild the three images, and rerun Step 1. Don't remove the limits from the agents.
- **"The handbook has changed" (about 0.5 KB larger):** the Discovery app added a "Made with AI" label to the end of the PDF. The content is unchanged and it passes the section 5 check; don't download it again.
- **Image build fails:** keep the build log; check network access to the registries in the Dockerfiles. Don't switch to unpinned images.
- **Lint fails (for example `always-comb`, `line-length`):** expected repair loop. Route diagnostics to `chip-rtl-design`, then rerun all checks on the new RTL. `always_comb` means the RTL is a SystemVerilog subset; tools need SystemVerilog mode.
- **Report exits 2 with "VCD exceeds 1000000 value records":** rerender to a new file with an explicit `--max-changes` limit; don't drop transitions.
- **Python not found (exit 9009 on Windows):** run the renderer inside a tool container instead of the Windows Store alias.
- **Cleanup:** containers run with `--rm`. Remove images with `podman image rm <tag>` (or `docker image rm`) if you need the space. Keep or delete `results/<run-id>/` per your policy. Nothing is created in the cloud.
- **Not covered:** the owner's internal variant also used the Microchip Catalog and a Bookshelf of design papers; neither is part of this public guide.

## 9. Publication checklist

- [x] Owner's fixed prompt reproduced verbatim; public variant agreed with the owner (no Catalog, no Bookshelf, handbook from Microchip's public link).
- [x] Handbook link rechecked on 2026-12-17; size and SHA-256 match.
- [x] Agents and report skill pinned to one catalog revision; acceptance criteria explicit.
- [x] Fresh end-to-end run from a new project on Windows 11 x64 (2026-12-29), with setup and run times recorded.
- [ ] Install path tested on a machine without Podman or Docker.
- [ ] Owner review of the public variant.
