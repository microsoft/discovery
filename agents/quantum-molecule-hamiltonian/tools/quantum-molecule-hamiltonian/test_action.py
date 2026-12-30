"""Black-box tests of the container entry point; independent references, no model or cloud.

Run inside the built image (PySCF and OpenFermion required), for example:
  podman run --rm --entrypoint python -v $PWD:/t:ro <image> -m unittest discover -s /t -p 'test_*.py'
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
TOOL = yaml.safe_load((HERE / 'tool.yaml').read_text('utf-8'))
ACTION = TOOL['actions'][0]


def call(**fields):
    values = {'basis': 'sto-3g', 'charge': '0', 'multiplicity': '1', 'active_electrons': 'all',
              'active_orbitals': 'all', 'mapping': 'jordan_wigner', **fields}
    spec = ACTION['input_schema']
    for key, value in values.items():
        rule = spec['properties'][key]
        assert value in rule.get('enum', [value]) and re.search(rule.get('pattern', ''), value), (key, value)
    text = ACTION['inline_files'][0]['content']
    for key, value in values.items():
        text = text.replace('{{' + key + '}}', value)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / 'build.json').write_text(text, encoding='utf-8')
        proc = subprocess.run([sys.executable, '-B', str(HERE / 'action.py'), '--request', str(root / 'build.json'),
                               '--output', str(root / 'out')], capture_output=True, text=True, timeout=600)
        result = json.loads((root / 'out' / 'result.json').read_text(encoding='utf-8'))
        files = sorted(p.name for p in (root / 'out').iterdir())
        hamiltonian = (root / 'out' / 'hamiltonian.txt').read_text() if 'hamiltonian.txt' in files else None
        fcidump = (root / 'out' / 'FCIDUMP').read_text() if 'FCIDUMP' in files else None
    summary = json.loads(proc.stdout)
    assert len(proc.stdout.strip()) <= 3000, 'summary must stay chat-sized'
    assert summary['status'] == result['status']
    return proc.returncode, result, files, hamiltonian, fcidump


class MoleculeHamiltonianTests(unittest.TestCase):
    def test_h2_matches_bundled_psi4_reference(self):
        import openfermion as of
        from openfermion.chem import MolecularData
        code, r, files, text, fcidump = call(geometry='H 0 0 0; H 0 0 0.7414')
        self.assertEqual(code, 0, r)
        self.assertEqual(files, ['FCIDUMP', 'hamiltonian.txt', 'result.json'])
        res = r['result']
        self.assertEqual((res['n_qubits'], res['n_terms']), (4, 15))
        self.assertTrue(res['self_check']['passed'])
        data = os.path.join(os.path.dirname(of.__file__), 'testing', 'data', 'H2_sto-3g_singlet_0.7414')
        ref = MolecularData([('H', (0, 0, 0)), ('H', (0, 0, 0.7414))], 'sto-3g', 1, filename=data)
        ref.load()
        self.assertAlmostEqual(res['energies']['casci'], ref.fci_energy, delta=1e-7)
        self.assertAlmostEqual(res['energies']['hartree_fock'], ref.hf_energy, delta=1e-7)
        mine = of.get_sparse_operator(sum((of.QubitOperator(w.strip('[]'), float(c)) for c, w in
                                           (p.split(' ', 1) for p in text.strip().split(' + '))), of.QubitOperator()), 4)
        theirs = of.get_sparse_operator(of.jordan_wigner(ref.get_molecular_hamiltonian()), 4)
        np.testing.assert_allclose(np.linalg.eigvalsh(mine.toarray()), np.linalg.eigvalsh(theirs.toarray()), atol=1e-7)
        self.assertIn('&FCINORB=2,NELEC=2,MS2=0,', ''.join(fcidump.split()))

    def test_lih_frozen_core_matches_openfermion_tutorial(self):
        code, r, *_ = call(geometry='Li 0 0 0; H 0 0 1.45', active_electrons='2', active_orbitals='2')
        res = r['result']
        self.assertEqual((res['n_qubits'], res['n_terms'], res['active_space']['frozen_core_orbitals']), (4, 27, 1))
        self.assertAlmostEqual(res['energies']['casci'], -7.862773163027976, delta=1e-6)

    def test_bravyi_kitaev_is_isospectral_with_jordan_wigner(self):
        jw = call(geometry='H 0 0 0; H 0 0 0.7414')[1]['result']
        bk = call(geometry='H 0 0 0; H 0 0 0.7414', mapping='bravyi_kitaev')[1]['result']
        self.assertNotEqual(jw['hamiltonian_text'], bk['hamiltonian_text'])
        self.assertAlmostEqual(bk['energies']['qubit_lowest_any_particle_number'],
                               jw['energies']['qubit_lowest_any_particle_number'], delta=1e-10)

    def test_open_shell_triplet_uses_rohf_and_flags_degeneracy(self):
        res = call(geometry='O 0 0 0; O 0 0 1.2075', multiplicity='3', active_electrons='2', active_orbitals='2')[1]['result']
        self.assertEqual(res['conventions']['reference'], 'ROHF')
        self.assertEqual((res['sector']['n_alpha'], res['sector']['n_beta']), (2, 0))
        self.assertTrue(res['active_space']['degenerate_orbitals'])
        self.assertAlmostEqual(res['energies']['casci'], -147.63216699, delta=1e-6)

    def test_strong_correlation_is_captured(self):
        res = call(geometry='H 0 0 0; H 0 0 2.5')[1]['result']
        self.assertAlmostEqual(res['energies']['casci'], -0.93605492, delta=1e-6)
        self.assertGreater(res['energies']['casci'] - res['energies']['hartree_fock'], -0.24)
        self.assertLess(res['energies']['casci'] - res['energies']['hartree_fock'], -0.23)

    def test_output_is_deterministic(self):
        first = call(geometry='H 0 0 0; H 0 0 0.7414')[1]['result']['hamiltonian_text']
        second = call(geometry='H 0 0 0; H 0 0 0.7414')[1]['result']['hamiltonian_text']
        self.assertEqual(first, second)

    def test_rejections(self):
        water = 'O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692'
        for fields in ({'geometry': water}, {'geometry': water, 'active_electrons': '6', 'active_orbitals': '6'},
                       {'geometry': 'H 0 0 0; H 0 0 0.74; H 0 0 1.48'},
                       {'geometry': 'Li 0 0 0; H 0 0 1.45', 'active_electrons': '3', 'active_orbitals': '2'}):
            with self.subTest(fields):
                code, r, files, *_ = call(**fields)
                self.assertEqual((code, r['status'], r['error']['code']), (2, 'failed', 'INVALID_OR_UNSUPPORTED_INPUT'))
                self.assertEqual(files, ['result.json'])

    def test_schema_blocks_template_breaking_geometry(self):
        pattern = ACTION['input_schema']['properties']['geometry']['pattern']
        for bad in ('H 0 0 0", "basis": "x', 'H 0 0 0\nH 0 0 1', 'h 0 0 0', 'H 0 0', ''):
            self.assertIsNone(re.search(pattern, bad), bad)
        self.assertIsNotNone(re.search(pattern, 'O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692'))


class TestCaseFileTests(unittest.TestCase):
    def test_cases_and_readme_are_in_sync(self):
        package = HERE.parents[1]
        cases = json.loads((package / 'test-case.json').read_text('utf-8'))['cases']
        self.assertGreaterEqual(len(cases), 3)
        self.assertIn(cases[0]['prompt'], (package / 'README.md').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
