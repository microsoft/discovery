"""Conforming simplex meshes for the independently authored thermal adapter.

Coordinates are metres.  Material labels follow *elements*, not nodes; no
centroid-only assignment is allowed to hide an unfitted material interface.
Invalid geometry raises ``ValueError`` before a stiffness matrix is assembled.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product
from math import factorial

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from skfem import Basis, ElementLineP1, ElementTetP1, ElementTriP1, MeshLine, MeshTet, MeshTri

from .models import Problem


@dataclass
class MeshData:
    """Accessible native mesh/basis, element materials, tags, and diagnostics."""

    mesh: object
    basis: Basis
    material_per_element: np.ndarray
    material_indices: np.ndarray
    material_names: tuple[str, ...]
    boundary_facets: dict[str, np.ndarray]
    dirichlet_values: dict[int, float]
    element_measures: np.ndarray
    inverse_jacobians: np.ndarray
    diagnostics: dict

    @property
    def cell_materials(self) -> np.ndarray:
        return self.material_per_element

    @property
    def boundaries(self) -> dict[str, np.ndarray]:
        return self.boundary_facets


def _face_normals(vertices: np.ndarray) -> np.ndarray:
    """Barycentric gradients are normals to all faces of a simplex."""
    gradients = np.linalg.inv((vertices[1:] - vertices[0]).T)
    return np.vstack((-gradients.sum(axis=0), gradients))


def _intersection(a: np.ndarray, b: np.ndarray, *, box: bool = False) -> tuple[bool, bool]:
    """Separating-axis test: closed intersection and positive-volume overlap.

    The face normals and, in 3D, cross-products of edge directions form a
    complete separating-axis set for tetrahedra (or a tetrahedron and a box).
    Projections use local coordinates to avoid translation-sensitive tolerances.
    """
    d = a.shape[1]
    if d == 1:
        axes = np.ones((1, 1))
    else:
        axes_list = [*_face_normals(a), *(np.eye(d) if box else _face_normals(b))]
        if d == 3:
            ea = [a[j] - a[i] for i, j in combinations(range(d + 1), 2)]
            eb = list(np.eye(d)) if box else [b[j] - b[i] for i, j in combinations(range(d + 1), 2)]
            for u in ea:
                for v in eb:
                    normal = np.cross(u, v)
                    size = np.linalg.norm(normal)
                    if size > 64 * np.finfo(float).eps * np.linalg.norm(u) * np.linalg.norm(v):
                        axes_list.append(normal)
        axes = np.asarray(axes_list, dtype=float)
    axes = axes / np.linalg.norm(axes, axis=1)[:, None]
    origin = a[0]
    pa, pb = (a - origin) @ axes.T, (b - origin) @ axes.T
    overlap = np.minimum(pa.max(axis=0), pb.max(axis=0)) - np.maximum(pa.min(axis=0), pb.min(axis=0))
    length = max(float(np.ptp(a, axis=0).max()), float(np.ptp(b, axis=0).max()))
    tolerance = 128 * np.finfo(float).eps * length
    return bool(np.all(overlap >= -tolerance)), bool(np.all(overlap > tolerance))


def _check_embedding(points: np.ndarray, cells: np.ndarray) -> None:
    """Reject intersecting/overlapping explicit cells, including hanging contacts.

    A bounding-ball tree limits candidate pairs.  Ambiguous lower-dimensional
    contacts are checked by a small barycentric LP: the intersection must be
    exactly the convex hull of the nodes shared by both connectivities.  This
    is geometric validation, never a heat-solution shortcut.
    """
    vertices = points[cells]
    centers = vertices.mean(axis=1)
    radii = np.linalg.norm(vertices - centers[:, None, :], axis=2).max(axis=1)
    tree = cKDTree(centers)
    lo, hi = vertices.min(axis=1), vertices.max(axis=1)
    maximum_radius = float(radii.max())
    d = points.shape[1]
    pad = 128 * np.finfo(float).eps * float(np.ptp(points, axis=0).max())
    for i, a in enumerate(vertices):
        candidates = tree.query_ball_point(centers[i], radii[i] + maximum_radius + pad)
        for j in candidates:
            if j <= i or np.any(hi[i] < lo[j] - pad) or np.any(hi[j] < lo[i] - pad):
                continue
            shared = np.intersect1d(cells[i], cells[j])
            closed, positive = _intersection(a, vertices[j])
            if not closed:
                continue
            if positive:
                raise ValueError(f"overlapping simplex elements {i} and {j}")
            if not shared.size:
                raise ValueError(f"nonconforming geometric contact between elements {i} and {j}")
            if shared.size == d:
                continue  # Opposite sides of the same complete simplex facet.
            # Maximize the barycentric weight outside the common simplex.
            # Nondimensional local coordinates keep HiGHS' feasibility tolerances
            # independent of whether the mesh is micrometres or kilometres.
            b = vertices[j]
            length = max(float(np.ptp(a, axis=0).max()), float(np.ptp(b, axis=0).max()))
            aa, bb = (a - a[0]) / length, (b - a[0]) / length
            equality = np.zeros((d + 2, 2 * (d + 1)))
            equality[:d, :d + 1], equality[:d, d + 1:] = aa.T, -bb.T
            equality[d, :d + 1], equality[d + 1, d + 1:] = 1.0, 1.0
            rhs = np.r_[np.zeros(d), 1.0, 1.0]
            objective = np.r_[-(~np.isin(cells[i], shared)).astype(float), np.zeros(d + 1)]
            check = linprog(objective, A_eq=equality, b_eq=rhs, bounds=(0, None), method="highs",
                            options={"primal_feasibility_tolerance": 1e-9,
                                     "dual_feasibility_tolerance": 1e-9})
            if not check.success or -float(check.fun) > 1e-8:
                raise ValueError(f"hanging or nonconforming contact between elements {i} and {j}")


def _topology(cells: np.ndarray, d: int) -> tuple[np.ndarray, np.ndarray]:
    rows = np.concatenate([np.delete(cells, i, axis=1) for i in range(d + 1)])
    rows.sort(axis=1)
    facets, inverse, counts = np.unique(rows, axis=0, return_inverse=True, return_counts=True)
    if np.any(counts > 2):
        raise ValueError("nonmanifold mesh: a facet belongs to more than two elements")
    owners = np.tile(np.arange(len(cells)), d + 1)[np.argsort(inverse, kind="stable")]
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    shared = starts[counts == 2]
    if len(cells) > 1:
        a, b = owners[shared], owners[shared + 1]
        graph = coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])),
                           shape=(len(cells), len(cells))).tocsr()
        if connected_components(graph, directed=False, return_labels=False) != 1:
            raise ValueError("disconnected mesh: elements must connect through complete facets")
    exterior = facets[counts == 1]
    if d == 2:
        _, incidences = np.unique(exterior, return_counts=True)
        if np.any(incidences != 2):
            raise ValueError("nonmanifold exterior: every boundary vertex needs two boundary edges")
    elif d == 3:
        edges = np.concatenate([exterior[:, pair] for pair in combinations(range(3), 2)])
        edges.sort(axis=1)
        unique_edges, edge_index, incidences = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
        if np.any(incidences != 2):
            raise ValueError("nonmanifold exterior: every boundary edge needs two boundary faces")
        # A pinched boundary vertex can still have exactly two faces per edge.
        # Its link must be one cycle, not several disjoint cycles.  Each boundary
        # edge contributes one link node at each endpoint; triangle corners join
        # the two link nodes belonging to their common vertex.
        edge_index = edge_index.reshape(3, len(exterior))
        a = np.r_[2 * edge_index[0], 2 * edge_index[0] + 1, 2 * edge_index[1] + 1]
        b = np.r_[2 * edge_index[1], 2 * edge_index[2], 2 * edge_index[2] + 1]
        links = coo_matrix((np.ones(len(a)), (a, b)),
                           shape=(2 * len(unique_edges), 2 * len(unique_edges))).tocsr()
        if connected_components(links, directed=False, return_labels=False) != len(np.unique(exterior)):
            raise ValueError("nonmanifold exterior: a boundary vertex has a disconnected link")
    return facets, counts


def _materials(problem: Problem, points: np.ndarray, cells: np.ndarray) -> np.ndarray:
    labels = np.full(len(cells), problem.default_material, dtype=object)
    if problem.cell_materials is not None:
        if len(problem.cell_materials) != len(cells):
            raise ValueError("cell_materials must cover every simplex element exactly once")
        labels[:] = problem.cell_materials
    else:
        vertices = points[cells]
        low, high = vertices.min(axis=1), vertices.max(axis=1)
        extent = float(np.ptp(points, axis=0).max())
        tolerance = 128 * np.finfo(float).eps * extent
        for i, region in enumerate(problem.regions):
            lo, hi = np.asarray(region.lower_m), np.asarray(region.upper_m)
            if np.any(lo < points.min(axis=0) - tolerance) or np.any(hi > points.max(axis=0) + tolerance):
                raise ValueError(f"region {region.name!r} is outside the mesh bounds")
            for other in problem.regions[:i]:
                overlap = np.minimum(hi, other.upper_m) - np.maximum(lo, other.lower_m)
                if np.all(overlap > tolerance):
                    raise ValueError(f"overlapping material regions {other.name!r} and {region.name!r}")
            inside = np.all(low >= lo - tolerance, axis=1) & np.all(high <= hi + tolerance, axis=1)
            candidates = np.flatnonzero(~inside & np.all(high > lo + tolerance, axis=1)
                                       & np.all(low < hi - tolerance, axis=1))
            box_vertices = np.asarray(list(product(*zip(lo, hi))))
            for cell in candidates:
                if _intersection(vertices[cell], box_vertices, box=True)[1]:
                    raise ValueError(f"element {cell} crosses material interface of region {region.name!r}; use a fitted mesh")
            if not np.any(inside):
                raise ValueError(f"region {region.name!r} covers no complete mesh elements")
            labels[inside] = region.material
    if any(label not in problem.materials for label in labels):
        raise ValueError("an element has an undeclared or uncovered material")
    return labels


def build(problem: Problem) -> MeshData:
    """Build and validate a tensor or explicit conforming P1 simplex mesh.

    The caller must enforce its frozen cell budget *before* calling this
    allocation routine.  ``solver.solve`` repeats that precheck independently.
    Explicit node order and element order are preserved (local vertex order may
    be canonicalized by scikit-fem).  Either simplex orientation is acceptable.
    """
    spec, d = problem.mesh, problem.mesh.dimensions
    constructors = {1: MeshLine, 2: MeshTri, 3: MeshTet}
    elements = {1: ElementLineP1, 2: ElementTriP1, 3: ElementTetP1}
    if spec.kind == "tensor":
        native = constructors[d].init_tensor(*(np.asarray(a, dtype=float) for a in spec.axes))
        points, cells = native.p.T, native.t.T
    else:
        points, cells = np.asarray(spec.points, dtype=float), np.asarray(spec.cells, dtype=np.int64)
        native = None
    if (points.ndim != 2 or points.shape[1] != d or cells.ndim != 2
            or cells.shape[1] != d + 1 or not len(cells) or not np.isfinite(points).all()):
        raise ValueError("invalid or nonfinite simplex point/cell arrays")
    if cells.min() < 0 or cells.max() >= len(points) or np.any(np.diff(np.sort(cells, axis=1), axis=1) == 0):
        raise ValueError("invalid simplex connectivity")
    if len(np.unique(points, axis=0)) != len(points):
        raise ValueError("duplicate mesh coordinates")
    if len(np.unique(np.sort(cells, axis=1), axis=0)) != len(cells):
        raise ValueError("duplicate simplex elements")
    if len(np.unique(cells)) != len(points):
        raise ValueError("dangling mesh nodes are not attached to any element")
    vertices = points[cells]
    jacobians = np.transpose(vertices[:, 1:] - vertices[:, :1], (0, 2, 1))
    determinant = np.linalg.det(jacobians)
    edge_product = np.prod(np.linalg.norm(jacobians, axis=1), axis=1)
    if (not np.isfinite(determinant).all() or not np.isfinite(edge_product).all()
            or np.any(np.abs(determinant) <= 64 * np.finfo(float).eps * edge_product)):
        raise ValueError("degenerate or numerically singular simplex element")
    facets, counts = _topology(cells, d)
    if spec.kind == "simplex":
        _check_embedding(points, cells)
        native = constructors[d](points.T, cells.T)
    # scikit-fem may sort vertices within a cell, but must never reorder elements
    # or nodes: explicit initial temperatures and cell_materials use input order.
    if not np.array_equal(native.p.T, points) or not np.array_equal(np.sort(native.t.T, axis=1), np.sort(cells, axis=1)):
        raise ValueError("native mesh construction changed input node/element ordering")
    cells = native.t.T
    labels = _materials(problem, points, cells)
    native_facets = {tuple(sorted(map(int, row))): i for i, row in enumerate(native.facets.T)}
    exterior = {tuple(map(int, row)) for row in facets[counts == 1]}
    tagged: set[tuple[int, ...]] = set()
    boundary_facets: dict[str, np.ndarray] = {}
    if spec.kind == "tensor":
        tags = {}
        for axis, letter in enumerate("xyz"[:d]):
            for side, coordinate in (("min", spec.axes[axis][0]), ("max", spec.axes[axis][-1])):
                tags[letter + side] = [list(facet) for facet in exterior
                                       if np.all(points[list(facet), axis] == coordinate)]
    else:
        tags = spec.boundaries
    if set(tags) != set(problem.boundaries):
        raise ValueError("thermal boundary names do not match mesh boundary tags")
    for name, rows in tags.items():
        if not rows:
            raise ValueError(f"boundary {name!r} has no facets")
        indices = []
        for row in rows:
            key = tuple(sorted(map(int, row)))
            if key not in native_facets:
                raise ValueError(f"boundary {name!r} contains a facet outside the mesh connectivity")
            if key not in exterior:
                raise ValueError(f"boundary {name!r} contains an interior, not exterior, facet")
            if key in tagged:
                raise ValueError(f"conflicting or repeated boundary facet in {name!r}")
            tagged.add(key)
            indices.append(native_facets[key])
        boundary_facets[name] = np.asarray(sorted(indices), dtype=np.int32)
    if tagged != exterior:
        raise ValueError(f"uncovered exterior facets: {len(exterior - tagged)}; every exterior facet needs exactly one condition")
    prescribed: dict[int, float] = {}
    for name, indices in boundary_facets.items():
        boundary = problem.boundaries[name]
        if boundary.kind == "temperature":
            for node in np.unique(native.facets[:, indices]):
                value = float(boundary.temperature_K)
                if int(node) in prescribed and prescribed[int(node)] != value:
                    raise ValueError(f"conflicting prescribed temperatures at boundary node {node}")
                prescribed[int(node)] = value
    basis = Basis(native, elements[d](), intorder=6)
    if basis.N != len(points) or not np.array_equal(basis.nodal_dofs[0], np.arange(len(points))):
        raise ValueError("thermal adapter requires a scalar nodal P1 basis")
    # Recompute after any local vertex permutation made by the native constructor.
    jacobians = np.transpose(points[cells][:, 1:] - points[cells][:, :1], (0, 2, 1))
    measures = np.abs(np.linalg.det(jacobians)) / factorial(d)
    h = max(float(np.linalg.norm(points[cells[:, i]] - points[cells[:, j]], axis=1).max())
            for i, j in combinations(range(d + 1), 2))
    if not np.isfinite([h, measures.sum(), measures.sum() * problem.measure_scale]).all() or np.any(measures <= 0):
        raise ValueError("nonfinite or unrepresentable physical mesh measures")
    names = tuple(problem.materials)
    material_index = {name: i for i, name in enumerate(names)}
    diagnostics = {"valid": True, "cells": len(cells), "nodes": len(points), "dimensions": d,
                   "h_m": h, "geometric_measure": float(measures.sum()),
                   "physical_volume_m3": float(measures.sum() * problem.measure_scale),
                   "minimum_element_measure": float(measures.min()), "connected_components": 1,
                   "exterior_facets": len(exterior),
                   "boundary_facet_counts": {name: len(indices) for name, indices in boundary_facets.items()}}
    return MeshData(native, basis, labels, np.asarray([material_index[label] for label in labels]),
                    names, boundary_facets, prescribed, measures, np.linalg.inv(jacobians), diagnostics)


def locate_point(data: MeshData, point_m: list[float] | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return containing-element nodes and barycentric weights; never snap outside."""
    point = np.asarray(point_m, dtype=float)
    d = data.mesh.p.shape[0]
    if point.shape != (d,) or not np.isfinite(point).all():
        raise ValueError("probe must have one finite coordinate per mesh dimension")
    cells, points = data.mesh.t.T, data.mesh.p.T
    vertices = points[cells]
    tolerance_m = 128 * np.finfo(float).eps * float(np.ptp(points, axis=0).max())
    candidates = np.flatnonzero(np.all(point >= vertices.min(axis=1) - tolerance_m, axis=1)
                                & np.all(point <= vertices.max(axis=1) + tolerance_m, axis=1))
    for cell in candidates:
        tail = data.inverse_jacobians[cell] @ (point - vertices[cell, 0])
        weights = np.r_[1.0 - tail.sum(), tail]
        tolerance = min(1e-10, 128 * np.finfo(float).eps * np.linalg.cond(data.inverse_jacobians[cell]))
        if np.all(weights >= -tolerance) and np.all(weights <= 1 + tolerance):
            weights = np.clip(weights, 0.0, 1.0)
            return cells[cell].copy(), weights / weights.sum()
    raise ValueError(f"probe {point.tolist()} is outside the mesh domain")