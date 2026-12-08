import json
from pathlib import Path
import re

import pytest

from catalog_validation.agent_cases import CASE, LIMIT, check_agent_cases


AGENT = 'agents/example/'


@pytest.fixture
def folder(tmp_path):
    result = tmp_path / AGENT
    result.mkdir(parents=True)
    return result


@pytest.mark.parametrize('change', ['agent.yaml', 'tools/x/Dockerfile', 'tools/x/tool.yaml', CASE])
def test_missing_case_blocks(tmp_path, folder, change):
    findings = check_agent_cases(tmp_path, [AGENT + change, AGENT + change])
    assert [(f.rule_id, f.file) for f in findings] == [('DOC-106', AGENT + CASE)]


def test_only_material_changes(tmp_path, folder):
    assert not check_agent_cases(tmp_path, [AGENT + 'README.md', AGENT + 'metadata.yaml',
        AGENT + 'tools/x/README.md', 'agents/tmp/agent.yaml', 'agents/removed/agent.yaml',
        'agents/../agent.yaml', 'skills/example/agent.yaml'])


def test_documented_example_is_valid(tmp_path, folder):
    guide = Path(__file__).resolve().parents[2] / 'docs/authoring-guides/agent-authoring-guide.md'
    section = guide.read_text(encoding='utf-8').split('### Required runnable case', 1)[1]
    sample = re.search(r'```json\n(.*?)\n```', section, re.S).group(1)
    (folder / CASE).write_text(sample, encoding='utf-8')
    assert not check_agent_cases(tmp_path, [r'agents\example\agent.yaml'])


@pytest.mark.parametrize('raw', [b'\xff', b'{', b'[]', b'{}', b' ' * (LIMIT + 1),
    b'[' * 4000 + b']' * 4000,
    json.dumps(dict(inputs='synthetic', prompt='private-marker', expected='ok', evidence=' ')).encode(),
    json.dumps(dict(inputs=[], prompt='private-marker', expected='ok', evidence='trace')).encode()],
    ids=['encoding', 'syntax', 'array', 'missing-fields', 'oversize', 'nesting', 'blank', 'wrong-type'])
def test_invalid_content_blocks_without_echo(tmp_path, folder, raw):
    (folder / CASE).write_bytes(raw)
    findings = check_agent_cases(tmp_path, [AGENT + CASE])
    assert len(findings) == 1 and 'private-marker' not in findings[0].message


def test_link_rejected_before_open(tmp_path, folder, monkeypatch):
    import stat
    from catalog_validation import agent_cases
    original = agent_cases._plain_mode
    monkeypatch.setattr(agent_cases, '_plain_mode', lambda p: stat.S_IFLNK if p == folder else original(p))
    monkeypatch.setattr(Path, 'open', lambda *a: pytest.fail('followed a linked agent directory'))
    assert check_agent_cases(tmp_path, [AGENT + CASE])[0].rule_id == 'DOC-106'