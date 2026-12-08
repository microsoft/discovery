"""Static deployability checks for changed agent tools; never builds or runs anything.

Catches the problems that stopped catalog agents from deploying:
  * a Dockerfile that is a placeholder (scaffold gate, unconditional `exit 1`,
    or install steps left as comments), so no runnable image can be built;
  * a tool folder with a tool.yaml but no Dockerfile;
  * a tool name that Azure Discovery rejects (must match ^[a-zA-Z0-9-]{3,24}$).
"""

from pathlib import Path
import re

import yaml

from .agent_cases import _plain_mode
from .findings import Failure

import stat

LIMIT = 256 * 1024
TOOL_NAME = re.compile(r'^[a-zA-Z0-9-]{3,24}$')
# Text that marks a Dockerfile as a template rather than a buildable recipe.
SCAFFOLD = re.compile(
    r'source-only\b.*\bscaffold|scaffold only|no image has been built|'
    r'install a pinned, compatible .* runtime here',
    re.IGNORECASE,
)
# A RUN step ending in `exit 1` always fails the build unless that exit is the
# fallback of `||` (a legitimate dependency probe). Braced fallbacks such as
# `|| { echo missing; exit 1; }` end with `}` and are therefore not matched.
FINAL_EXIT = re.compile(r'(?:^|(\|\||&&|;|\|))\s*exit\s+1\s*;?\s*$', re.IGNORECASE)


def _run_bodies(text: str):
    joined = re.sub(r'\\[ \t]*\r?\n', ' ', text)  # Dockerfile line continuations.
    for line in joined.splitlines():
        match = re.match(r'\s*RUN\s+(.*)$', line, re.IGNORECASE)
        if match:
            yield match.group(1).strip()


def _always_fails(text: str) -> bool:
    for body in _run_bodies(text):
        match = FINAL_EXIT.search(body)
        if match and match.group(1) != '||':
            return True
    return False


def _read(path: Path) -> str:
    if not stat.S_ISREG(_plain_mode(path)):
        raise ValueError
    with path.open('rb') as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError
    return raw.decode('utf-8')


def _changed_tools(repo: Path, changed_files: list[str]) -> set[Path]:
    tools = set()
    for path in changed_files:
        parts = path.replace('\\', '/').split('/')
        if (len(parts) >= 5 and parts[0] == 'agents' and parts[2] == 'tools'
                and parts[1] != 'tmp' and re.fullmatch(r'[a-z0-9-]+', parts[1])
                and re.fullmatch(r'[A-Za-z0-9._-]+', parts[3])):
            tools.add(repo / 'agents' / parts[1] / 'tools' / parts[3])
    return tools


def check_tool_builds(repo: Path, changed_files: list[str]) -> list[Failure]:
    failures = []
    for folder in sorted(_changed_tools(repo, changed_files)):
        try:
            if not stat.S_ISDIR(_plain_mode(folder)):
                continue
        except FileNotFoundError:
            continue  # Tool removed.
        rel = folder.relative_to(repo).as_posix()
        spec = folder / 'tool.yaml'
        if not spec.exists():
            continue  # Not a container tool definition.
        try:
            doc = yaml.safe_load(_read(spec)) or {}
            name = doc.get('name') if isinstance(doc, dict) else None
        except (OSError, ValueError, yaml.YAMLError):
            name = None
        if not isinstance(name, str) or not TOOL_NAME.fullmatch(name):
            failures.append(Failure(
                'DOC-107', rel + '/tool.yaml',
                'Tool name must be 3-24 letters, digits or hyphens (Azure Discovery limit); '
                'shorten the name in tool.yaml and the agent instructions that reference it.'))
        dockerfile = folder / 'Dockerfile'
        try:
            text = _read(dockerfile)
        except FileNotFoundError:
            failures.append(Failure(
                'DOC-108', rel + '/Dockerfile',
                'A container tool needs a Dockerfile that builds a working image from this folder.'))
            continue
        except (OSError, ValueError):
            failures.append(Failure('DOC-108', rel + '/Dockerfile',
                                    'Dockerfile must be a regular UTF-8 file of at most 256 KiB.'))
            continue
        if SCAFFOLD.search(text) or _always_fails(text):
            failures.append(Failure(
                'DOC-108', rel + '/Dockerfile',
                'Dockerfile is a placeholder (scaffold gate, unconditional exit 1, or install steps left '
                'as comments). Submit the Dockerfile that builds the image you tested.'))
    return failures
