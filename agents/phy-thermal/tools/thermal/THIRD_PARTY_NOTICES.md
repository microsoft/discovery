# Third-party notices and licensing scope

## Original and adapted source

The original phy-thermal code, documentation, scripts, agent, and skill are
licensed under the [MIT License](LICENSE), copyright (c) Microsoft Corporation.
Original and adapted MIT-licensed components retain that copyright, permission
and warranty notice. The component inventory (`docs/provenance.json` in the source entry) identifies
the package boundaries; development receipts retain source hashes and change
history. Reuse does not transfer scientific qualification.

The standalone Python package embeds the full MIT permission and warranty
notice in its distribution metadata so its build does not depend on files
outside its own project directory. The complete entry includes the separate
license and this notice; the worker recipe retains both in the image.

## Direct numerical dependencies

| Component | Declared version | Upstream license and source |
|---|---|---|
| scikit-fem | `12.0.2` | BSD-3-Clause; [project and license](https://github.com/kinnala/scikit-fem) |
| NumPy | `>=2.0,<3` | BSD-3-Clause; [licensing](https://numpy.org/doc/stable/license.html) |
| SciPy | `>=1.14,<2` | BSD-3-Clause; [license and bundled notices](https://github.com/scipy/scipy/blob/main/LICENSE.txt) |
| pydantic | `>=2.9,<3` | MIT; [project and license](https://github.com/pydantic/pydantic) |

The catalog and image label **MIT AND BSD-3-Clause** summarize the principal
application components. This is **not** a choice of two licenses, a relicensing
of dependencies, or an exhaustive expression for every binary in the image.
Dependency packages and wheels retain their own copyrights and license files.
In particular, NumPy/SciPy wheels may bundle numerical libraries with additional
notices; inspect the actual artifacts rather than infer their contents from a
top-level project license.

Optional Matplotlib plotting is declared as the `plot` extra, not a required
backend dependency. Its [license and bundled notices](https://matplotlib.org/stable/project/license.html)
apply if installed. A report using safely generated inline SVG does not require
that extra. Development dependencies also retain their individual terms.

## Python and the Linux base

The worker starts from the official [Python container](https://hub.docker.com/_/python)
using the Python 3.12 slim tag. Python's
[PSF license and notices](https://docs.python.org/3.12/license.html), Debian system
packages, build tooling, and all transitive components retain their applicable
licenses. The recipe records Python-package and Debian-package inventories;
those inventories are not themselves a complete SBOM or license clearance.
The base tag and version ranges are mutable. Record the resolved base digest,
image identity, dependency versions, wheel hashes, and notices for each build.

No external solver or application binaries are included in this source-only
entry. Discovery/Scientific Researcher and the container engine are external,
separately licensed products; this entry does not grant redistribution rights
to them. Only evidence produced for the actual thermal implementation can
qualify its scientific behavior.

## Redistribution gate

Before publishing an image or standalone distribution, inventory its exact
contents, retain all applicable license texts and attribution, review bundled
binary dependencies and their source/redistribution obligations, and perform
security review. Do not copy private runtime configuration, keys, sessions,
operator paths, or scientific outputs into the release. Source packaging and
image publication are separate reviews. These notices are a starting inventory,
not legal advice, an exhaustive compliance certificate, or release approval.