"""Validate a submission's case as data; never resolve fixture references."""

import json
from pathlib import Path
import re
import stat

from .findings import Failure


CASE = 'test-case.json'
LIMIT = 64 * 1024
FIELDS = ('inputs', 'prompt', 'expected', 'evidence')


def _plain_mode(path: Path) -> int:
    info = path.lstat()
    if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return 0
    return info.st_mode


def check_agent_cases(repo: Path, changed_files: list[str]) -> list[Failure]:
    agents = set()
    for path in changed_files:
        parts = path.replace('\\', '/').split('/')
        if (len(parts) < 3 or parts[0] != 'agents' or parts[1] == 'tmp'
                or not re.fullmatch(r'[a-z0-9-]+', parts[1])):
            continue
        if (parts[2:] in (['agent.yaml'], ['metadata.yaml'], [CASE]) or
                (parts[2] == 'tools' and not parts[-1].lower().endswith('.md'))):
            agents.add(parts[1])

    failures = []
    for name in sorted(agents):
        folder = repo / 'agents' / name
        path = folder / CASE
        try:
            try:
                if not stat.S_ISDIR(_plain_mode(folder.parent)):
                    raise ValueError
                mode = _plain_mode(folder)
            except FileNotFoundError:
                continue  # Whole-agent removal.
            if not stat.S_ISDIR(mode) or not stat.S_ISREG(_plain_mode(path)):
                raise ValueError
            with path.open('rb') as stream:
                raw = stream.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError
            case = json.loads(raw.decode('utf-8'))
            if not isinstance(case, dict) or not all(
                isinstance(case.get(key), str) and case[key].strip() for key in FIELDS
            ):
                raise ValueError
        except (OSError, ValueError, RecursionError):
            failures.append(Failure(
                'DOC-106', path.relative_to(repo).as_posix(),
                'Provide a regular UTF-8 test-case.json (max 64 KiB) with nonempty '
                'text fields: inputs, prompt, expected, evidence. See the agent authoring guide.',
            ))
    return failures