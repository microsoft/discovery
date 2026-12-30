"""A large matrix must not hide the decision for which the tool was called."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CompactComparisonReceipt(unittest.TestCase):
    def test_decision_survives_large_matrix(self):
        labels = list('ABCDE')
        for order, expected in ((labels, 'different'), (labels[::-1], 'equal'), (None, 'underdetermined')):
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as temp:
                directory = Path(temp)
                payload = {'operation': 'hamiltonian', 'n_qubits': 5, 'energy_unit': 'eV',
                           'terms': [{'pauli': 'XIIII', 'coefficient': 1}], 'compare': {
                               'energy_unit': 'eV', 'left_order': labels, 'right_order': order,
                               'terms': [{'pauli': 'IIIIX', 'coefficient': 1}]}}
                request = directory / 'request.json'
                request.write_text(json.dumps(payload), encoding='utf-8')
                call = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('action.py')),
                                       '--request', str(request), '--output', str(directory / 'output')],
                                      capture_output=True, text=True, timeout=15, check=True)
                receipt = json.loads(call.stdout)
                detailed = json.loads((directory / 'output' / 'result.json').read_text(encoding='utf-8'))
                self.assertEqual(receipt['artifact'], 'result.json')
                self.assertLessEqual(len(call.stdout.strip()), 3000)
                self.assertNotIn('matrix', receipt)
                self.assertEqual(detailed['result']['dimension'], 32)
                self.assertEqual(receipt['comparison']['verdict'], expected)
                self.assertEqual(detailed['result']['comparison']['verdict'], expected)
                if expected == 'different':
                    self.assertEqual(receipt['comparison']['witness'],
                                     {'pauli': 'IIIIX', 'left_coefficient_exact': '0', 'right_coefficient_exact': '1'})
                if expected == 'underdetermined':
                    self.assertEqual(receipt['comparison']['reason'], detailed['result']['comparison']['reason'])

    def test_every_difference_and_term_source_reach_the_agent(self):
        # Five qubits forces the compact receipt. The right side drops the constant and flips a sign.
        left = '-0.5 [] + 0.25 [Z0 Z1] + -0.125 [X2 X3] + 0.1 [Y4]'
        right = '0.25 [Z0 Z1] + 0.125 [X2 X3] + 0.1 [Y4]'
        payload = {'operation': 'hamiltonian', 'n_qubits': 5, 'energy_unit': 'hartree', 'terms': left,
                   'compare': {'energy_unit': 'hartree', 'terms': right,
                               'left_order': 'A,B,C,D,E', 'right_order': 'A,B,C,D,E'}}
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / 'request.json').write_text(json.dumps(payload), encoding='utf-8')
            call = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('action.py')),
                                   '--request', str(directory / 'request.json'), '--output', str(directory / 'out')],
                                  capture_output=True, text=True, timeout=15, check=True)
        receipt = json.loads(call.stdout)
        self.assertNotIn('matrix', receipt)
        self.assertEqual(receipt['term_source']['terms_parsed'], 4)
        comparison = receipt['comparison']
        self.assertEqual(comparison['difference_count'], 2)
        self.assertEqual([(d['pauli'], d['kind']) for d in comparison['differences']],
                         [('IIIII', 'missing_on_right'), ('IIXXI', 'sign_flipped')])
        self.assertEqual(comparison['differences_shown'], 2)

    def test_artifact_keeps_every_difference_when_summary_is_trimmed(self):
        # 63 single-term mismatches: the chat summary may trim, result.json must not.
        words = [a + b + c for a in 'IXYZ' for b in 'IXYZ' for c in 'IXYZ'][1:]
        left = ' + '.join('1.0 [' + ' '.join(p + str(i) for i, p in enumerate(w) if p != 'I') + ']' for w in words)
        payload = {'operation': 'hamiltonian', 'n_qubits': 3, 'energy_unit': 'eV', 'terms': left,
                   'compare': {'energy_unit': 'eV', 'terms': '0.1 [X0] + 0.2 [X0]',
                               'left_order': 'A,B,C', 'right_order': 'A,B,C'}}
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / 'request.json').write_text(json.dumps(payload), encoding='utf-8')
            call = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('action.py')),
                                   '--request', str(directory / 'request.json'), '--output', str(directory / 'out')],
                                  capture_output=True, text=True, timeout=15, check=True)
            detailed = json.loads((directory / 'out' / 'result.json').read_text(encoding='utf-8'))
        receipt = json.loads(call.stdout)
        self.assertLessEqual(len(call.stdout.strip()), 3000)
        self.assertEqual(receipt['comparison']['difference_count'], 63)
        self.assertLess(receipt['comparison']['differences_shown'], 63)
        self.assertEqual(len(detailed['result']['comparison']['differences']), 63)
        # 0.1 + 0.2 on the right equals the 0.3-free left only if decimals are exact: XII must be a changed value.
        xii, = [d for d in detailed['result']['comparison']['differences'] if d['pauli'] == 'XII']
        self.assertEqual(xii['right_coefficient_exact'], '3/10')


if __name__ == '__main__':
    unittest.main()