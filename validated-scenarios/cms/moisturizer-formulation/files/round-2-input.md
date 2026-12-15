# Moisturizer formulation — fixed input prompt

Step 2 uses this brief and the [five sample observations](round-1-observations.csv) to plan **batch 2**. The starting data are synthetic; the TEWL column is a positive percent reduction in water loss. Use the [JSON schema](batch-2.schema.json) for the lab handoff.

```text
We’re starting a new moisturizer project and I’d like your help planning the lab work.

It’s a lightweight daily face lotion for normal-to-dry skin. It needs to feel light and non-sticky, pump easily, and still deliver real hydration and barrier benefit. It’s a mass-market product, so cost matters.

Here’s what it has to hit, all in the same formulation:

Skin hydration (corneometer), day 28 at least 40 % increase
TEWL, day 28 at least 25 % reduction
Viscosity 3,000 - 10,000 cP
Tack (trained panel, 1-10, lower is better) at most 3.5
Accelerated stability score (0-100) at least 90
Raw-material cost at most 4.6 $/kg of finished product

Hydration and TEWL are measured on a small panel after 28 days of twice-daily use.

We’ll build it on a standard O/W chassis. You can set these nine things, within these limits (water makes up the balance; preservative and buffer are fixed and you can ignore them):

Glycerin 0 - 10 % w/w
Niacinamide 0 - 10 % w/w
Hyaluronic acid 0 - 0.5 % w/w
Peptide complex 0 - 1 % w/w
Centella asiatica extract 0 - 5 % w/w
Ceramide NP 0 - 0.3 % w/w
Emollient blend 0 - 20 % w/w
Carbomer (“thickener”) 0 - 1 % w/w
pH 4 - 7

The emollient blend is a fixed mix of squalane, dimethicone, caprylic/capric triglyceride and shea. Keep total additions low enough that water stays above 50 %.

The papers on the skincare shelf are what we have on these ingredients. We have already performed 5 experiments. These are the results so far:

| exp | Gly | Nia | HA | Pep | Cen | Cer | Emol | Carb | pH | Hydr% | TEWL% | Visc cP | Tack | Stab | $/kg |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1.1 | 0.00 | 5.00 | 0.00 | 0.50 | 2.50 | 0.15 | 5.00 | 0.25 | 4.80 | 30.0 | 30.4 | 890 | 1.4 | 85.3 | 4.76 |
| 1.2 | 0.00 | 5.00 | 0.50 | 0.50 | 2.50 | 0.15 | 20.00 | 0.75 | 5.50 | 42.6 | 31.8 | 31,524 | 3.5 | 96.6 | 6.65 |
| 1.3 | 5.00 | 5.00 | 0.10 | 0.50 | 2.50 | 0.15 | 12.50 | 0.50 | 5.50 | 44.4 | 34.9 | 7,122 | 3.0 | 99.2 | 5.60 |
| 1.4 | 10.00 | 5.00 | 0.00 | 0.50 | 2.50 | 0.15 | 20.00 | 0.25 | 6.20 | 47.7 | 32.1 | 3,278 | 8.6 | 70.4 | 6.10 |
| 1.5 | 10.00 | 5.00 | 0.50 | 0.50 | 2.50 | 0.15 | 5.00 | 0.75 | 5.50 | 46.2 | 29.2 | 18,866 | 10.0 | 100.0 | 5.75 |

The lab can make and test 5 formulations per round, and we have budget for another 4 rounds - 20 new experiments (25 in total accounting for the initial 5 we've done). For now, plan only the next round: batch 2, five formulations. Don't plan, run or simulate any later rounds.

Use Bayesian optimization, not intuition alone. Fit a surrogate model (e.g. a Gaussian process) for each reading against the nine variables, using the five observations so far. Choose the batch of 5 with an acquisition strategy that handles all six targets at once (for example, probability of meeting every target, or constrained expected improvement), balancing exploitation near the best candidates with exploration where the models are uncertain. If a Bayesian optimization / design-of-experiments agent is available, use it. Use the literature as a prior and for sanity checks, but let the measured data win when they disagree. Keep in mind that 5 points is very few for nine variables: say how much you trust each model and don't over-read it. Before the formulations, tell me briefly how you’re approaching the problem and what you expect the hardest trade-off to be.

Do not invent data or cite anything you haven’t actually read. If you’re unsure, say so.

For you deliverables please provide:

1. A JSON using the schema below, so the lab can batch it:

{
“batch”: <n>,
“experiments”: [
{“glycerin”: …, “niacinamide”: …, “hyaluronic_acid”: …, “peptide”: …,
“centella”: …, “ceramide”: …, “emollient”: …, “thickener”: …, “pH”: …,
“why”: “<one sentence>”}
]
}

2. A recommendation.md containing an executive summary, methodology for recommending the next 5 experiments, predictions of the model for the recommendation, areas in the ingredient space that could be explored or exploited, visuals to drive the narrative home. Write it in the style of a scientific manuscript.

3. A self-contained, interactive HTML report.
```