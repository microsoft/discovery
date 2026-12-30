"""Exact ground-state reference for a small qubit Hamiltonian. Container entry point.

Input: one line of OpenFermion/HamLib Pauli text (index 0 = leftmost qubit), a unit, and an
optional fermionic sector (alpha and beta electron counts under the Jordan-Wigner layout
alpha0, beta0, alpha1, ...). Output: the lowest eigenvalues, degeneracy, gap, residual and,
when a sector is given, the gap between the sector ground state and the lowest state of any
particle number. Optionally compares a candidate energy (for example a VQE result) with the
exact value. Pure NumPy/SciPy; no network, no user code.
"""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import sys

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.linalg import eigsh

VERSION = '0.1.0'
MAX_QUBITS = 10
MAX_TERMS = 2048
UNITS = ('hartree', 'eV', 'dimensionless', 'rad/s')
CHEMICAL_ACCURACY_HARTREE = 0.0016  # 1 kcal/mol, the usual chemistry threshold
TERM = re.compile(r'\s*(?:\(([^()\s]+)\)|([-+]?[0-9][0-9.eE+-]*))\s*\[([^\]]*)\]\s*(\+(?=\s*\S)|$)')
FACTOR = re.compile(r'([XYZ])([0-9]+)')


class InputError(ValueError):
    pass


def parse_terms(text, n):
    if not isinstance(text, str) or not text.strip() or len(text) > 200_000:
        raise InputError('terms text: nonempty string up to 200,000 characters required')
    terms, pos = {}, 0
    while pos < len(text):
        m = TERM.match(text, pos)
        if not m or m.end() == pos:
            raise InputError(f'terms text: cannot parse at character {pos}')
        try:
            value = complex(m.group(1) or m.group(2))
        except ValueError as exc:
            raise InputError(f'terms text: bad coefficient {m.group(1) or m.group(2)!r}') from exc
        if value.imag != 0 or not math.isfinite(value.real):
            raise InputError('terms text: coefficients must be finite and real (Hermitian form)')
        word = ['I'] * n
        for f in m.group(3).split():
            p = FACTOR.fullmatch(f)
            if not p or int(p.group(2)) >= n:
                raise InputError(f'terms text: factor {f!r} needs X/Y/Z and an index below n_qubits')
            if word[int(p.group(2))] != 'I':
                raise InputError(f'terms text: qubit {p.group(2)} repeated within one term')
            word[int(p.group(2))] = p.group(1)
        key = ''.join(word)
        terms[key] = terms.get(key, Fraction(0)) + Fraction(repr(value.real))
        pos = m.end()
    if len(terms) > MAX_TERMS:
        raise InputError(f'at most {MAX_TERMS} distinct Pauli terms')
    return {w: float(c) for w, c in terms.items() if c != 0}


def pauli_matrix(terms, n):
    """Sparse 2^n matrix; qubit 0 is the most significant bit (OpenFermion convention)."""
    dim = 2 ** n
    idx = np.arange(dim)
    rows, cols, vals = [], [], []
    for word, coef in terms.items():
        flip = 0
        phase = np.ones(dim, dtype=complex)
        for q, p in enumerate(word):
            bit = n - 1 - q
            b = (idx >> bit) & 1
            if p in 'XY':
                flip |= 1 << bit
            if p == 'Z':
                phase *= 1 - 2 * b
            elif p == 'Y':
                phase *= 1j * (1 - 2 * b)  # Y|0> = i|1>, Y|1> = -i|0>
        rows.append(idx ^ flip)
        cols.append(idx)
        vals.append(coef * phase)
    h = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(dim, dim)).tocsr()
    h.sum_duplicates()
    return h


def sector_mask(n, n_alpha, n_beta):
    if n % 2:
        raise InputError('an electron sector needs an even number of qubits (alpha/beta pairs)')
    idx = np.arange(2 ** n)
    bits = (idx[:, None] >> (n - 1 - np.arange(n))[None, :]) & 1
    if not (0 <= n_alpha <= n // 2 and 0 <= n_beta <= n // 2):
        raise InputError(f'alpha and beta counts must each be between 0 and {n // 2}')
    return (bits[:, 0::2].sum(1) == n_alpha) & (bits[:, 1::2].sum(1) == n_beta)


def lowest(h, k):
    dim = h.shape[0]
    k = min(k, dim)
    if dim <= 1024:
        values, vectors = np.linalg.eigh(h.toarray())
        return values[:k], vectors[:, :k]
    values, vectors = eigsh(h.tocsc(), k=k, which='SA', tol=1e-12, maxiter=50000)
    order = np.argsort(values)
    return values[order], vectors[:, order]


def solve(spec):
    n = spec['n_qubits']
    terms = parse_terms(spec['terms_text'], n)
    h = pauli_matrix(terms, n)
    herm = float(abs(h - h.getH()).max()) if h.nnz else 0.0
    if herm > 1e-12:
        raise InputError('Hamiltonian is not Hermitian')
    scale = max(1.0, sum(abs(c) for c in terms.values()))
    tol = 1e-8 * scale
    k = 6
    any_values, any_vectors = lowest(h, k)
    result = {'n_qubits': n, 'n_terms': len(terms), 'energy_unit': spec['energy_unit'],
              'one_norm': float(sum(abs(c) for c in terms.values())),
              'hermitian_residual': herm, 'degeneracy_tolerance': tol}
    target_values, target_vectors, basis = any_values, any_vectors, None
    if spec['sector'] is not None:
        n_alpha, n_beta = spec['sector']
        mask = sector_mask(n, n_alpha, n_beta)
        block = h[mask][:, mask]
        # Leakage between sectors means the operator does not conserve this sector.
        leak = float(abs(h[mask][:, ~mask]).max()) if (~mask).any() and h[mask][:, ~mask].nnz else 0.0
        target_values, target_vectors = lowest(block, k)
        basis = np.flatnonzero(mask)
        result['sector'] = {'n_alpha': n_alpha, 'n_beta': n_beta, 'dimension': int(mask.sum()),
                            'max_coupling_to_other_sectors': leak, 'conserved': leak < 1e-12,
                            'lowest_any_particle_number': float(any_values[0]),
                            'sector_minus_global_ground': float(target_values[0] - any_values[0])}
    e0 = float(target_values[0])
    degeneracy = int(np.sum(np.abs(target_values - e0) < tol))
    vec = target_vectors[:, 0]
    full = np.zeros(2 ** n, dtype=complex)
    if basis is None:
        full[:] = vec
    else:
        full[basis] = vec
    residual = float(np.linalg.norm(h @ full - e0 * full))
    above = target_values[np.abs(target_values - e0) >= tol]
    result.update({'ground_energy': e0, 'lowest_energies': [float(v) for v in target_values],
                   'ground_degeneracy': degeneracy,
                   'degeneracy_note': None if degeneracy == 1 else 'ground level is degenerate; the listed state is one vector in that space',
                   'first_excitation_gap': float(above[0] - e0) if above.size else None,
                   'ground_residual': residual})
    weights = np.abs(full) ** 2
    top = np.argsort(-weights)[:4]
    result['dominant_basis_states'] = [{'bitstring': format(int(i), f'0{n}b'), 'weight': float(weights[i])}
                                       for i in top if weights[i] > 1e-6]
    if spec['candidate'] is not None:
        err = spec['candidate'] - e0
        result['candidate'] = {'energy': spec['candidate'], 'minus_exact': err,
                               'below_exact_ground': err < -tol}
        if spec['energy_unit'] == 'hartree':
            result['candidate']['within_chemical_accuracy'] = abs(err) <= CHEMICAL_ACCURACY_HARTREE
            result['candidate']['chemical_accuracy_hartree'] = CHEMICAL_ACCURACY_HARTREE
    return result


def parse_request(req):
    expected = {'operation', 'n_qubits', 'energy_unit', 'terms_text', 'electrons', 'candidate_energy'}
    if not isinstance(req, dict) or set(req) != expected or req['operation'] != 'ground_state':
        raise InputError(f'request requires exactly {sorted(expected)} with operation "ground_state"')
    n = str(req['n_qubits'])
    if not re.fullmatch(r'\d+', n) or not 1 <= int(n) <= MAX_QUBITS:
        raise InputError(f'n_qubits must be 1 to {MAX_QUBITS}')
    if req['energy_unit'] not in UNITS:
        raise InputError(f'energy_unit must be one of {UNITS}')
    electrons = str(req['electrons']).strip()
    sector = None
    if electrons != 'any':
        m = re.fullmatch(r'(\d+)\s*,\s*(\d+)', electrons)
        if not m:
            raise InputError('electrons must be "any" or "n_alpha,n_beta" (for example "1,1")')
        sector = (int(m.group(1)), int(m.group(2)))
    candidate = str(req['candidate_energy']).strip()
    if candidate == 'none':
        value = None
    else:
        try:
            value = float(candidate)
        except ValueError as exc:
            raise InputError('candidate_energy must be a number or "none"') from exc
        if not math.isfinite(value):
            raise InputError('candidate_energy must be finite')
    return {'n_qubits': int(n), 'energy_unit': req['energy_unit'], 'terms_text': req['terms_text'],
            'sector': sector, 'candidate': value}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        raw = args.request.read_bytes()
        if len(raw) > 262144:
            raise InputError('request exceeds 256 KiB')
        out = {'status': 'completed', 'operation': 'ground_state',
               'result': solve(parse_request(json.loads(raw.decode('utf-8-sig')))),
               'provenance': {'tool_version': VERSION, 'numpy': np.__version__, 'backend': 'local_cpu',
                              'convention': 'index 0 is the leftmost (most significant) qubit; '
                                            'sector uses Jordan-Wigner alpha0, beta0, alpha1, ... ordering'}}
    except (InputError, json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        out = {'status': 'failed', 'error': {'code': 'INVALID_OR_UNSUPPORTED_INPUT', 'message': str(exc)}}
    except Exception as exc:
        out = {'status': 'failed', 'error': {'code': 'COMPUTATION_FAILED', 'message': f'{type(exc).__name__}: {exc}'}}
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        with (args.output / 'result.json').open('x', encoding='utf-8') as stream:
            json.dump(out, stream, allow_nan=False, indent=1)
    except OSError as exc:
        out = {'status': 'failed', 'error': {'code': 'OUTPUT_WRITE_ERROR', 'message': str(exc)}}
    print(json.dumps(out, allow_nan=False))
    return 0 if out['status'] == 'completed' else 2


if __name__ == '__main__':
    sys.exit(main())
