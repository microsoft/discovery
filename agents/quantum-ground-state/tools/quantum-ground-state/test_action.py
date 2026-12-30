"""Black-box tests of the container entry point against independent analytic and numeric references."""
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
ACTION = yaml.safe_load((HERE / 'tool.yaml').read_text('utf-8'))['actions'][0]
PACKAGE = HERE.parents[1]
H2 = json.loads((PACKAGE / 'test-case.json').read_text('utf-8'))['cases'][0]['prompt'].split(': ', 1)[1]


def call(terms_text, n_qubits='2', energy_unit='dimensionless', electrons='any', candidate_energy='none'):
    values = dict(n_qubits=n_qubits, energy_unit=energy_unit, terms_text=terms_text,
                  electrons=electrons, candidate_energy=candidate_energy)
    for key, value in values.items():
        rule = ACTION['input_schema']['properties'][key]
        assert value in rule.get('enum', [value]) and re.search(rule.get('pattern', ''), value), (key, value)
    text = ACTION['inline_files'][0]['content']
    for key, value in values.items():
        text = text.replace('{{' + key + '}}', value)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / 'solve.json').write_text(text, encoding='utf-8')
        proc = subprocess.run([sys.executable, '-B', str(HERE / 'action.py'), '--request', str(root / 'solve.json'),
                               '--output', str(root / 'out')], capture_output=True, text=True, timeout=300)
        result = json.loads((root / 'out' / 'result.json').read_text(encoding='utf-8'))
    assert json.loads(proc.stdout)['status'] == result['status']
    return proc.returncode, result


def dense(terms, n):
    """Independent reference: build the matrix with explicit Kronecker products."""
    p = {'I': np.eye(2), 'X': np.array([[0, 1], [1, 0]]), 'Y': np.array([[0, -1j], [1j, 0]]), 'Z': np.diag([1, -1])}
    h = np.zeros((2 ** n, 2 ** n), dtype=complex)
    for word, c in terms:
        m = np.array([[1]])
        for ch in word:
            m = np.kron(m, p[ch])
        h += c * m
    return h


class GroundStateTests(unittest.TestCase):
    def test_transverse_field_ising_matches_kronecker_reference(self):
        code, r = call('1.0 [Z0 Z1] + 0.5 [X0] + 0.5 [X1]')
        self.assertEqual(code, 0, r)
        self.assertAlmostEqual(r['result']['ground_energy'], -math.sqrt(2), delta=1e-12)
        ref = np.linalg.eigvalsh(dense([('ZZ', 1.0), ('XI', 0.5), ('IX', 0.5)], 2))
        np.testing.assert_allclose(r['result']['lowest_energies'], ref, atol=1e-12)

    def test_y_terms_and_qubit_order(self):
        # Y on qubit 0 only, plus Z on qubit 2: checks Y phase and most-significant-qubit-first ordering.
        terms = '0.7 [Y0 X1] + -0.3 [Z2] + 0.2 [Y0 Y2]'
        code, r = call(terms, n_qubits='3')
        ref = np.linalg.eigvalsh(dense([('YXI', 0.7), ('IIZ', -0.3), ('YIY', 0.2)], 3))
        np.testing.assert_allclose(r['result']['lowest_energies'], ref[:6], atol=1e-12)

    def test_degeneracy_and_gap(self):
        r = call('1.0 [Z0 Z1] + 1.0 [X0 X1]')[1]['result']
        self.assertEqual((r['ground_energy'], r['ground_degeneracy'], r['first_excitation_gap']), (-2.0, 1, 2.0))
        r = call('1.0 [Z0]')[1]['result']  # Z on qubit 0 of 2 qubits: -1 twice
        self.assertEqual(r['ground_degeneracy'], 2)
        self.assertIsNotNone(r['degeneracy_note'])

    def test_h2_sector_candidate_and_chemical_accuracy(self):
        code, r = call(H2, n_qubits='4', energy_unit='hartree', electrons='1,1', candidate_energy='-1.1372')
        res = r['result']
        self.assertAlmostEqual(res['ground_energy'], -1.1372701746609026, delta=1e-10)
        self.assertEqual((res['sector']['dimension'], res['sector']['conserved']), (4, True))
        self.assertAlmostEqual(res['candidate']['minus_exact'], 7.017e-05, delta=1e-8)
        self.assertTrue(res['candidate']['within_chemical_accuracy'])
        self.assertFalse(res['candidate']['below_exact_ground'])
        self.assertLess(res['ground_residual'], 1e-10)

    def test_sector_differs_from_global_minimum(self):
        # Number operator-like Hamiltonian: global minimum at 2 electrons, sector (0,0) energy is 0.
        r = call('-1.0 [] + 0.5 [Z0] + 0.5 [Z1]', n_qubits='2', electrons='0,0')[1]['result']
        self.assertEqual(r['ground_energy'], 0.0)
        self.assertEqual(r['sector']['lowest_any_particle_number'], -2.0)
        self.assertEqual(r['sector']['sector_minus_global_ground'], 2.0)

    def test_non_conserving_operator_is_flagged(self):
        r = call('1.0 [X0] + 1.0 [Z1]', n_qubits='2', electrons='1,0')[1]['result']
        self.assertFalse(r['sector']['conserved'])

    def test_candidate_below_exact_is_flagged(self):
        r = call('1.0 [Z0 Z1] + 0.5 [X0] + 0.5 [X1]', candidate_energy='-1.5')[1]['result']
        self.assertTrue(r['candidate']['below_exact_ground'])
        self.assertNotIn('within_chemical_accuracy', r['candidate'])  # dimensionless: no chemistry threshold

    def test_ten_qubits_uses_sparse_path(self):
        terms = ' + '.join(f'-1.0 [Z{i} Z{i+1}]' for i in range(9)) + ' + ' + ' + '.join(f'-0.5 [X{i}]' for i in range(10))
        code, r = call(terms, n_qubits='10')
        self.assertEqual(code, 0, r)
        self.assertLess(r['result']['ground_residual'], 1e-8)

    def test_rejections(self):
        for kwargs in ({'terms_text': '(0.5+0.1j) [Z0]'}, {'terms_text': '1.0 [Z2]'}, {'terms_text': '1.0 [X0 Z0]'},
                       {'terms_text': '1.0 [Z0]', 'electrons': '2,0'}, {'terms_text': '1.0 [Z0]', 'n_qubits': '3', 'electrons': '1,0'}):
            with self.subTest(kwargs):
                code, r = call(**kwargs)
                self.assertEqual((code, r['error']['code']), (2, 'INVALID_OR_UNSUPPORTED_INPUT'))

    def test_schema_blocks_template_breaking_text(self):
        pattern = ACTION['input_schema']['properties']['terms_text']['pattern']
        for bad in ('1.0 [Z0]"', '1.0 [Z0]\\n', '1.0 [Z0]\n+ 1.0 [Z1]', '1.0 [z0]', ''):
            self.assertIsNone(re.search(pattern, bad), bad)

    def test_cases_and_readme_are_in_sync(self):
        cases = json.loads((PACKAGE / 'test-case.json').read_text('utf-8'))['cases']
        self.assertGreaterEqual(len(cases), 3)
        self.assertIn(cases[0]['prompt'], (PACKAGE / 'README.md').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
