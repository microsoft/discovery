# Validated Scenario CMS — Moisturizer Formulation

## Checklist

1. **[Set up the Bookshelf](#step-1-set-up-and-confirm-the-environment).** Open a [new project chat](#before-you-start-open-a-project-and-a-chat) and send prompt **A** (or **B** if you have the files). Create the shelf when chat asks. Reply **Yes** when all **13 papers** show **Successful**. Chat then checks one citation.
2. **[Run the experiment](#step-2-run-the-experiment).** Discovery shows the inputs, Scientific Reasoning assesses them, then bo-doe fits one approved batch of five. **Already see five observations, six targets and the paper 02 citation? Go straight to [the Scientific Reasoning prompt](#2b-scientific-reasoning-assess-the-trade-offs).**
3. **[Verify the results](#step-3-check-your-results-against-the-acceptance-criteria).** When chat links the three result files, send the verification prompt to **Discovery**. Chat checks all 15 criteria, gives a verdict and stops.

## What this Validated Scenario does

Formulation scientists develop a product by making a few versions, measuring them, and deciding what to make next. Each round of lab work is slow and expensive, so the choice of what to test next matters.

This Validated Scenario plans the next round for a light, pumpable daily face lotion for normal-to-dry skin. A lab has already made and measured **five sample formulations** (synthetic data supplied with this guide). Each sets **nine variables**: eight ingredient percentages (glycerin, niacinamide, hyaluronic acid, peptide, Centella extract, ceramide, an emollient blend and a thickener) plus pH. Each was scored on **six targets**: day-28 hydration, water-loss (TEWL) reduction, viscosity, tack, stability and raw-material cost. One sample meets the first five targets but costs **USD 5.60/kg**, against a **USD 4.60/kg** limit. None meets all six.

In one Discovery chat, you will:

- Build a **Bookshelf**, a searchable library of **13 skincare papers**, and check that it cites them correctly.
- Use **Scientific Reasoning** to read the papers and the five samples, and explain the trade-offs, with citations.
- Use **bo-doe** (Bayesian optimization and design of experiments) to fit a model for each of the six targets and **recommend five new formulations** for the lab, each with a reason and predicted results with uncertainty.
- Get three files: `batch-2.json` for the lab, `recommendation.md` (a written report) and `report.html` (an interactive report).
- **Check the run against 15 acceptance criteria**, so you can see it did what it claims.

Five samples are very few for nine variables, so the models are weak and the predictions are not measurements. The point is a well-reasoned next round of experiments, not a finished product. This plans one round only; it doesn't run the lab or later rounds.

## What you need

| Requirement | Details |
|---|---|
| Discovery app | [Download](../../../README.md) · [Install guide](../../../docs/discovery-app/install.md). Your project needs Bookshelves and **Scientific Reasoning**. Step 2 also uses [bo-doe](https://github.com/microsoft/discovery/tree/1ca7240225adf87328cebe47db1dd271503408f4/agents/bo-doe) and its local container; chat sets them up for you. |
| Models | Use **GPT-6.1-sol** for both chat and Bookshelf answers. If it isn’t listed, choose its newer version or an equivalent model and record what you used. |
| Papers | The [13 reference PDFs](Validated-Scenario-CMS-Moisturizer-Formulation.md#reference-papers) total about 25 MB. Confirm you may upload and index each edition for your intended use. |
| Local experiment | No container engine is needed for Step 1. Step 2 uses a running **Podman or Docker** engine to fit the models. You don’t need both or a preinstalled agent. If neither engine is installed, chat should offer local Podman setup before the fit. |
| Computer / disk | No client OS, architecture or storage minimum has been validated for this package. The project needs space for the approved papers, their index and the output files. |

## How long it takes

| Stage | Time |
|---|---|
| 1. Set up and index | Not measured for this set. Time indexing separately from downloads and enrichment; indexing must take **under 20 minutes** to pass. |
| 2. Recommend five formulations | Not measured. Record the time to produce the batch and reports. |
| 3. Verify the outputs | Not measured. Record the time to check the three files. |

## What's in the files

- [Formulation brief](files/round-2-input.md) and [five observations](files/round-1-observations.csv): nine formulation settings and six outcomes for each experiment.
- [Lab JSON schema](files/batch-2.schema.json): the format and bounds for the next five experiments. It contains no example results.
- [Paper sources](files/paper-sources.json): titles, article links, use terms and checksums for identifying the correct editions. The papers stay with their publishers and archives.

## Before you start: open a project and a chat

1. **Open Discovery.** Click **Projects → New project**.
2. **Choose a folder.** Under **Downloads**, choose or create an empty folder such as `Validated-Scenario-CMS-Moisturizer`. Select it and click **Open local project**.
3. **Open a chat.** Click **New session**. In the model menu, choose **GPT-6.1-sol** (or its newer version or an equivalent). Use this chat for all three steps.

## Run it in three steps

Choose Step 1 **A or B**, not both. After that, chat should name the next agent and give you one message to copy. The same messages are boxed below. Send **only the box for where you are**, in the same chat.

### Option A: the assistant downloads the files (recommended)

Go straight to [Step 1](#step-1-set-up-and-confirm-the-environment) and paste **A**. The guide link is in the prompt. Chat asks before downloading the four input files and the 13 permitted PDFs.

### Option B: download the files yourself

1. **Save the guide.** Under [Supporting files](#supporting-files), right-click **Download the guide**, choose **Save link as**, and save the Markdown file in your project folder.
2. **Save the four inputs.** Create a `files` folder beside the guide. Save each **Download** link in the [supporting-files table](#supporting-files) there, using the filename shown. Get the guide and inputs from the same revision.
3. **Save the papers.** Create an empty `cms-papers` folder beside `files`. Open the [paper table](Validated-Scenario-CMS-Moisturizer-Formulation.md#reference-papers). For each edition you may index, right-click its PDF link, choose **Save link as**, and use the filename shown, not the browser’s suggested name.
4. **Check the folder.** You need **13 PDFs**, numbered **01–13** for new downloads. Older filenames are fine if the files match the recorded sizes and checksums. Keep the guide, CSV and JSON files out of `cms-papers`.
5. **Attach the guide.** Use the attachment button in the same chat to select the saved guide. Keep the four inputs in the project's `files` folder.
6. Go to [Step 1](#step-1-set-up-and-confirm-the-environment) and paste **B**. Chat checks your copies; it does not download replacements.

### About approval boxes

Discovery shows an approval box the first time chat wants to use each kind of action, such as running a command, opening a web link, reading or writing a file, or calling an agent. It's there so you can see what's about to run.

- **To review each action,** click **Allow once**. The scenario works the same way, with more clicks.
- **To move faster,** click the blue button if it says **Allow for this session** (or **Allow all for this session**). Otherwise click the **▾ arrow** next to **Allow once** and choose the **session** option. Do this each time a new box appears.
- **What that allows:** chat can repeat that kind of action without asking again, in this chat only, until you close or reopen it. It doesn't apply to other chats or projects.
- **What it doesn't skip:** chat's own Yes/No questions before it downloads, installs or starts the computation. You still answer those.
- **Why you see several:** each kind of action asks once, so expect a few boxes at the start of each step. If you reopen the chat, they start again.

### Step 1: Set up and confirm the environment

Use **Discovery** for Step 1. In the local chat, no agent tag beside the model means you’re using Discovery. If a specialist tag is there, click its **×** to return to Discovery.

**Send prompt A or B below.** For approval boxes, see [About approval boxes](#about-approval-boxes).

**A. Discovery — copy and send if the assistant should download the files:**

```text
Help me create a new moisturizer Bookshelf in this project using this guide:
https://github.com/microsoft/discovery/blob/main/validated-scenarios/cms/moisturizer-formulation/Validated-Scenario-CMS-Moisturizer-Formulation.md
Ask once before downloading the four inputs and 13 PDFs. Save new PDFs in cms-papers in my project.
Verify sizes and SHA-256; reuse matching files without overwriting them. Report counts, not file cards.
Show the guide’s formatted “Your turn: create the Bookshelf” instructions in chat and wait for my Yes.
Then query the shelf yourself. Show the paper 02 citation and supporting passage from its answer.
If they match, say “Your Bookshelf is ready. Next: Step 2 — Run the experiment.” Link that step.
Show “Next agent: Discovery” and “Copy and send:” followed by the guide’s exact 2A prompt in its own
text block. At later handoffs show only the next applicable prompt the same way. Wait for my reply.
Otherwise say what failed and how to resume. Leave the experiment tools and model fit for Step 2.
```

**B. Discovery — copy and send if you downloaded the files** (guide attached; [Option B instructions](#option-b-download-the-files-yourself)):

```text
Help me create a new moisturizer Bookshelf in this project using the attached guide.
Use the four inputs in files and the 13 PDFs in cms-papers. Don’t download anything.
Verify sizes and SHA-256, regardless of PDF filename. Report counts, not file cards.
Show the guide’s formatted “Your turn: create the Bookshelf” instructions in chat and wait for my Yes.
Then query the shelf yourself. Show the paper 02 citation and supporting passage from its answer.
If they match, say “Your Bookshelf is ready. Next: Step 2 — Run the experiment.” Link that step.
Show “Next agent: Discovery” and “Copy and send:” followed by the guide’s exact 2A prompt in its own
text block. At later handoffs show only the next applicable prompt the same way. Wait for my reply.
Otherwise say what failed and how to resume. Leave the experiment tools and model fit for Step 2.
```

**While Step 1 runs:**

- **A:** Approve the listed downloads together. **B:** If chat cannot read a saved file, make it available rather than downloading it again.
- **Both:** Wait for chat to verify all **13 PDFs** before creating the Bookshelf.

#### Your turn: create the Bookshelf

When all **13 papers** show **`Successful`**, stay with **Discovery**. **Copy and send:**

```text
Yes
```

This confirms indexing only. Discovery checks the paper 02 citation and gives you prompt 2A.

### Step 2: Run the experiment

#### 2A. Discovery: show the inputs

After the shelf check, stay with **Discovery**. **Copy and send:**

```text
Run the experiment. Show the five observations, six targets, factor bounds, shelf name and paper 02 citation.
Do not install anything or run a fit. Give me the Scientific Reasoning prompt next.
```

**Expected:** A table of observations and targets, plus the paper 02 citation. If you already see these, **do not repeat 2A**. They are the briefing, not the recommendations.

#### 2B. Scientific Reasoning: assess the trade-offs

When the briefing finishes (the square **Stop** button disappears), click **+ → Agent → Scientific Reasoning** below **Ask anything**. Its name appears beside the model. Leave the **GPT** menu alone. **Copy and send:**

```text
Assess the trade-offs and write a literature review. Query this Bookshelf and use the five observations and six targets above.
Give bo-doe cited guidance on what to test and where the evidence is uncertain. Do not run a fit.
```

**Expected:** A Scientific Reasoning run reference and a completed assessment with citations, uncertainties and guidance for bo-doe. If reasoning is denied, stop here; the briefing is not a substitute.

**Set up bo-doe — Discovery.** Click **×** on the **Scientific Reasoning** tag to return to **Discovery**. **Copy and send:**

```text
Prepare the fit. Install bo-doe for this project with the guide's Local Copilot installer and reuse
anything already working. If Podman or Docker is missing, offer to install Podman. Ask me Yes/No once
before any install, start or build. Keep the saved assessment. Stop when ready; do not run a fit.
```

Click **Yes** if you agree. When Discovery says bo-doe is ready, **close this chat tab and reopen the same conversation from Sessions** so bo-doe appears in the agent list. A `401 Unauthorized` from a catalog check does not block this local setup.

#### 2C. bo-doe: fit one batch

In the reopened chat, click **+ → Agent → bo-doe**. **Copy and send only if you approve this batch:**

```text
Fit one batch. I approve one batch of five proposals for this run. Use the completed Scientific
Reasoning assessment and observations 1.1–1.5. Fit all six outcomes in your local bodoe container
(Podman or Docker), not a catalog endpoint. Use predictions and uncertainty against all six targets
to choose five distinct formulations. Link batch-2.json, recommendation.md and the self-contained
interactive report.html. Stop after this batch. Do not resubmit if a fit is running, completed or
its status is unknown.
```

Let it finish; don't stop or interrupt the turn. It takes a few minutes.

**Expected:** Links to three files: the batch, the recommendation and the interactive report. Only then go to Step 3.

<a name="step-3-verify-your-results-against-the-validated-reference"></a>

### Step 3: Check your results against the acceptance criteria

**Agent: Discovery.** Once all three files are linked, click **×** on the **bo-doe** tag to return to Discovery in the same chat. **Copy and send:**

```text
Verify this run against all 15 criteria in section 6. Open and link the three outputs, check the five
formulations and their water balance, and show one row of evidence per criterion. Don’t rerun anything.
Finish with “Verification complete” and a one-sentence verdict: PASS only for 15/15, FAIL for an
observed failure, NOT VERIFIED for missing evidence without a failure, or NOT RUN if nothing ran. Stop.
```

**What you'll see:** A 15-row table with evidence, links to all three outputs and a one-sentence verdict. An observed failure is **FAIL**; missing evidence is **not verified**. If nothing ran, the verdict is **NOT RUN**.

**Done when:** You have a verdict for this run. A pass requires **15/15** with evidence. It means the workflow produced a supported plan, not that the lab targets have been met.

**Something went wrong?** Record the step, model, elapsed time and exact error. Remove personal paths, project details and licensed paper text before sharing.

## Supporting files

[Download the guide](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/Validated-Scenario-CMS-Moisturizer-Formulation.md). Save these four inputs in `files`. The [13 paper downloads](Validated-Scenario-CMS-Moisturizer-Formulation.md#reference-papers) go in `cms-papers` instead.

| Original filename | Bytes | SHA-256 | Purpose | Download |
| --- | ---: | --- | --- | --- |
| `round-2-input.md` | 4597 | `6519b0194321675c4718838ea7afb8b3aaa48d7861f2990fd91a23b5c1bc576a` | Formulation brief and targets | [Download](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/round-2-input.md) |
| `round-1-observations.csv` | 585 | `bc89894b2ee21d6320773c6dcd738549557b0d556bda9b5cc24c096ebfb65081` | Five synthetic starting observations | [Download](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/round-1-observations.csv) |
| `batch-2.schema.json` | 1560 | `a334716074b9bae83e26bea49fb6fdbde3d6b23a1892426a4b7b85ada8a0f6cc` | Format and bounds for batch 2 | [Download](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/batch-2.schema.json) |
| `paper-sources.json` | 8814 | `b0c148851e25f062aad6e493c7b91f5f182543f0ffde0e28ba3f094e01a43ed3` | Paper filenames, editions, licenses and checksums | [Download](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/paper-sources.json) |

## Status and next steps

- **Inputs checked:** All 13 papers have recorded editions and checksums. The PDFs are linked, not redistributed.
- **One end-to-end run (December 14, local Discovery app with Podman):** Bookshelf, Scientific Reasoning assessment, one local bo-doe fit of six models and all three outputs; verification reported 15/15. Indexing took about 53 s from the ingest record. Independent rerun by the scenario owner pending.
