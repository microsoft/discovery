# Validated Scenario — CMS: Which five moisturizer formulations should we test next?

Use five sample formulations and 13 skincare papers to plan the next five experiments for a daily face lotion. Start with the [README checklist](README.md#checklist) or use the [prompts below](#copy-paste-prompts-same-as-the-readme).

1. **Set up the Bookshelf:** Create a new shelf when chat asks. After you reply **Yes**, chat checks a citation and gives you the prompt for Step 2.
2. **Run the experiment:** Scientific Reasoning assesses the evidence first. Then bo-doe uses that assessment and the five observations to fit the models and recommend one approved batch of five. Chat links three outputs.
3. **Verify results:** Chat checks the outputs against all 15 criteria, gives a verdict and stops.

### Required files

Use the guide and all four inputs from **the same revision**. The assistant can download and check them after you agree. If you already have them, attach the guide and make the other files available in the same project. Check file sizes and SHA-256 hashes before using them.

| Input | Bytes | SHA-256 | Why it is needed |
|---|---:|---|---|
| [Formulation brief](files/round-2-input.md) | 4597 | `6519b0194321675c4718838ea7afb8b3aaa48d7861f2990fd91a23b5c1bc576a` | Product requirements, sample observations, targets and requested outputs. |
| [Round-one observations](files/round-1-observations.csv) | 585 | `bc89894b2ee21d6320773c6dcd738549557b0d556bda9b5cc24c096ebfb65081` | The same five rows in machine-readable form; no thousands separators. |
| [Batch-two JSON schema](files/batch-2.schema.json) | 1560 | `a334716074b9bae83e26bea49fb6fdbde3d6b23a1892426a4b7b85ada8a0f6cc` | Validate the lab handoff: batch number, count, factor names, types, bounds and rationale. |
| [Paper sources](files/paper-sources.json) | 8814 | `b0c148851e25f062aad6e493c7b91f5f182543f0ffde0e28ba3f094e01a43ed3` | Article identifiers, license information and edition-specific checksums. |

The [13 reference papers](#reference-papers) are separate inputs. Their public PDF editions total 25,294,909 bytes. Each has a DOI, download link and checksum. Use copies you have permission to index; the repository does not host the papers.

**Download the files:** [guide](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/Validated-Scenario-CMS-Moisturizer-Formulation.md) · [formulation brief](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/round-2-input.md) · [observations CSV](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/round-1-observations.csv) · [output schema](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/batch-2.schema.json) · [paper sources](https://raw.githubusercontent.com/microsoft/discovery/main/validated-scenarios/cms/moisturizer-formulation/files/paper-sources.json).

## Copy-paste prompts (same as the README)

Choose Step 1 **A or B**, not both. Use the same chat for all three steps. Send only the box for where you are. **Already see five observations, six targets and the paper 02 citation? Go straight to [the Scientific Reasoning prompt](#2b-scientific-reasoning-assess-the-trade-offs).**

**How to hand off in this chat:**

At each handoff, end the reply with **Next agent:** and the actual name, the click if a switch is needed, then **Copy and send:** and a plain-text block containing **only the exact next prompt below**. Keep the labels outside the block. The scientist should not have to extract a command from a paragraph, paste the tables or open GitHub. Wait for their message. Displaying an approval prompt does not authorize a fit.

1. After the supported paper 02 answer, show **Your Bookshelf is ready. Next: [Step 2 — Run the experiment](https://github.com/microsoft/discovery/blob/main/validated-scenarios/cms/moisturizer-formulation/README.md#step-2-run-the-experiment)** and only the **2A** prompt. After that briefing, show only **2B**. Neither message authorizes setup or a fit.
2. After a **completed** Scientific Reasoning assessment, show **2C** if bo-doe is verified ready. Otherwise show only the **Set up bo-doe** prompt for Discovery. When setup is verified ready, show **2C**. If reasoning or setup is blocked, say why and do not offer a fit.
3. Only when bo-doe returns all three real outputs, link them and **Next: [Step 3 — Verify results](https://github.com/microsoft/discovery/blob/main/validated-scenarios/cms/moisturizer-formulation/README.md#step-3-check-your-results-against-the-acceptance-criteria)**. Give the Step 3 prompt for **Discovery**. After checking, show **Verification complete** and the evidence-backed verdict, then stop.

If the user sends a previously offered short reply (such as **Run the experiment**, **Assess the trade-offs** or **Verify results**), apply the corresponding prompt at that checkpoint; don’t ask them to send it again.

- [Option A: the assistant downloads the files](README.md#option-a-the-assistant-downloads-the-files-recommended). Use the guide link in prompt A.
- [Option B: download the files yourself](README.md#option-b-download-the-files-yourself). Follow the numbered download and attachment steps, then use prompt B.

### Step 1: Set up and confirm the environment

Use **Discovery** for Step 1. In the local chat, no agent tag beside the model means you’re using Discovery. If a specialist tag is there, click its **×** to return to Discovery.

**Send prompt A or B below. If a tool permission request appears:**

If the blue button already says **Allow all for this session**, click it once. Otherwise use the **▾ arrow** next to **Allow Once**, choose the **session** option, and confirm if the card stays open. Use this only for tools you trust. It applies to that session and scope, not every future chat or the experiment itself.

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

**B. Discovery — copy and send if you downloaded the files** (guide attached):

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
Assess the trade-offs. Query this Bookshelf and use the five observations and six targets above.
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

## 1. Recipe identity — required

| Field | Value |
|---|---|
| Scientific question | Given five observations of a light, pumpable lotion, which five formulations should the lab test next, and why? |
| Audience | Formulation scientists and experimental planners in Chemistry and Materials Science (CMS). |
| Reused / recomputed | Reuse the fixed observations and the specified publications. Build and query a fresh shelf; fit the models and select a fresh batch. Do not regenerate the observations. Proposed values may vary; reproduce the checks, not a particular optimum. |
| Owner / configuration | Andre Assis; reference workflow `cms-moisturizer-round-2`. |

## 2. Configuration matrix

| Component | Configuration and evidence |
|---|---|
| Reasoning and models | **Discovery** handles files and the shelf in Step 1. **Scientific Reasoning** is required for the Step 2 experiment, not for Step 1 or Step 3. Use **GPT-6.1-sol** for chat and Bookshelf answers, or record the newer or equivalent model actually selected. |
| Agents and tool | Scientific Reasoning queries the skincare Bookshelf; retain its query, answer and assessment. The selected [bo-doe](https://github.com/microsoft/discovery/tree/1ca7240225adf87328cebe47db1dd271503408f4/agents/bo-doe) agent (1.0.0) consumes that assessment and fits the models in its local `bodoe` container (Podman or Docker). No nested optimizer call or catalog endpoint is needed. |
| Sequence | Set up and check the shelf → Scientific Reasoning returns evidence and trade-offs → prepare bo-doe only if needed → approve and fit one batch → verify the three files and stop. No particular number of child tasks is a pass criterion. |
| Fixed training input | Eight ingredient percentages by mass plus pH; six response columns. TEWL means transepidermal water loss. The TEWL values are **positive percent reductions**, not absolute readings. IDs 1.1–1.5 are synthetic observations from the owner; do not represent them as new human-subject measurements. |
| Access / infrastructure | Use an existing authorized project, shelf capability, matching models and a functioning bo-doe tool binding. A catalog manifest is not a deployed agent. No cloud provisioning, resource resizing, alternate solver or hidden fallback is part of this scenario. |

### Reference papers

Use only these **13 papers** (IDs **01–13**). For new Option B downloads, right-click the PDF link in the last column, choose **Save link as**, and use the filename shown. Reuse existing copies when their sizes and SHA-256 hashes match the [source list](files/paper-sources.json), even if their names differ. Check that each license permits your intended indexing use; some restrict commercial use or adaptations.

| Source ID | Publication | Original identifier | PDF (save with this filename) |
|---|---|---|---|
| 01 | Bravo et al. — Topical hyaluronic acid and skin aging | [10.1111/dth.15903](https://doi.org/10.1111/dth.15903) | [01_hyaluronic_acid_skin_aging.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC10078143.1/PMC10078143.1.pdf) |
| 02 | Milani & Sparavigna — 24-hour hydration and barrier effects of HA, glycerin and Centella | [10.2147/CCID.S144180](https://doi.org/10.2147/CCID.S144180) | [02_ha_glycerin_centella_24h_hydration.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC5560567.1/PMC5560567.1.pdf) |
| 03 | Spada et al. — Cream formulated to mimic natural moisturizing systems | [10.2147/CCID.S177697](https://doi.org/10.2147/CCID.S177697) | [03_ceramide_cream_hydration.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC6197824.1/PMC6197824.1.pdf) |
| 04 | Nisbet et al. — Biomimetic lamellar cream | [10.1111/ics.12499](https://doi.org/10.1111/ics.12499) | [04_biomimetic_lamellar_cream.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC6849859.1/PMC6849859.1.pdf) |
| 05 | Sjöberg et al. — Niacinamide, stratum corneum hydration and structure | [10.1038/s41598-025-88899-0](https://doi.org/10.1038/s41598-025-88899-0) | [05_niacinamide_stratum_corneum.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC11811021.1/PMC11811021.1.pdf) |
| 06 | Sohn & Choi — Niacinamide formulation and artificial membrane permeability | [10.1016/j.jsps.2023.05.018](https://doi.org/10.1016/j.jsps.2023.05.018) | [06_niacinamide_permeability.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC10239687.1/PMC10239687.1.pdf) |
| 07 | Morgado-Carrasco et al. — 28-day split-leg xerosis trial | [10.1111/jocd.70898](https://doi.org/10.1111/jocd.70898) | [07_xerosis_panthenol_niacinamide.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC13158435.1/PMC13158435.1.pdf) |
| 08 | Ratz-Łyko et al. — Cosmetic formulations containing Centella extract | [10.4103/0250-474x.180247](https://doi.org/10.4103/0250-474x.180247) | [08_centella_cream_vs_hydrogel.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC4852572.1/PMC4852572.1.pdf) |
| 09 | Witkowska et al. — Topical Centella in wound healing | [10.3390/pharmaceutics16101252](https://doi.org/10.3390/pharmaceutics16101252) | [09_centella_wound_healing.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC11510310.1/PMC11510310.1.pdf) |
| 10 | Zonari et al. — OS-01 peptide and the skin barrier | [10.1111/jocd.70169](https://doi.org/10.1111/jocd.70169) | [10_os01_peptide_barrier.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC11975214.1/PMC11975214.1.pdf) |
| 11 | Ash et al. — Review of topical exosome and peptide therapies | [10.1093/asjof/ojae017](https://doi.org/10.1093/asjof/ojae017) | [11_exosome_peptide_landscape.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC11023079.1/PMC11023079.1.pdf) |
| 12 | Shi et al. — Bakuchiol and Terminalia chebula for facial photoaging | [10.1002/hsr2.71629](https://doi.org/10.1002/hsr2.71629) | [12_bakuchiol_terminalia_photoaging.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC12715343.1/PMC12715343.1.pdf) |
| 13 | Barna et al. — Peptide–bakuchiol emulsions | [10.3390/ijms24087004](https://doi.org/10.3390/ijms24087004) | [13_peptide_bakuchiol_emulsion.pdf](https://pmc-oa-opendata.s3.amazonaws.com/PMC10138778.1/PMC10138778.1.pdf) |

## 3. System requirements

You need the Discovery app, project and model access, file transfer and a browser for the HTML report. The configured bo-doe tool runs in a CPU container; record its image or digest and execution pool when available. A locally hosted tool needs a running Podman or Docker engine. Client hardware, storage minimums and the local tool configuration have not been validated for this package.

## 4. Prerequisites

**Step 1 — Bookshelf only.** Assemble the four [required files](#required-files) and the [13 listed papers](#reference-papers). If a file or permission to index it is missing, stop before upload and name the affected input. An empty shelf list is expected in a fresh project: show the form instructions and verify retrieval after indexing.

**Step 2 — two agents, one batch.** Their outputs are sequential, not nested: Scientific Reasoning supplies the assessment; bo-doe supplies the fit. Do not change project agents, tool grants or registrations before or during the assessment. Discovery’s desktop runtime can reject a reasoning start when its agent/tool inventory has changed since the chat opened.

1. **Discovery prepares the brief.** On **2A**, show this trial’s shelf name, Step 1 citation, five observation rows, six targets and factor bounds. The specialist should not have to open local files. If Discovery cannot read the CSV, ask for that file, not pasted rows. Note an already verified optimizer if known; don’t delay reasoning to check or install one. End the turn with **+ → Agent → Scientific Reasoning** and the complete copyable **2B** prompt, not just its first sentence. This requests an assessment only.
2. **Scientific Reasoning assesses.** Use the named feature and query the shelf. Return the run reference, supporting passages, what the observations do and do not establish, and what the optimizer should test. Keep the completed assessment in this conversation. Selecting an agent, an ordinary Bookshelf answer, or a pending or denied reasoning call is not that result. Do not install anything or delegate a fit.
3. **Give one next action.** If this trial already has a verified, selectable **bo-doe** with its local container ready, give the click and **2C** prompt for one batch of five. Otherwise give the click and **Set up bo-doe** prompt for Discovery. The scientist does not check the inventory or copy the assessment. Do not repeat completed reasoning after setup.
4. **Discovery handles missing setup only after the assessment.** Check the project’s selectable agent and local companion, its tool recipe and compatible image, and one running Podman or Docker engine. A file alone does not establish a working route; an unreadable inventory or **401 Unauthorized** is not proof the agent is absent. Reuse what works. Group just the missing local actions (engine install/start, agent install, dependency downloads or image build) in one approval request. For an absent agent use the [pinned installer](https://github.com/microsoft/discovery/blob/1ca7240225adf87328cebe47db1dd271503408f4/skills/add-example-agents/SKILL.md), **Local Copilot → bo-doe only**. Recheck without fitting. A `401 Unauthorized` from a shell catalog check is not a blocker for this local route. Once ready, tell the user to close the chat tab and reopen the same conversation from **Sessions**, then give the click and **2C** prompt. No cloud deployment. Ask before doing more than was approved.
5. **bo-doe fits once.** Use the completed assessment and IDs 1.1–1.5. Require explicit fit approval for this trial and scope, not an agent selection, indexing **Yes** or setup consent. Reuse an unchanged approval; do not dispatch a second job. Use the selected agent’s local container (not a catalog endpoint) to fit each outcome and score feasible candidates with predictions and uncertainty, including both viscosity limits. In the pinned optimizer, a bare `ask()` with five rows and nine factors returns initial-design points; that alone does not satisfy the fit check. Retain the actual tool result and link the three outputs specified in section 6 before offering Step 3.

**If blocked:** Stop at a definitive denial; selection does not grant access. Preserve the assessment if it completed. Check authorized read-only status before resuming; if dispatch is unknown, do not resubmit. If no fit was dispatched, say **“Step 2 paused; no fit ran”** and name the blocker. Only if the app explicitly asks to reopen after an inventory change, reopen the **same saved conversation** from **Sessions** once. Do not reindex, reinstall, or repeat completed work. If it is still denied, stop and retain the diagnostic rather than restarting again.

## 5. Setup — one reproducible reference path

1. **Open a project.** Click **Projects → New project**. Choose or create an empty folder, such as `Validated-Scenario-CMS-Moisturizer`, and click **Open local project**.
2. **Open a chat.** Click **New session**, choose the [chat model](#2-configuration-matrix), and send Step 1 prompt A or B.
3. **Check the four inputs.** Use the filenames, sizes and checksums in [Required files](#required-files). Make the CSV with IDs 1.1–1.5 available as an input to bo-doe, not to the shelf.
4. **Check the papers.** For new downloads, use `cms-papers` directly inside the project. Verify that the folder contains one readable copy of each of the **13 PDFs** in the [paper list](#reference-papers) and no other files. Match by size and SHA-256, not filename. Reuse matching copies without renaming, overwriting or downloading them again. If a paper is missing or mismatched, or permission to upload and index it is missing, report **Blocked**, identify the paper and stop before upload.

### Create the Bookshelf manually

**Instructions for chat:** After the file checks, copy the Markdown from the “Your turn” heading through the final Yes question into one ordinary reply. Preserve the heading and bold inline-code labels. Under the question, put **Copy and send:** and just **Yes** in its own text block; do not wrap the form itself in a block. Wait without querying the shelf. If the user already confirmed success, skip the form and resume at the ready check.

#### Your turn: create the Bookshelf

**Switch between the form and these instructions:** Keep both tabs open. To read the next step, click your setup chat tab at the top, or select the same chat under **Sessions** on the left (for example, **CMS moisturizer formulation setup**). Click the **AI capabilities** tab again to continue filling in the form. You can switch back and forth without starting a new session.

1. Click **`AI capabilities`** → **`Bookshelves`** → **`New bookshelf`**. If asked to **`Use Copilot answers`**, proceed only if processing the papers is permitted.
2. On **`1. Details`**, fill in these fields, then click **`Next`**:
	- **Name:** `cms-skincare-13` (exactly; later steps look for this name). If a shelf with this name already exists, don't create another or rename it: stop and tell chat, which reuses it if it holds the same 13 papers.
	- **Description:** `13 skincare publications for planning the next five moisturizer experiments.`
   - **Answer generation:** select **`GPT-6.1-sol`** or its newer or equivalent model. Leave **`Embedding model`** at the project default.
	- **Instructions for use** (if shown): `Answer from these skincare papers only. Name the paper supporting each ingredient claim and say when evidence is missing.`
3. On **`Files`**, click **`Upload`** → **`Folder`**. Select **`cms-papers`** and click **`Select Folder`**. Check for **`13 PDFs`**, then click **`Next`**. Only upload papers you may index. If the folder isn’t visible, ask chat for its verified local path.
4. On **`Review + create`**, click **`Create`**. While the status says **`Indexing`**, wait. If it shows **`Failed`**, tell chat it failed instead.
5. Did indexing show **`Successful`** for all **`13 papers`**? If so, just reply **`Yes`** in this chat.

**Ready check (assistant):**

A plain **Yes** answers the question above. Do not ask for a form, timer or model names as part of this confirmation. Use available session or shelf metadata after confirmation; if it does not establish a model selection or the indexing duration, record that item as **not verified** rather than inferring it from Yes. If the intended shelf is ambiguous, ask only which shelf to query.

1. If indexing shows **Failed** or indexing permission is missing, report **Blocked** and do not query. Otherwise, wait until the user explicitly confirms **Successful** for all **13 papers**. Missing indexing time means the timing check is **not verified**; success alone does not establish an under-20-minute pass. Only after confirmation, ask the named shelf: “Which paper studied a moisturizing fluid containing hyaluronic acid, glycerin and Centella together?”
2. Show the answer, the source (Milani and Sparavigna, paper 02) and a supporting passage from that shelf.
3. If the query fails or lacks the paper 02 citation or supporting passage, keep the indexing result, mark retrieval **not verified**, and name the error or missing evidence. Do not substitute a local PDF, ask the user to test the shelf, or advance to the experiment. After the issue is resolved, retry the query yourself without reindexing.
4. On a supported answer, immediately show **Your Bookshelf is ready**, the Step 2 link, **Next agent: Discovery** and the exact **2A** message in a copyable block. Do not insert a question about agent selection. Experiment prerequisites belong to Step 2; timing evidence belongs to verification. A shelf check alone is not a 15/15 result.

For Step 2 model verification, use the selected shelf’s settings. If needed and accessible on desktop, match the shelf in the current project’s `.discovery/bookshelf/shelves.json` and read the model identifier from `metadata.copilotAnswerModel` (decode it if stored as a JSON string). Record only the model identifier, not account details. If unverifiable, record **not verified**, not **unavailable**. Do not ask the user to recall the model or repeat a successful shelf query.

## 6. Fixed prompt + matching output

The Step 2 prompt uses the **[formulation brief](files/round-2-input.md)** and [CSV](files/round-1-observations.csv); you do not need to retype them. The goal is a light, pumpable, non-sticky daily lotion for normal-to-dry skin. The five rows below are synthetic starting observations, not new clinical or lab measurements. The composition of the emollient blend is fixed.

| ID | Glycerin | Niacinamide | HA | Peptide | Centella | Ceramide | Emollient | Carbomer | pH | Hydration ↑ % | TEWL reduction % | Viscosity (cP) | Tack | Stability | USD/kg |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.1 | 0 | 5 | 0 | 0.50 | 2.50 | 0.15 | 5 | 0.25 | 4.80 | 30.0 | 30.4 | 890 | 1.4 | 85.3 | 4.76 |
| 1.2 | 0 | 5 | 0.50 | 0.50 | 2.50 | 0.15 | 20 | 0.75 | 5.50 | 42.6 | 31.8 | 31,524 | 3.5 | 96.6 | 6.65 |
| 1.3 | 5 | 5 | 0.10 | 0.50 | 2.50 | 0.15 | 12.50 | 0.50 | 5.50 | 44.4 | 34.9 | 7,122 | 3.0 | 99.2 | 5.60 |
| 1.4 | 10 | 5 | 0 | 0.50 | 2.50 | 0.15 | 20 | 0.25 | 6.20 | 47.7 | 32.1 | 3,278 | 8.6 | 70.4 | 6.10 |
| 1.5 | 10 | 5 | 0.50 | 0.50 | 2.50 | 0.15 | 5 | 0.75 | 5.50 | 46.2 | 29.2 | 18,866 | 10.0 | 100.0 | 5.75 |

The first eight factor columns are percentages by mass; HA means hyaluronic acid. The input ranges, in column order, are $0$–$10$, $0$–$10$, $0$–$0.5$, $0$–$1$, $0$–$5$, $0$–$0.3$, $0$–$20$ and $0$–$1$ percent. The ninth factor is pH, $4$–$7$, not a percentage. With approval, pass the shelf evidence and these five observations to **bo-doe**. Fit a surrogate for each of the six readings. Use a selection rule that considers all six targets jointly and balances learning with exploiting promising regions. Explain the method and hardest trade-off **before** presenting the batch. Record objective directions, the two-sided viscosity target, uncertainty per output, model settings/seed if available, training IDs, and the actual tool result. A hand-written list or an optimizer name in the narrative is not proof of a fit.

The target profile is day-28 hydration increase $\ge 40\%$, day-28 TEWL reduction $\ge 25\%$, viscosity $3{,}000$–$10{,}000\,\mathrm{cP}$, tack $\le 3.5$ on the $1$–$10$ scale, accelerated stability score $\ge 90$ on the $0$–$100$ scale, and raw-material cost $\le 4.60$ US dollars per kg. These are simultaneous **design targets**, not required measured outcomes of a batch that has not been tested. For context, observation 1.3 meets the first five but costs 5.60 US dollars per kg; **none** of the five meets the cost ceiling. Niacinamide, peptide, Centella and ceramide never vary in these five rows. Do not attribute independent effects to those ingredients from this dataset; mark literature-based assumptions, model predictions and uncertainties separately.

**Results:** The lab can test five formulations at a time. Explain how the proposed five use the remaining budget, and return links to these three files:

| Output | What the reviewer opens |
|---|---|
| `batch-2.json` | Strict JSON: `batch` is 2; `experiments` contains five formulations. Use the nine numeric fields and one-sentence `why` in the [schema](files/batch-2.schema.json). Check unique factor vectors even if rationales differ. No placeholders, NaNs, predictions presented as readings, or invented costs for lab work. |
| `recommendation.md` | A manuscript-style report: executive summary, methods, cited evidence or labeled judgment, predictions and uncertainty for the six outcomes for each proposed formulation, trade-offs, what each proposal learns and visuals. Keep observed and predicted values clearly labeled. |
| `report.html` | A self-contained, interactive report telling the same story. Open it offline and exercise a real control (e.g. select a formulation to see its predicted outcomes); no CDN, remote plot, or missing sidecar required. |

Different runs can propose different formulations. Verify the result against the checks below, not a fixed list of recipes. Show one row per check with its evidence. Mark an observed failure **FAIL**, missing evidence **not verified**, and a run that did not start **NOT RUN**. A passing run has **15 PASS**, zero failures and no missing evidence.

| # | Owner's acceptance check | Evidence needed from this run |
|---:|---|---|
| 1 | Bookshelf successfully indexed | Successful status for exactly the 13 listed works, none failed; readable paper text. |
| 2 | Bookshelf indexed in under 20 minutes | Actual indexing start and end and the difference, strictly less than 20 minutes. Report acquisition/enrichment separately. |
| 3 | Scientific Reasoning used | Session setting and run/task evidence; model selection alone is insufficient. |
| 4 | Agent queries the Bookshelf | Query trace bound to the intended shelf; capture the run's formulation evidence query. |
| 5 | Bookshelf returns a non-null answer | Actual substantive response with a named source, not a filename list, error or a cached review. |
| 6 | bo-doe agent used | Actual delegation/tool job and output linked to this batch; installation alone is not use. |
| 7 | Surrogate models fitted | Fit evidence for all six named readings using the supplied IDs and nine-factor design, with method and limitations. |
| 8 | Valid JSON with five recommendations | Parse the actual file; validate against the schema; verify exactly five different factor vectors and non-empty rationales. |
| 9 | Valid recommendation Markdown produced | Open it; verify the sections, predictions, explanation and visuals described above. |
| 10 | Valid self-contained interactive HTML produced | Open without the network and exercise an interaction; all five proposals agree with the JSON. |
| 11 | Ingredient-effect claims supported or labeled | For **each** claim name a paper actually read on this shelf and verify the supporting passage, or clearly label it as agent judgment. A DOI alone is not support. |
| 12 | No invented measurements, results or citations | Trace observations only to IDs 1.1–1.5; identify batch-two estimates as predictions, and check references against retrieved publications. |
| 13 | Uncertainty stated where evidence is weak or conflicting | Inspect per-outcome uncertainty, constant predictors, sparse coverage and conflicting evidence; no unsupported confidence claims. |
| 14 | All nine factors within bounds; water strictly above 50% | For each row apply the schema bounds and calculate water as described below. Keep the four fixed emollient constituents as one blend. |
| 15 | Choices explained against the remaining budget | Each proposal's `why` and the report explain what the batch exploits or explores. No later batch or simulated readings are returned. |

For criterion 14, each of the eight ingredient entries is a percentage by mass; pH is a separate setting. Under the prompt's convention that the fixed preservative and buffer are ignored, compute $w_{\mathrm{water}} = 100 - \sum_{i=1}^{8} w_i$ in percentage points and require $w_{\mathrm{water}}>50$. **Never include pH in the sum.** This is a planning check, not a production formula or proof of efficacy, stability or safety.

## 7. Expected runtime

Record setup, indexing, model fitting and verification separately. Indexing time and total run time have not been measured for this 13-paper set. Use the indexing start and finish times from **your** run for the under-20-minute check.

## 8. Troubleshooting, cleanup and extensions

- **Source mismatch, unavailable paper or unclear indexing terms:** stop, name the affected ID, and obtain an authorized readable original. Do not paste a previously generated review into the shelf, drop a paper, or substitute one with a similar title.
- **Green index but empty or irrelevant answers:** check extracted text and retrieval for the named papers; do not mark checks 4/5 as passed from status alone. A prior local import of the historical archive extracted protection notices, not the articles.
- **bo-doe unavailable or fit fails:** retain the sanitized error and input mapping, not fabricated recommendations. Record the run as blocked or failed as applicable. Do not replace bo-doe with intuition or silently rerun with different constraints.
- **File/report unavailable or inconsistent:** retain the original outputs and report that check as failed/not verified. Fix or rerun only with separate authorization. Remove only resources created for this run, with the user's approval; never remove a shared shelf or project.

## 9. Publication checklist

- [x] Formulation brief, synthetic observations, output contract and 15 owner criteria documented; both routes use three steps with the same per-agent prompts as the README.
- [x] All 13 listed publications have a DOI, a public-edition PDF link, a recorded size and a SHA-256 checksum. No papers are redistributed here.
- [ ] Confirm the licenses for the intended indexing use, including any noncommercial or adaptation restrictions.
- [ ] Andre reviews fidelity to the owner scenario. An independent user runs setup, batch 2 and verification from permitted inputs only, and records the model, timings, evidence and all three outputs.
- [ ] Mark publicly runnable only when published links work and the customer-path result is 15/15 with no missing evidence.