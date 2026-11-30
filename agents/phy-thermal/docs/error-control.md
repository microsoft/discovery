# Generic residual diagnostics and refinement advice

This is an equation/discretization-level capability, **not a family router**.
Case names, geometry labels and analytical references select no special fixes.
The P1 equations, physics, raw Fourier flux and both mandatory energy gates are
unchanged. No recovered flux, mixed element or automatic adaptation is added.

## Native measurements

Every attempted step measures cell, internal-facet and natural-boundary residuals:

$$
R_K=q_v-\rho c_p\frac{T_h-T_{\mathrm{old}}}{\Delta t}
       +\nabla\cdot(\mathbf K(T_h)\nabla T_h),\qquad
J_F=(\mathbf q_h^- -\mathbf q_h^+)\cdot\mathbf n_F,\qquad
B_F=\mathbf q_h\cdot\mathbf n_F-g(T_h).
$$

Here $\mathbf q_h=-\mathbf K(T_h)\nabla T_h$; storage is absent in steady
conduction. $g$ is the exact supplied natural law: insulation, prescribed flux,
convection, reservoir radiation or their supported combination. Temperature
faces have **no independently supplied flux law**; absence is not a fabricated zero.

P1 has zero cell-interior Hessian, but for the supported diagonal law
$K_i(T)=k_{i,0}[1+\alpha(T-T_{\mathrm{ref}})]$ the conductivity divergence is
$\alpha\sum_i k_{i,0}(\partial_iT_h)^2$, not zero for $\alpha\ne0$.
Material interfaces compare heat flux, not gradients: a correct gradient jump
across a conductivity contrast need not be an error.

Cell terms use squared diameter over minimum conductivity. Internal terms use
average simplex normal height over harmonic normal conductivity. Boundary terms
use normal height divided by conductivity plus height times the natural-law
derivative. Cross-section/thickness scaling is retained. Squared indicators have
units $\mathrm{W\,K}$; RMS-power sums have units $\mathrm{W}$ and avoid cancellation.

**These weighted residual indicators are not certified continuum, energy-norm or
quantity-of-interest error bounds.** Nonlinear weighted facet terms use numerical
quadrature; no universal reliability constant is asserted for anisotropy,
material contrasts or nonlinear laws. Indicators localize review, not a new
acceptance tolerance, physical validation or GCI.

## Evidence and history

The worker writes an auxiliary native error-indicator artifact alongside its
fields/history; the host pins the complete output tree in the existing journal.
Typed `error.*` metrics expose cell, interior and boundary squared components,
their total, RMS-power sums, corresponding all-attempt `error.max_*` values, and
`error.indicators_complete`, `error.attempted_steps`, `error.recorded_steps`.

Missing attempted steps cannot produce a valid zero/partial maximum. History
decimation does not discard maxima. Localization retains at most $64$ cells
and $32$ facets from the largest-total-indicator step, per-axis interval scores,
and boundary totals. It is not the union of every component maximum and estimates
no temporal error. Frozen input schema/serialization are unchanged. Historical
packets without these measurements are not backfilled or treated as zero.

## Read-only command

The local CLI provides `recommend-refinement <run_id>`. It verifies the original
journal/input/output pins, reads new pinned diagnostics, validates case identity,
units, completeness and native metric agreement, and checks that the journal did
not advance. It creates **no** file, journal event, action ruling, case, mesh or
solve. Catalog/cloud actions are unchanged, not aliases for this local command.

Advice distinguishes unexecuted/legacy evidence, unconfirmed execution,
provenance/limit failures, algebraic nonconvergence, invalid physics, incomplete
horizon/measurements, and failed spatial/gradient criteria with a converged state.
Positive indicators do not automatically fail a contract; zero indicators do
not prove zero discretization error. Neither invents a tolerance.

## Bounded tensor planner

The planner supports nested tensor axes without an explicit per-cell material
map. It ranks interval scores by measured benefit per added simplex cell, trying
to cover $50$ percent of directional score. That percentage is an algorithm
parameter, **not an accuracy or acceptance limit**. At most one representable
midpoint is proposed per original interval. Old coordinates, bounds and fitted
region interfaces are preserved; no actual mesh is generated.

Necessary bounds include frozen cell/post-run output caps, the adapter node
limit and axis-coordinate limits. The output test is a syntax lower bound, not
a full storage forecast. Memory, whole-worker runtime and complete-output
feasibility remain **UNKNOWN**, not inferred from cell counts. Partial marking
or blocked plans are explicit; no cap is increased to make a plan fit.

Incompatible frozen mesh-count checks, hard/finalized results, used children and
exhausted attempts remain binding. A plan can require a disclosed new lineage
and fresh approval; even a covering refinement ruling still needs native child
preflight. No advice authorizes execution, changes criteria, or adds an unlisted
campaign grid. Local adaptive simplex refinement is not yet implemented.

## Development order and remaining qualification

1. Generic residual/jump diagnostics and bounded localization.
2. Verified read-only, budget-aware tensor recommendations.
3. Manufactured-field/development-FEM and immutable-lifecycle validation.

A flux recovery or $H(\mathrm{div})$-conforming/mixed formulation is separate future
work. Conservation imposed by construction is not independent constitutive
accuracy. Source changes do not update a non-editable installation/image, qualify
a new solving-child route, release held engineering work or establish a winner.

See [architecture](architecture.md), [validation](validation.md) and the
[local workflow](../skills/phy-thermal/SKILL.md).