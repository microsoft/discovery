# Supported physics

This document defines the **0.1.0 scope**, not a validation receipt. The installed
CLI's `capabilities` and `schema bundle` must agree with the reviewed source.
Disagreement is an integration blocker, not permission to guess a schema or
silently select a different solver. See [validation](validation.md).

## Governing model and units

The model is solid heat conduction:

$$
\rho c_p\frac{\partial T}{\partial t}
-\nabla\cdot\left(\mathbf{K}(T)\nabla T\right)=q_v.
$$

The steady model omits storage. Temperatures are absolute in $\mathrm{K}$,
coordinates in $\mathrm{m}$, conductivity in $\mathrm{W/(m\,K)}$, density in
$\mathrm{kg/m^3}$, heat capacity in $\mathrm{J/(kg\,K)}$, and volumetric source
in $\mathrm{W/m^3}$. There is no implicit Celsius conversion, advective transport,
fluid pressure/velocity field, latent heat, or structural coupling.

The exact identities are `adapter: scikit-fem12` and `solver: heat`. No aliases,
fallback backend, analytic replacement for a numerical solve, arbitrary
expressions, uploaded Python, or coded boundary functions are accepted.

## Space, geometry, and interfaces

| Input | Supported meaning | Boundary |
|---|---|---|
| `mesh.kind: tensor` | One to three strictly increasing coordinate axes | P1 line, triangle, or tetrahedron mesh; not high-order tensor-product elements |
| `mesh.kind: simplex` | Explicit node-major points, zero-based simplex cells, and exterior facet tags | Conforming, fitted, nondegenerate topology must be validated; no arbitrary CAD meshing |
| One-dimensional model | Explicit `cross_section_m2` | Total heat rates include this area |
| Two-dimensional model | Explicit `thickness_m` | Extruded bookkeeping thickness, not axisymmetry |
| Three-dimensional model | Explicit spatial volume | No additional area/thickness multiplier |
| Material assignment | Default material plus fitted regions, or a complete `cell_materials` map | No simultaneous region/map specification; interfaces must follow element faces |

Tensor boundary names are `xmin`/`xmax`, adding `ymin`/`ymax` and `zmin`/`zmax`
as dimensions increase. Explicit simplex meshes supply exterior facets. Every
exterior boundary needs exactly one explicit thermal condition; missing,
overlapping, internal, or inconsistent tags must not silently become insulation.
Tensor material-region bounds must align with axis coordinates. Geometrical
fitting is not established by assigning a material to an intersected centroid.

Fitted multimaterial interfaces use a shared continuous P1 temperature field,
with conductivity jumps handled by the material assembly. This is **perfect
thermal contact**. Do not represent a finite contact resistance, temperature
jump, unfitted interface, or thin unresolved layer as if it were supported.

## Material behavior

Each material supplies positive `conductivity_W_mK`, `density_kg_m3`, and
`heat_capacity_J_kgK`. Conductivity is isotropic when scalar, or diagonal in the
global mesh coordinates with one component per spatial dimension. Full rotated
or off-diagonal anisotropy is unsupported. Density and heat capacity are
constant. `heat_source_W_m3` is uniform within each material, not a user-defined
function of position, time, or temperature.

Optional linear temperature dependence is

$$
k_i(T)=k_{i,0}\left[1+\alpha\left(T-T_{\mathrm{ref}}\right)\right].
$$

`coefficient_per_K`, `reference_K`, and `valid_temperature_K` declare that law.
A nonzero coefficient requires two increasing positive validity bounds and
strictly positive conductivity throughout the interval. Actual temperatures,
nonlinear iterates, coefficients and transient initial data are not clipped;
do not extrapolate or silently switch to a constant law. Only the steady
free-node **initial guess** is clipped to the intersection of validity intervals
of materials adjacent to that node, not a global range; an empty intersection
is rejected. Validity endpoint comparisons allow only numerical roundoff of
$64\,\epsilon_{\mathrm{mach}}$, scaled separately at each endpoint, not a physical
validity margin. Sources and material-property assumptions require independent
physical justification; a schema-valid number is not a material database.

## Exterior boundary conditions

Use the outward unit normal $\mathbf{n}$ and define outward cooling flux as

$$
q_n=-\mathbf{n}\cdot\mathbf{K}\nabla T.
$$

| `kind` | Required parameters | Interpretation |
|---|---|---|
| `temperature` | `temperature_K` | Prescribed absolute temperature |
| `heat_flux` | `outward_flux_W_m2` | Positive removes heat; negative adds heat |
| `insulated` | None | Zero outward heat flux |
| `convection` | `h_W_m2K`, `ambient_K` | Robin convection to a prescribed reservoir |
| `radiation` | `emissivity`, `radiation_temperature_K` | Nonlinear diffuse-gray exchange with a prescribed reservoir |
| `convection_radiation` | Both convection and radiation parameter sets | Sum of the two reservoir fluxes |

Only the parameters belonging to the selected kind may be supplied. The
reservoir model is

$$
q_n=h\left(T-T_\infty\right)
+\varepsilon\sigma\left(T^4-T_{\mathrm{rad}}^4\right),
$$

with the unused term omitted and $0<\varepsilon\leq1$. This model prescribes
the reservoirs and a convection coefficient. It does **not** solve fluid flow,
derive a heat-transfer coefficient, calculate view factors, account for mutual
surface occlusion, or conserve energy in a resolved enclosure. Nonlinear gray
reservoir radiation is not enclosure radiation under another name.

A steady problem requires a temperature anchor through a prescribed temperature
or a supported reservoir boundary. Steady pure-Neumann problems have an
undetermined absolute temperature and are rejected rather than pinned silently.

## Time and nonlinear solution

Absence of `problem.time` means steady conduction; its presence means
backward-Euler transient conduction, with `contract.regime` matching the actual
problem. The discrete storage equation is

$$
\mathbf{M}\frac{\mathbf{T}^{n}-\mathbf{T}^{n-1}}{\Delta t_n}
+\mathbf{K}\!\left(\mathbf{T}^{n}\right)\mathbf{T}^{n}
=\mathbf{f}\!\left(\mathbf{T}^{n}\right).
$$

Supply `end_time_s`, `step_s`, `initial_temperature_K` and an adequate
`max_steps`. Initial temperature is uniform or a complete nodal vector. A
requested horizon exceeding the step budget is invalid; increasing wall time
does not increase that horizon. No continuation/restart command is promised.

`problem.solver` bounds nonlinear iterations, relative and absolute residual
tolerances, and relaxation. Iteration convergence does not bound spatial or
temporal discretization error. Refinement/time-step studies must be frozen
before runs; distinguish space and time effects rather than silently changing
both in an alleged one-factor convergence study.

`REBUILD_CASE` may change numerical solver settings only; it cannot increase
`relative_tolerance` or `absolute_tolerance_W`. Corrections preserve the frozen
contract, diagnostics and complete budget. Changed physics, contract, diagnostics
or allocation requires a disclosed, newly approved lineage.

Spatial refinement supports tensor grids with fitted material regions and the
identical old P1 nodal initial field reprojected onto each refined mesh. Spatial
`h` is the actual maximum simplex edge length in $\mathrm{m}$, not an axis
interval or a cell-count proxy. Temporal `h` equals `time.step_s` in $\mathrm{s}$,
with the same mesh, physics, initial data and horizon. Temperature GCI requires
a derived **offset-cancelling temperature difference**, not absolute temperature
or a scaled alias. Three-grid GCI uses the general unequal-refinement-ratio
formulation. Identical responses do not identify an order or prove zero error;
unavailable order/GCI is `UNKNOWN`, not zero uncertainty. Each design needs its
own dedicated uncertainty study; a fine-grid percentage is not inherited as
global design uncertainty, and separate studies are not automatically composed.

## Quantities and energy diagnostics

Declared quantities are `temperature_mean`, `temperature_min`,
`temperature_max`, `boundary_temperature`, `heat_rate_out`, `probe`, and
`thermal_energy`. Boundary quantities require a valid boundary; a probe requires
a correctly dimensioned point. Temperature quantities use $\mathrm{K}$, heat
rates $\mathrm{W}$, and energy $\mathrm{J}$. Derived quantities use bounded,
unit-checked operations (`difference`, `ratio`, `scale`, `abs_rel_error_pct`),
not an expression interpreter. A signed convention must accompany heat rates.

Two energy diagnostics must remain separately labeled:

1. **Assembled reaction/storage closure**, using the finite-element algebra and
   reactions. It diagnoses algebraic consistency, not independent flux accuracy.
   Mandatory `energy.algebraic_balance_ok` compares
   `energy.max_algebraic_imbalance_relative` with frozen
   `Diagnostics.algebraic_energy_tolerance` (default $10^{-8}$, maximum $10^{-3}$).
2. **Independent constitutive-gradient boundary-flux closure**, integrating
   $-\mathbf{K}\nabla T$ on the exterior and combining it with source/storage.
   P1 gradients and discontinuous material coefficients can make this closure
   mesh-sensitive even when assembled reactions close tightly.
   Mandatory `energy.balance_ok` compares `energy.max_imbalance_relative` with
   frozen `Diagnostics.energy_tolerance`.

Both gates use their separate **maximum across all attempted steps**, independent
of `save_history_every`; final-only values or decimated history cannot replace
those maxima. Neither mandatory gate substitutes for the other.

For outward heat rates, the physical balance is

$$
\frac{d}{dt}\int_\Omega\rho c_pT\,dV
+\int_{\partial\Omega}q_n\,dA-\int_\Omega q_v\,dV=0.
$$

Use an explicit nonzero normalization scale and justified frozen tolerances;
`energy_scale_W`, `energy_tolerance` and `algebraic_energy_tolerance` do not
authorize tuning after results.
Cite exact metric keys returned by the installed version, not names guessed
from this prose. Neither closure proves physical validation or mesh/time
independence. A single-grid analytic comparison is a reference test, not a
general solver qualification.

## Explicitly unsupported

- Resolved fluid dynamics, fluid advection, buoyancy, and conjugate fluid-solid CFD.
- Phase change, latent heat, moving interfaces/meshes, and deformation coupling.
- Finite thermal-contact temperature jumps or contact-resistance interface laws.
- Enclosure/view-factor radiation or participating-media radiation.
- Arbitrary model code, expressions, executable case payloads, and coded BCs.
- Solver aliases, silent backend changes, high-order elements, full tensor
  anisotropy, arbitrary CAD conversion, and undocumented continuation controls.

Respond with `REJECT_UNSUPPORTED`, or ask for approval of a clearly disclosed
supported alternative through `REQUEST_CLARIFICATION`. Never silently answer a
different problem or label an unexecuted alternative accepted.