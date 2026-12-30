# Validated Scenario Bookshelf — SCLC Treatment Literature Research

## Checklist

1. Install the [Discovery app](../../../README.md) and sign in.
2. Create a project in a new `Downloads\Validated-Scenario-SCLC-Bookshelf` folder and click **New session**.
3. Select **GPT-6 Astra**, or its newer version or an equivalent model if it's no longer listed.
   *(Prefer to download the papers yourself? Do [option B](#option-b-download-the-files-yourself) here.)*
4. Send the [Step 1 prompt](#step-1-set-up-and-confirm-the-environment): download the papers and build the Bookshelf.
5. Send the [Step 2 prompt](#step-2-run-the-experiment): ask the research question.
6. Send the [Step 3 prompt](#step-3-check-your-answer-against-the-acceptance-criteria): **your answer**, checked against the acceptance criteria.

## What this Validated Scenario does

A **Bookshelf** is a searchable library you build inside Discovery from your
own documents. The assistant answers questions using only those documents and
cites which paper each fact comes from.

In this Validated Scenario you build a Bookshelf from **15 open-access research papers
on small-cell lung cancer (SCLC)**, an aggressive lung cancer. The papers
include treatment guidelines, reviews and clinical studies on first-line
chemo-immunotherapy, second-line drugs such as lurbinectedin and topotecan,
and newer DLL3-targeted drugs such as tarlatamab.

Then you ask one fixed research question: *what are the current treatment
options for extensive-stage SCLC, and what does the evidence say?* You get a
written answer where every claim cites one of the 15 papers, plus a comparison
table and a list of what the papers can't answer.

This is literature research, not medical advice. The answer only reflects
these 15 papers.

## What you need

| Requirement | Details |
| --- | --- |
| Discovery app | Download it from the [Discovery download page](../../../README.md) and follow the [install guide](../../../docs/discovery-app/install.md). |
| Sign-in | A GitHub account with a GitHub Copilot subscription. |
| Model | Validated with **GPT-6 Astra** (`gpt-6-astra`). If it's no longer in the model menu, choose its newer version or an equivalent model. |
| Computer | Windows 11, 64-bit. Tested on Windows 11 x64 (two complete runs, 2026-11-18); other systems not tested. |
| Disk space | About 1 GB free. |
| Internet | Needed to download about 18 MB of papers. |
| Container runtime | None needed. You don't need Docker, Docker Desktop or Podman. |

No Python or Azure setup needed.

## How long it takes

From two runs on Windows 11 (2026-11-18). Your times will vary.

| Stage | Time |
| --- | --- |
| 1. Set up and confirm (download papers, build and index the Bookshelf) | 5 to 15 minutes: about 1 to 3 minutes to download and check the papers, the rest to fill in the Bookshelf form and wait for indexing. |
| 2. Ask the research question | About 5 to 6 minutes. |
| 3. Check the answer | About 2 to 3 minutes. |

## What's in the files

The 15 papers are listed with exact sizes, checksums and download links in
**section 2 of the [guide](Validated-Scenario-Bookshelf-SCLC-Literature.md)**. They
come straight from PubMed Central's open-access collection and are licensed
CC BY 4.0. They are not stored in this repository.

- **[manifest.json](files/manifest.json):** full details for each paper: title, journal, year, DOI, licence, download link and checksum.
- **[selection_sclc.json](files/selection_sclc.json):** the 15 paper IDs and each one's role (6 reviews or guidelines, 9 primary studies).

## Before you start: open a project and a chat

1. **Open Microsoft Discovery.** Sign in with your GitHub account if it asks.
2. **Create a project.** The app opens on **Projects**. Click **New project**.
   In the folder window, click **Downloads** on the left, then click
   **New folder** at the top left. Name it `Validated-Scenario-SCLC-Bookshelf`, click
   it once to select it, and click **Open local project**. (Avoid
   OneDrive-synced folders such as Documents or Desktop.)
3. **Open a chat.** Click **New session** on the left.
4. **Select the model.** In the chat box, open the model menu and choose
   **GPT-6 Astra** (or its newer version or an equivalent model if it's no longer listed).

## Run it in three steps

Copy each prompt into the chat in order. Wait for each step to finish before
sending the next one.

There are two ways to get the papers. Pick one:

### Option A: the assistant downloads the files (recommended)

Nothing to do yet. Go straight to
[Step 1](#step-1-set-up-and-confirm-the-environment) and use the **A** prompt.

### Option B: download the files yourself

1. Open the [guide](Validated-Scenario-Bookshelf-SCLC-Literature.md) and go to the
   paper table in section 2.
2. In your `Validated-Scenario-SCLC-Bookshelf` folder, create a folder named
   `sclc-papers`.
3. For each of the 15 papers, right-click **Download**, choose
   **Save link as**, and save it into `sclc-papers`. Keep each filename
   exactly as it is (for example `PMC10378571.1.pdf`).
4. Check that `sclc-papers` has exactly 15 PDF files.
5. In the chat, attach the guide: click the attachment button, select
   `Validated-Scenario-Bookshelf-SCLC-Literature.md` (download it first with
   **Download raw file** on its GitHub page), and click **Attach files**.

### About approval boxes

Discovery shows an approval box the first time chat wants to use each kind of action, such as running a command, opening a web link, reading or writing a file, or calling an agent. It's there so you can see what's about to run.

- **To review each action,** click **Allow once**. The scenario works the same way, with more clicks.
- **To move faster,** click the blue button if it says **Allow for this session** (or **Allow all for this session**). Otherwise click the **▾ arrow** next to **Allow once** and choose the **session** option. Do this each time a new box appears.
- **What that allows:** chat can repeat that kind of action without asking again, in this chat only, until you close or reopen it. It doesn't apply to other chats or projects.
- **What it doesn't skip:** chat's own Yes/No questions before it downloads, installs or starts the computation. You still answer those.
- **Why you see several:** each kind of action asks once, so expect a few boxes at the start of each step. If you reopen the chat, they start again.

### Step 1: Set up and confirm the environment

**A. The assistant downloads the papers:**

```text
Set up this Validated Scenario: https://github.com/microsoft/discovery/blob/main/validated-scenarios/bookshelf/sclc-literature/Validated-Scenario-Bookshelf-SCLC-Literature.md
Read the guide and explain the experiment. Ask before downloading the 15 papers into sclc-papers in this project. Verify every size and SHA-256 before building the shelf.
If your tools can create and index the shelf, ask my permission first. With approval, add all 15 PDFs, wait for indexing to finish and report the answer model if known.
Report counts, not file cards or a per-file table. If I need to use the form, show the guide’s formatted “Your turn: create the Bookshelf” instructions as your final chat message, not in a step, link or question tool, then wait for my Yes. Make no tool calls while indexing.
Ask the indexed shelf the guide’s short test question, not the research question. Show the real answer and its citation to one of the 15 papers. Only if readiness passes, say Ready and include this clickable link in your final reply: [Step 2: Run the experiment](https://github.com/microsoft/discovery/blob/main/validated-scenarios/bookshelf/sclc-literature/README.md#step-2-run-the-experiment). Say: Copy the Step 2 prompt and paste it in this chat.
If blocked, say Blocked, list the checks that passed, name the specific missing or failed item and give the next action. Stop without starting Step 2.
```

**B. You downloaded the papers yourself** (guide attached):

```text
Read the attached guide and explain the experiment. Use the 15 papers already in sclc-papers in this project; don’t download anything. Verify every size and SHA-256 before building the shelf.
If your tools can create and index the shelf, ask my permission first. With approval, add all 15 PDFs, wait for indexing to finish and report the answer model if known.
Report counts, not file cards or a per-file table. If I need to use the form, show the guide’s formatted “Your turn: create the Bookshelf” instructions as your final chat message, not in a step, link or question tool, then wait for my Yes. Make no tool calls while indexing.
Ask the indexed shelf the guide’s short test question, not the research question. Show the real answer and its citation to one of the 15 papers. Only if readiness passes, say Ready and include this clickable link in your final reply: [Step 2: Run the experiment](https://github.com/microsoft/discovery/blob/main/validated-scenarios/bookshelf/sclc-literature/README.md#step-2-run-the-experiment). Say: Copy the Step 2 prompt and paste it in this chat.
If blocked, say Blocked, list the checks that passed, name the specific missing or failed item and give the next action. Stop without starting Step 2.
```

**While Step 1 runs:**

- **Approval boxes:** see [About approval boxes](#about-approval-boxes).

#### Your turn: create the Bookshelf

If Discovery asks you to create the Bookshelf, it shows **Your turn: create the Bookshelf** as a normal chat message with numbered steps and exact field values. Follow them in **AI capabilities**. When all **15 papers** show **`Successful`**, stay with **Discovery**. **Copy and send:**

```text
Yes
```

If Discovery created the shelf with your permission, don’t create another.

**Done when:** all 15 papers pass their checksum, the Bookshelf shows
**Successful** (in green), and the test question comes back with a citation.

**If you see "Tool execution failed", or a step shows no new messages for
10 minutes outside the manual indexing wait:** click **New session** and paste the same step's prompt again.
Papers and your Bookshelf are kept.

**What you'll see when Step 1 finishes:** the assistant stops and waits for
you. Its last message says something like *"Everything is ready for the
research step. All 15 PDFs passed size and SHA-256 verification ... The
research question has not been asked."* It then shows:

- the short test question and its answer, with the cited paper under
  **Sources** (you can open the PDF there);
- a one-line count: all 15 papers passed size and SHA-256, 18,433,195 bytes.

It may also say it can't confirm the answer model itself. That's expected.
After **Ready**, use the Step 2 link in the reply and paste the prompt into the same chat. If **Blocked**, follow the stated next action instead.

### Step 2: Run the experiment

The assistant asks the Bookshelf this question (from section 6 of the guide):

> Using only the sclc-literature Bookshelf, summarise the current treatment options for extensive-stage small-cell lung cancer. Cover: (1) first-line chemo-immunotherapy and who is eligible; (2) second-line options after platinum-based chemotherapy, including lurbinectedin and topotecan-class agents; (3) DLL3-targeted therapy, including tarlatamab; and (4) what molecular subtypes or biomarkers suggest about who benefits. For every claim, cite the paper it comes from. End with a short table comparing the second-line options and a list of questions these papers cannot answer.

**A or B (same prompt either way):**

```text
Ask the research question in section 6 of the guide, using only the sclc-literature Bookshelf. Show me the full answer with a citation for every claim, the second-line comparison table and the list of questions the papers can't answer. Tell me how long it took.
End your reply with "Next: Step 3 — copy and send:" and the guide's exact Step 3 prompt in its own text block. Then wait.
```

**Done when:** you have a full written answer with citations. The assistant
stops again after the answer; paste the Step 3 prompt into the same chat.

### Step 3: Check your answer against the acceptance criteria

**A or B (same prompt either way):**

```text
Check your answer against the acceptance criteria in section 6 of the guide. Show me a table of each check with pass or fail: it cites only these 15 papers; it mentions durvalumab, lurbinectedin, topotecan, belotecan, nab-paclitaxel and tarlatamab; it cites at least one review (R1-R6) and at least one primary study (P1-P9); and it has the four parts, the table and the not-covered list. Then pick five claims and show me the exact passage in the cited paper that supports each one. Tell me in one sentence whether this run passes.
```

**What you'll see:** a pass/fail table of the checks, then five claims with
the exact passage from each cited paper, then a one-sentence verdict. If the
table or the five passages are missing, send: `Show me the pass/fail table, the
five-claim citation audit and the one-sentence verdict.`

**Done when:** every check passes and the five spot-checked claims match
their papers.

**Something went wrong or was unclear?** In the same chat, send:
`Write a short problem report for this Validated Scenario: the scenario, the step, the model I used, my operating system, the exact error or reply, and what you tried. Leave out secrets, tokens and personal file paths.`
Then paste the report into a [Validated Scenario feedback issue](https://github.com/microsoft/discovery/issues/new?template=validated-scenario-feedback.yml).

## Supporting files

The 15 papers are listed with exact sizes, SHA-256 checksums and download
links in section 2 of the [guide](Validated-Scenario-Bookshelf-SCLC-Literature.md).
They are downloaded from PubMed Central, not stored in this repository.

| Original filename | Bytes | SHA-256 | Purpose | Download |
| --- | ---: | --- | --- | --- |
| `manifest.json` | 12,774 | `1acc677072de955f44393454cd3f66c856697e4d122b7c8208cd8842f3874711` | Each paper's title, journal, year, DOI, licence, download link and checksum | [Download](files/manifest.json) |
| `selection_sclc.json` | 1,541 | `c0229224c86755318948290d142729b14e78323d8b101b894e50a5c93c2b9246` | The 15 paper IDs and their roles (6 reviews or guidelines, 9 primary studies) | [Download](files/selection_sclc.json) |
