# Scientific and software sources

These public references explain the numerical building blocks and model laws.
They are **not executed validation receipts** for phy-thermal, an endorsement by
their authors, or evidence that a container, Discovery route, or engineering
prediction passed. Qualification is tracked separately in the
[validation register](validation.md). Only evidence for this implementation
can qualify the adapter.

## Numerical backend

- [scikit-fem 12.0.2 on PyPI](https://pypi.org/project/scikit-fem/12.0.2/)
  identifies the exact declared backend release. The import namespace is
  `skfem`; the package dependency is `scikit-fem==12.0.2`.
- [scikit-fem documentation](https://scikit-fem.readthedocs.io/en/latest/) and
  its [API reference](https://scikit-fem.readthedocs.io/en/latest/api.html)
  describe meshes, P1 bases, facet bases, variational forms, assembly, and
  numerical solution. The `latest` documentation is mutable; the installed
  release and retained dependency identities, not that URL, determine a run.
- [*scikit-fem: A Python package for finite element assembly*, JOSS,
  DOI 10.21105/joss.02369](https://doi.org/10.21105/joss.02369)
  describes the assembly library. It does not validate this adapter's material,
  boundary, diagnostic, integrity, or execution-policy implementation.
- [NumPy documentation](https://numpy.org/doc/stable/),
  [SciPy sparse linear algebra](https://docs.scipy.org/doc/scipy/reference/sparse.linalg.html),
  and [pydantic documentation](https://docs.pydantic.dev/latest/) describe the
  declared array, sparse-numerical, and typed-input dependencies. Optional
  plotting is not a required solver dependency.

The actual implementation is the [thermal solver](../tools/thermal/src/discovery_thermal/thermal/solver.py),
[mesh adapter](../tools/thermal/src/discovery_thermal/thermal/mesh.py), and
[input model](../tools/thermal/src/discovery_thermal/thermal/models.py).
The [supported-physics guide](supported-physics.md) states the narrower adapter
contract; upstream library capabilities do not expand it automatically.

## Fourier conduction and boundary laws

[Lienhard and Lienhard, *A Heat Transfer Textbook*](https://ahtt.mit.edu/)
is a public author-maintained reference for conduction, convection boundary
models, and thermal radiation. The adapter's solid energy equation is

$$
\rho c_p\frac{\partial T}{\partial t}
-\nabla\cdot(\mathbf{K}(T)\nabla T)=q_v,
\qquad
q_n=-\mathbf{n}\cdot\mathbf{K}(T)\nabla T.
$$

Here $q_n>0$ removes heat from the solid. Prescribed convection and gray
radiation to a fixed reservoir use

$$
q_n=h(T-T_\infty)
\quad\text{and}\quad
q_n=\varepsilon\sigma(T^4-T_r^4),
$$

respectively, or their sum when explicitly selected. Temperatures in radiation
are absolute. A prescribed $h$ is not a computed flow field; a prescribed
$T_r$ is not an enclosure/view-factor calculation. This source supplies model
context, not measured agreement with an experiment or a universal tolerance.

## Backward Euler and finite-element time integration

[Hairer and Wanner, *Solving Ordinary Differential Equations II*,
DOI 10.1007/978-3-642-05221-7](https://doi.org/10.1007/978-3-642-05221-7)
provides a reference for implicit integration of stiff systems. The public
[DOLFINx heat-equation tutorial](https://jsdokken.com/dolfinx-tutorial/chapter2/heat_code.html)
also derives a backward-Euler weak heat equation. DOLFINx is a method reference,
**not** a dependency or a claim that its examples were run here.

For the adapter's semidiscrete thermal system, backward Euler evaluates the
new-time residual using the consistent capacity matrix $\mathbf{M}$:

$$
\mathbf{M}\frac{\mathbf{T}^{n+1}-\mathbf{T}^{n}}{\Delta t}
+\mathbf{K}(\mathbf{T}^{n+1})\mathbf{T}^{n+1}
+\mathbf{f}_{\Gamma}(\mathbf{T}^{n+1})-\mathbf{f}_v=\mathbf{0},
$$

on unconstrained degrees of freedom, with prescribed temperatures applied
separately. Implicit integration and nonlinear residual convergence do not
establish time-step accuracy. Spatial refinement, time refinement, assembled
reaction/storage closure, and independent constitutive-gradient flux closure
remain distinct checks; none alone establishes physical validation.

## Architecture, schemas, and attribution

The [component inventory](provenance.json) describes the runtime, adapter,
workflow and packaging boundaries. Retain exact source hashes in development
receipts; component identity is not evidence that scientific checks passed.

The registration validator uses supplied local copies of the
[public Discovery schemas at commit 298615100204c0dfe81a11598346ab8977ee2da6](https://github.com/microsoft/discovery/tree/298615100204c0dfe81a11598346ab8977ee2da6/docs/schemas).
Its receipt records the caller's revision attribution and actual schema byte
hashes. Parsing, public-schema acceptance, application visibility, deployment,
and native execution are different gates.

See the [MIT source license](../LICENSE) and
[third-party notices](../THIRD_PARTY_NOTICES.md) for attribution and distribution
scope. Public citations are not permission to relicense dependency binaries or
an exhaustive image-license review.