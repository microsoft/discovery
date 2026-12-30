"""Molecule -> qubit Hamiltonian with an exact self-check. Container entry point.

Reads one JSON request (filled by Discovery from typed fields), runs PySCF RHF/ROHF and
CASCI, maps the active-space Hamiltonian to qubits with OpenFermion, and verifies the
qubit operator: its lowest eigenvalue in the requested electron/spin sector must equal
the PySCF CASCI energy. Writes result.json, hamiltonian.txt and FCIDUMP; prints a
bounded summary. No network access, no user code execution.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

VERSION = '0.1.0'
BASES = ('sto-3g', '6-31g', 'cc-pvdz')
MAPPINGS = ('jordan_wigner', 'bravyi_kitaev')
MAX_ATOMS = 20
MAX_QUBITS = 12               # exact self-check must finish in a 1-CPU, 2 GiB worker
COMPRESS_TOL = 1e-12          # hartree; terms below this are dropped and reported
SELF_CHECK_TOL = 1e-8         # hartree; qubit sector ground vs PySCF CASCI
DEGENERACY_TOL = 1e-6         # hartree; orbital-energy degeneracy warning
SUMMARY_LIMIT = 3000
ATOM = re.compile(r'^([A-Z][a-z]?)\s+(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s+(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)'
                  r'\s+(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)$')


class InputError(ValueError):
    pass


def parse_request(req):
    expected = {'operation', 'geometry', 'basis', 'charge', 'multiplicity', 'active_electrons',
                'active_orbitals', 'mapping'}
    if not isinstance(req, dict) or set(req) != expected or req['operation'] != 'build':
        raise InputError(f'request requires exactly {sorted(expected)} with operation "build"')
    atoms = []
    for part in str(req['geometry']).split(';'):
        match = ATOM.match(part.strip())
        if not match:
            raise InputError(f'geometry entry {part.strip()!r} must be "Symbol x y z" in angstrom')
        atoms.append((match.group(1), tuple(float(match.group(i)) for i in (2, 3, 4))))
    if not 1 <= len(atoms) <= MAX_ATOMS:
        raise InputError(f'1 to {MAX_ATOMS} atoms required')
    if req['basis'] not in BASES:
        raise InputError(f'basis must be one of {BASES}')
    if req['mapping'] not in MAPPINGS:
        raise InputError(f'mapping must be one of {MAPPINGS}')

    def integer(key, low, high, allow_all=False):
        value = str(req[key]).strip()
        if allow_all and value == 'all':
            return None
        if not re.fullmatch(r'-?\d+', value) or not low <= int(value) <= high:
            raise InputError(f'{key} must be an integer in [{low}, {high}]' + (' or "all"' if allow_all else ''))
        return int(value)
    return {'atoms': atoms, 'basis': req['basis'], 'mapping': req['mapping'],
            'charge': integer('charge', -4, 4), 'multiplicity': integer('multiplicity', 1, 5),
            'active_electrons': integer('active_electrons', 1, 2 * MAX_QUBITS, True),
            'active_orbitals': integer('active_orbitals', 1, MAX_QUBITS // 2, True)}


def fix_orbital_phases(mo):
    """Deterministic gauge: the largest-magnitude AO coefficient of every MO is positive."""
    mo = mo.copy()
    for j in range(mo.shape[1]):
        k = int(np.argmax(np.abs(mo[:, j]).round(10)))  # first maximum, robust to tiny noise
        if mo[k, j] < 0:
            mo[:, j] *= -1
    return mo


def word(term):
    return ' '.join(f'{p}{q}' for q, p in term)


def to_text(qop):
    """Single-line OpenFermion/HamLib text, constant first, then by qubit count and word."""
    items = sorted(qop.terms.items(), key=lambda kv: (len(kv[0]), [(q, p) for q, p in kv[0]]))
    parts = []
    for term, coef in items:
        if abs(complex(coef).imag) > COMPRESS_TOL:
            raise RuntimeError('non-Hermitian coefficient after compression; refusing to emit')
        parts.append(f'{repr(float(complex(coef).real))} [{word(term)}]')
    return ' + '.join(parts)


def sector_ground(sparse_h, n_qubits, n_alpha, n_beta):
    """Lowest eigenvalue among JW basis states with the given alpha/beta occupation.

    OpenFermion orders spin orbitals alpha0, beta0, alpha1, ...; qubit 0 is the most
    significant bit of the basis index (verified against OpenFermion 1.7.1).
    """
    index = np.arange(2 ** n_qubits)
    bits = (index[:, None] >> (n_qubits - 1 - np.arange(n_qubits))[None, :]) & 1
    keep = (bits[:, 0::2].sum(1) == n_alpha) & (bits[:, 1::2].sum(1) == n_beta)
    block = sparse_h[keep][:, keep]
    return lowest(block), int(keep.sum())


def lowest(sparse_h):
    """Lowest eigenvalue; dense only for small blocks, otherwise sparse Lanczos."""
    from scipy.sparse.linalg import eigsh
    if sparse_h.shape[0] <= 512:
        return float(np.linalg.eigvalsh(sparse_h.toarray())[0])
    return float(eigsh(sparse_h.tocsc(), k=1, which='SA', tol=1e-12, maxiter=20000)[0][0])


def build(spec):
    from pyscf import ao2mo, gto, mcscf, scf
    from pyscf import __version__ as pyscf_version
    from pyscf.tools import fcidump
    import openfermion as of
    from openfermion.chem.molecular_data import spinorb_from_spatial

    spin = spec['multiplicity'] - 1
    try:
        mol = gto.M(atom=[(s, xyz) for s, xyz in spec['atoms']], basis=spec['basis'], unit='Angstrom',
                    charge=spec['charge'], spin=spin, verbose=0)
    except Exception as exc:  # PySCF raises RuntimeError/KeyError for impossible spin or unknown element
        raise InputError(f'molecule rejected by PySCF: {exc}') from exc
    mf = (scf.RHF(mol) if spin == 0 else scf.ROHF(mol))
    mf.conv_tol = 1e-12
    e_hf = float(mf.kernel())
    if not mf.converged:
        raise RuntimeError('SCF did not converge; no Hamiltonian emitted')
    mo = fix_orbital_phases(mf.mo_coeff)
    norb, nelec = mo.shape[1], mol.nelectron
    ncas = norb if spec['active_orbitals'] is None else spec['active_orbitals']
    nelecas = nelec if spec['active_electrons'] is None else spec['active_electrons']
    ncore2 = nelec - nelecas
    if ncas > norb or nelecas > nelec or ncore2 < 0 or ncore2 % 2 or ncore2 // 2 + ncas > norb:
        raise InputError(f'active space ({nelecas}e, {ncas}o) does not fit {nelec} electrons in {norb} orbitals')
    if nelecas > 2 * ncas or nelecas < spin or (nelecas - spin) % 2:
        raise InputError(f'{nelecas} active electrons cannot have multiplicity {spec["multiplicity"]} in {ncas} orbitals')
    n_qubits = 2 * ncas
    if n_qubits > MAX_QUBITS:
        raise InputError(f'{n_qubits} qubits requested; choose an active space of at most {MAX_QUBITS // 2} orbitals')
    if not 0 <= nelecas <= 2 * ncas:
        raise InputError(f'{nelecas} active electrons do not fit {ncas} orbitals')
    n_alpha, n_beta = (nelecas + spin) // 2, (nelecas - spin) // 2

    cas = mcscf.CASCI(mf, ncas, (n_alpha, n_beta))
    cas.verbose = 0
    cas.fcisolver.conv_tol = 1e-12
    e_casci = float(cas.kernel(mo)[0])
    h1, e_core = cas.get_h1eff(mo)
    h2 = ao2mo.restore(1, cas.get_h2eff(mo), ncas)  # chemist notation (pq|rs)
    one_so, two_so = spinorb_from_spatial(h1, np.asarray(h2.transpose(0, 2, 3, 1), order='C'))
    fermion = of.get_fermion_operator(of.InteractionOperator(float(e_core), one_so, 0.5 * two_so))
    mapper = of.jordan_wigner if spec['mapping'] == 'jordan_wigner' else of.bravyi_kitaev
    raw = mapper(fermion)
    qop = of.QubitOperator()
    dropped, dropped_norm = 0, 0.0
    for term, coef in raw.terms.items():
        if abs(coef) > COMPRESS_TOL:
            qop += of.QubitOperator(term, complex(coef).real)
        else:
            dropped += 1
            dropped_norm += abs(coef)

    # Exact self-check: JW sector ground state must reproduce PySCF CASCI. For BK, also show
    # the emitted operator is isospectral with JW (same lowest eigenvalue over all particle numbers).
    jw_sparse = of.get_sparse_operator(of.jordan_wigner(fermion), n_qubits=n_qubits)
    e_sector, sector_dim = sector_ground(jw_sparse, n_qubits, n_alpha, n_beta)
    emitted = of.get_sparse_operator(qop, n_qubits=n_qubits)
    if abs(emitted - emitted.getH()).max() > 1e-10:
        raise RuntimeError('emitted operator is not Hermitian')
    e_any = lowest(emitted)
    e_any_jw = lowest(jw_sparse)
    checks = {'sector_ground_minus_casci': e_sector - e_casci,
              'emitted_vs_jw_lowest_any_sector': e_any - e_any_jw,
              'tolerance_hartree': SELF_CHECK_TOL}
    passed = abs(checks['sector_ground_minus_casci']) < SELF_CHECK_TOL and abs(checks['emitted_vs_jw_lowest_any_sector']) < SELF_CHECK_TOL
    if not passed:
        raise RuntimeError(f'self-check failed: {checks}')

    mo_e = mf.mo_energy[ncore2 // 2: ncore2 // 2 + ncas]
    full = np.asarray(mf.mo_energy)
    degenerate = sorted({int(i) for i in range(ncore2 // 2, ncore2 // 2 + ncas)
                         for j in range(len(full)) if i != j and abs(full[i] - full[j]) < DEGENERACY_TOL})
    constant = float(complex(qop.terms.get((), 0.0)).real)
    text = to_text(qop)
    return {
        'n_qubits': n_qubits, 'n_terms': len(qop.terms), 'energy_unit': 'hartree',
        'mapping': spec['mapping'], 'hamiltonian_text': text, 'constant': constant,
        'one_norm_without_constant': float(sum(abs(c) for t, c in qop.terms.items() if t)),
        'energies': {'hartree_fock': e_hf, 'casci': e_casci, 'qubit_sector_ground': e_sector,
                     'qubit_lowest_any_particle_number': e_any,
                     'nuclear_repulsion': float(mol.energy_nuc()), 'frozen_core': float(e_core)},
        'sector': {'n_alpha': n_alpha, 'n_beta': n_beta, 'dimension': sector_dim,
                   'lowest_is_in_sector': abs(e_any - e_sector) < SELF_CHECK_TOL},
        'active_space': {'electrons': nelecas, 'orbitals': ncas, 'frozen_core_orbitals': ncore2 // 2,
                         'total_orbitals': norb, 'total_electrons': nelec,
                         'active_orbital_energies': [float(e) for e in mo_e],
                         'degenerate_orbitals': degenerate},
        'self_check': {'passed': True, **checks},
        'compression': {'tolerance': COMPRESS_TOL, 'dropped_terms': dropped, 'dropped_one_norm': dropped_norm},
        'conventions': {
            'qubit_order': 'OpenFermion: index k is spin orbital k; even k alpha, odd k beta; index 0 leftmost',
            'orbital_phase': 'largest-magnitude AO coefficient of each MO made positive',
            'reference': 'RHF' if spin == 0 else 'ROHF', 'geometry_unit': 'angstrom',
            'two_electron_convention': 'PySCF chemist (pq|rs) -> OpenFermion via transpose(0,2,3,1)'},
        '_fcidump': (fcidump, h1, h2, ncas, nelecas, float(e_core), spin),
        'provenance_versions': {'pyscf': pyscf_version, 'openfermion': of.__version__, 'numpy': np.__version__},
    }


def failure(code, message):
    return {'status': 'failed', 'error': {'code': code, 'message': message}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    extra = None
    try:
        raw = args.request.read_bytes()
        if len(raw) > 65536:
            raise InputError('request exceeds 64 KiB')
        spec = parse_request(json.loads(raw.decode('utf-8-sig')))
        result = build(spec)
        extra = result.pop('_fcidump')
        versions = result.pop('provenance_versions')
        out = {'status': 'completed', 'operation': 'build', 'result': result,
               'provenance': {'tool_version': VERSION, **versions, 'backend': 'local_cpu',
                              'input': {'geometry_angstrom': [[s, *xyz] for s, xyz in spec['atoms']],
                                        'basis': spec['basis'], 'charge': spec['charge'],
                                        'multiplicity': spec['multiplicity']}}}
    except (InputError, json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        out = failure('INVALID_OR_UNSUPPORTED_INPUT', str(exc))
    except Exception as exc:  # numerical failure: report, never emit an unverified Hamiltonian
        out = failure('COMPUTATION_FAILED', f'{type(exc).__name__}: {exc}')
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        with (args.output / 'result.json').open('x', encoding='utf-8') as stream:
            json.dump(out, stream, allow_nan=False, indent=1)
        if out['status'] == 'completed':
            (args.output / 'hamiltonian.txt').open('x', encoding='utf-8').write(out['result']['hamiltonian_text'] + '\n')
            fcidump, h1, h2, ncas, nelecas, e_core, spin = extra
            fcidump.from_integrals(str(args.output / 'FCIDUMP'), h1, h2, ncas, nelecas, nuc=e_core, ms=spin)
    except OSError as exc:
        out = failure('OUTPUT_WRITE_ERROR', str(exc))
    summary = out
    if out['status'] == 'completed':
        r = out['result']
        summary = {'status': 'completed', 'operation': 'build', 'artifacts': ['result.json', 'hamiltonian.txt', 'FCIDUMP'],
                   **{k: r[k] for k in ('n_qubits', 'n_terms', 'energy_unit', 'mapping', 'constant')},
                   'energies': r['energies'], 'sector': r['sector'],
                   'active_space': {k: r['active_space'][k] for k in ('electrons', 'orbitals', 'frozen_core_orbitals', 'degenerate_orbitals')},
                   'self_check_passed': r['self_check']['passed']}
        text = r['hamiltonian_text']
        room = SUMMARY_LIMIT - len(json.dumps(summary)) - 40
        summary['hamiltonian_text'] = text if len(text) <= room else 'too long for chat; see hamiltonian.txt'
    print(json.dumps(summary, allow_nan=False))
    return 0 if out['status'] == 'completed' else 2


if __name__ == '__main__':
    sys.exit(main())
