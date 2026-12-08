from pathlib import Path

import pytest

from catalog_validation.tool_builds import check_tool_builds

TOOL = 'agents/example/tools/worker/'
GOOD = 'FROM python:3.12-slim\nRUN pip install --no-cache-dir ase==3.23.0\nCOPY run.py /app/run.py\n'
# The exact gate found in 23 catalog GPU tools.
SCAFFOLD = ("# Source-only MACE scaffold. No image has been built.\nFROM nvidia/cuda:12.2.2-cudnn8-devel-ubuntu22.04\n"
            "RUN printf '%s\\n' 'Scaffold only: dependencies are not provisioned.' >&2; exit 1\n"
            "# Install a pinned, compatible MACE runtime here.\n")


def make(root: Path, name='worker', dockerfile=GOOD):
    folder = root / TOOL
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'tool.yaml').write_text(f'name: {name}\nversion: 1.0.0\n', encoding='utf-8')
    if dockerfile is not None:
        (folder / 'Dockerfile').write_text(dockerfile, encoding='utf-8')


def ids(root):
    return sorted(f.rule_id for f in check_tool_builds(root, [TOOL + 'tool.yaml']))


def test_buildable_tool_passes(tmp_path):
    make(tmp_path)
    assert ids(tmp_path) == []


def test_scaffold_dockerfile_blocks(tmp_path):
    make(tmp_path, dockerfile=SCAFFOLD)
    assert ids(tmp_path) == ['DOC-108']


@pytest.mark.parametrize('line', ["RUN echo not ready; exit 1", "RUN apt-get update && echo stop ; exit 1   ",
                                  "RUN exit 1", "run exit 1;", "RUN echo stop && exit 1",
                                  "RUN apt-get update \\\n    && echo stop \\\n    && exit 1"],
                         ids=['semicolon', 'chain-semicolon', 'bare', 'lowercase', 'and', 'continued'])
def test_unconditional_exit_blocks(tmp_path, line):
    make(tmp_path, dockerfile=GOOD + line + '\n')
    assert ids(tmp_path) == ['DOC-108']


def test_conditional_exit_is_allowed(tmp_path):
    # Probes that fail only when a dependency is missing are legitimate build checks.
    make(tmp_path, dockerfile=GOOD + 'RUN command -v python3 >/dev/null || { echo missing; exit 1; }\n'
                                     'RUN test -f /app/run.py || exit 1\n'
                                     'RUN openroad -version \\\n    || exit 1\n'
                                     'CMD iverilog -V >/dev/null 2>&1 || exit 1\n')
    assert ids(tmp_path) == []


def test_missing_dockerfile_blocks(tmp_path):
    make(tmp_path, dockerfile=None)
    assert ids(tmp_path) == ['DOC-108']


def test_tool_name_over_azure_limit_blocks(tmp_path):
    make(tmp_path, name='physical-integrity-checker')  # 26 characters, rejected by Azure
    assert ids(tmp_path) == ['DOC-107']


def test_unchanged_or_non_tool_paths_ignored(tmp_path):
    make(tmp_path, dockerfile=SCAFFOLD)
    assert check_tool_builds(tmp_path, ['agents/example/README.md', 'agents/example/agent.yaml',
                                        'agents/tmp/tools/worker/Dockerfile', 'skills/x/tools/y/Dockerfile']) == []
