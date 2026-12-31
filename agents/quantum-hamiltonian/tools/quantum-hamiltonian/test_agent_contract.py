"""Contract for the typed Discovery transport and the shipped runnable cases.

Discovery inserts action arguments into the registered inline template without JSON
escaping. These checks render the actual templates, prove the schema blocks characters
that could break the request, and run every test-case.json case's arguments locally.
"""
import json
from pathlib import Path
import re
import unittest

import yaml  # development validator dependency; not installed in the action image

from reference import dispatch

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1]
TOOL = yaml.safe_load((HERE / 'tool.yaml').read_text('utf-8'))
ACTIONS = {a['name']: a for a in TOOL['actions']}


def render(action, values):
    spec = ACTIONS[action]['input_schema']
    assert set(values) == set(spec['required']) == set(spec['properties'])
    for key, value in values.items():
        rule = spec['properties'][key]
        assert value in rule.get('enum', [value]), (key, value)
        assert re.search(rule.get('pattern', ''), value), (key, value)
    text = ACTIONS[action]['inline_files'][0]['content']
    for key, value in values.items():
        text = text.replace('{{' + key + '}}', value)
    assert '{{' not in text
    return json.loads(text)


# Typed arguments an agent should send for each test-case.json case, in order.
CASE_ARGUMENTS = [
    ('compare', {'n_qubits': '3', 'energy_unit': 'hartree',
                 'left_terms_text': '-0.5 [] + 0.3 [Z0] + -0.12 [Z0 Z1] + 0.08 [X0 X2] + 0.05 [Y1 Y2]',
                 'right_terms_text': '0.3 [Z0] + 0.12 [Z0 Z1] + 0.08 [X0 X2] + 0.05 [Y1 Y2]',
                 'left_wires': 'A,B,C', 'right_wires': 'A,B,C'}),
    ('compare', {'n_qubits': '2', 'energy_unit': 'eV', 'left_terms_text': '1.0 [X0]',
                 'right_terms_text': '1.0 [X1]', 'left_wires': 'A,B', 'right_wires': 'B,A'}),
    ('inspect', {'n_qubits': '2', 'energy_unit': 'eV', 'terms_text': '-0.5 [] + 0.25 [Z0 Z1]'}),
]


class HamiltonianAgentContract(unittest.TestCase):
    def test_confirmed_actions_are_exposable(self):
        agent = yaml.safe_load((PACKAGE / 'agent.yaml').read_text('utf-8'))
        ext = agent['discoveryExtensions']
        self.assertIs(ext['disableDiscoveryInjectedTools'], False)
        self.assertIs(ext['disableDataHandlingTools'], True)
        self.assertEqual(ext['humanInTheLoop'], 'Enabled')
        self.assertEqual(ext['tools'], [{'toolId': '{{quantumHamiltonianToolId}}', 'confirmation': 'Enabled'}])
        self.assertEqual(set(ACTIONS), {'inspect', 'compare'})
        self.assertNotIn('request_json', json.dumps(TOOL))

    def test_schema_blocks_template_breaking_text(self):
        props = ACTIONS['compare']['input_schema']['properties']
        for bad in ('1.0 [Z0]"', '1.0 [Z0]\\n', '1.0 [Z0]\n+ 1.0 [Z1]', '1.0 [z0]', '', '1.0 [Z0]", "x": "'):
            self.assertIsNone(re.search(props['left_terms_text']['pattern'], bad), bad)
        for bad in ('A,"B', 'A\nB', 'A;B', '1,2', ''):
            self.assertIsNone(re.search(props['left_wires']['pattern'], bad), bad)
        for good in ('A,B,C', 'q0, q1', 'unknown'):
            self.assertIsNotNone(re.search(props['left_wires']['pattern'], good), good)

    def test_runnable_cases_match_their_expectations(self):
        cases = json.loads((PACKAGE / 'test-case.json').read_text('utf-8'))['cases']
        self.assertEqual(len(cases), len(CASE_ARGUMENTS))
        self.assertIn(cases[0]['prompt'], (PACKAGE / 'README.md').read_text('utf-8'))
        results = []
        for case, (action, values) in zip(cases, CASE_ARGUMENTS):
            for key, value in values.items():
                if key.endswith('terms_text'):
                    self.assertIn(value, case['prompt'])  # verbatim from the prompt, no conversion
            response = dispatch(render(action, values))
            self.assertEqual(response['status'], 'completed', response)
            results.append(response)
        first = results[0]['result']['comparison']
        self.assertEqual((first['verdict'], first['difference_count']), ('different', 2))
        self.assertEqual([(d['pauli'], d['kind'], d['left_coefficient'], d['right_coefficient'])
                          for d in first['differences']],
                         [('III', 'missing_on_right', -0.5, 0.0), ('ZZI', 'sign_flipped', -0.12, 0.12)])
        self.assertEqual(results[0]['result']['trace'], -4.0)
        self.assertEqual(results[0]['provenance']['term_source']['terms_parsed'], 5)
        self.assertEqual(results[1]['result']['comparison']['verdict'], 'equal')
        third = results[2]['result']
        self.assertEqual((third['dimension'], third['trace'], third['hermitian_residual']), (4, -2.0, 0.0))

    def test_unit_is_shared_and_unknown_order_is_underdetermined(self):
        request = render('compare', dict(CASE_ARGUMENTS[1][1], right_wires='unknown'))
        self.assertEqual(request['compare']['energy_unit'], request['energy_unit'])
        self.assertEqual(dispatch(request)['result']['comparison']['verdict'], 'underdetermined')