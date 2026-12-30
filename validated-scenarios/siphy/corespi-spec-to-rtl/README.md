# Validated Scenario SiPhy — CoreSPI Specification to Verified RTL

## Checklist

1. **[Set up](#step-1-set-up-and-confirm-the-environment).** Open a [new project chat](#before-you-start-open-a-project-and-a-chat) and send the Step 1 prompt. Chat tells you what it found and what it needs to set up; click **Yes** to continue. When chat says setup is ready, close the chat tab and reopen the same chat from **Sessions**.
2. **[Run the experiment](#step-2-run-the-experiment).** Send the Step 2 prompt. If chat asks about a choice the handbook leaves open, pick an option. Wait for the results links.
3. **[Verify the results](#step-3-check-your-results-against-the-acceptance-criteria).** Send the Step 3 prompt. Chat checks every acceptance criterion, builds the HTML report and gives a verdict.

Stay with **Discovery** for all three steps. It calls the four chip agents for you.

## What this Validated Scenario does

Chip designers turn a written specification into hardware code (RTL), then
check and simulate that code before it goes anywhere near silicon. Each check
uses a different tool, and a change to the code means running all of them again.

This Validated Scenario does that end to end for **CoreSPI**, a serial
peripheral interface (SPI) controller. It starts from Microchip's public
CoreSPI handbook (HB0089, version 5.2) and, in one Discovery chat, four chip
agents work in order:

- **hardware-spec-dev** reads the handbook and writes a reference specification, marking what the handbook defines and what is an original design choice.
- **chip-rtl-design** writes synthesizable Verilog and runs design checks (synthesis, latches, resets, undriven nets).
- **chip-rtl-lint** checks the code with the default lint rules and canonical formatting.
- **chip-functional-verification** writes its own self-checking testbench, simulates the design and records a waveform (VCD).

If any check changes the code, all checks run again on the final version.
You get the specification, RTL, testbench, waveform, logs, a short results
summary and an offline HTML report, all in one `results/<run-id>/` folder.

The RTL is an original implementation written from the handbook. It is not
Microchip's CoreSPI IP, and a pass means the checks above passed. It is not
timing closure, formal proof or silicon signoff.

## What you need

| Requirement | Details |
|---|---|
| Discovery app | [Download](../../../README.md) · [Install guide](../../../docs/discovery-app/install.md). |
| Model | Use **GPT-6.1-sol**. If it isn't listed, choose its newer version or an equivalent model and record what you used. |
| Container engine | The three chip tools run in local containers, so you need **one** running engine: **Podman** (recommended, free) or Docker. If you have neither, chat offers to install Podman in Step 1. Podman must run in **root mode** so the tools can be limited to 2 CPUs and 4 GB; if yours doesn't, chat offers to switch it, which restarts Podman's machine. Docker Desktop is not required. |
| Internet | Step 1 downloads the four agents, the report skill, the handbook (about 0.5 MB) and the tool images' base layers. Step 2 runs offline. |
| Computer | Windows 11 x64 recommended. The tool images are `linux/amd64`. Each tool container uses up to 2 CPUs and 4 GB of memory. Allow about 10 GB of disk for the images. No minimum has been validated. |
| Python | Not required. The report renderer uses Python 3.10+ if installed; otherwise it runs inside one of the tool containers. |

## How long it takes

| Stage | Time |
|---|---|
| 1. Set up | Total not timed. In one run with Podman already installed, the longest image build took about 8 minutes. Installing Podman adds time; later runs reuse the images. |
| 2. Run the experiment | About 3 hours in one run, including answering the design-decisions question and an automatic bug fix. |
| 3. Verify the results | Not measured. |

## What's in the files

- [Sources](files/sources.json): the handbook's download link, size and SHA-256, plus the pinned catalog revision of the four agents and the report skill. The handbook stays with Microchip; this repository doesn't host it.

## Before you start: open a project and a chat

1. **Open Discovery.** Click **Projects → New project**.
2. **Choose a folder.** Under **Downloads**, create an empty folder such as `Validated-Scenario-SiPhy-CoreSPI`. Select it and click **Open local project**.
3. **Open a chat.** Click **New session**. In the model menu, choose **GPT-6.1-sol** (or its newer version or an equivalent). Use this chat for all three steps.

## Run it in three steps

Copy each prompt into the same chat, in order, and wait for each step to finish before sending the next. Don't stop a response while it's running; that can leave the chat stuck on **Cancelling…**.

### About approval boxes

Discovery shows an approval box the first time chat wants to use each kind of action, such as running a command, opening a web link, reading or writing a file, or calling an agent. It's there so you can see what's about to run.

- **To review each action,** click **Allow once**. The scenario works the same way, with more clicks.
- **To move faster,** click the blue button if it says **Allow for this session** (or **Allow all for this session**). Otherwise click the **▾ arrow** next to **Allow once** and choose the **session** option. Do this each time a new box appears.
- **What that allows:** chat can repeat that kind of action without asking again, in this chat only, until you close or reopen it. It doesn't apply to other chats or projects.
- **What it doesn't skip:** chat's own Yes/No questions before it downloads, installs or starts the computation. You still answer those.
- **Why you see several:** each kind of action asks once, so expect a few boxes at the start of each step. If you reopen the chat, they start again.

### Step 1: Set up and confirm the environment

**Discovery — copy and send:**

```text
Set up this Validated Scenario: https://github.com/faranm-stack/discovery/blob/docs/siphy-corespi-scenario/validated-scenarios/siphy/corespi-spec-to-rtl/Validated-Scenario-SiPhy-CoreSPI-Spec-to-RTL.md
Read the guide and follow its section 5 setup. Check whether this computer already has Podman or Docker, the four chip
agents, the chip-report-gen skill and the three tool images. Tell me what you found and will reuse, and what you need
to set up, then ask me once, as a Yes/No question, before using, installing, starting or building anything. Download the handbook into sources/ and
verify it as the guide's section 5 describes. Do not run the design flow. When everything is ready, tell me to close this chat tab and
reopen it from Sessions, then show the Step 2 prompt in its own text block and wait.
```

**What you'll see:** chat lists what's **already on this computer** (for example, Podman or Docker) and will be used, and what it **needs to set up**, such as installing Podman, switching it to root mode, adding the four agents and building the three tool images. One Yes/No question covers both. If you have nothing installed, it sets up everything. After you click **Yes**, chat sets up and checks everything, then says setup is ready.

**Then:** close the chat tab and reopen the **same chat** from **Sessions** on the left, so the four new agents are loaded. Don't start a new session.

### Step 2: Run the experiment

**Discovery — copy and send:**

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

**What you'll see:** a few approval boxes again, because reopening the chat starts a new session. See [About approval boxes](#about-approval-boxes). Before writing RTL, chat saves its recommended design decisions to a file in the results folder and asks one short question; choose **Approve all recommendations** unless you want changes. Then chat calls the four agents in order. Design repairs and repeated simulations are normal; each is kept in the results folder. It finishes with PASS or the actual failure, links to the files, and the Step 3 prompt.

### Step 3: Check your results against the acceptance criteria

**Discovery — copy and send:**

```text
Verify this run against the acceptance criteria in section 6 of the guide. Don't rerun any engineering.
Show one row per criterion with PASS, FAIL or NOT VERIFIED and the evidence. Confirm the design checks, lint,
formatting and simulation all used the same final RTL hash. Then use the chip-report-gen skill to build the offline
HTML report in the run folder, and link it with the specification, RTL, testbench, waveform and results summary.
Finish with "Verification complete" and a one-sentence verdict.
```

**What you'll see:** a table of the acceptance criteria with evidence, links to every output, an HTML report and a one-sentence verdict. **PASS** means the requested checks passed on the final RTL; open limitations are listed separately.

**Something went wrong?** Note the step, the model and the exact error. Remove personal paths before sharing, then [report it](https://github.com/microsoft/discovery/issues/new?template=validated-scenario-feedback.yml).

## Supporting files

| File | Purpose |
|---|---|
| [`files/sources.json`](files/sources.json) | Handbook link, size and SHA-256; pinned agent and skill sources. |
| [Full guide](Validated-Scenario-SiPhy-CoreSPI-Spec-to-RTL.md) | Setup details, the owner's fixed prompt, acceptance criteria and troubleshooting. |

## Status and next steps

- **Inputs checked:** the handbook link was rechecked on 2026-12-17 and matched the recorded size and SHA-256.
- **Validated once:** a fresh run on 2026-12-29 passed design checks, lint, formatting and simulation on the same final RTL (29,211 comparisons, zero mismatches), covering Motorola modes 0-3, TI and NSC in both roles. The owner's earlier reference run used the Microchip Catalog and an existing specification; this public version replaces those with the handbook download.
