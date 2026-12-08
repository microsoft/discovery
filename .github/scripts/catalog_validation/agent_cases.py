"""Validate a submission's case as data; never resolve fixture references."""

import json
from pathlib import Path
import re
import stat

from .findings import Failure


CASE = 'test-case.json'
INPUTS = 'test-inputs'
LIMIT = 64 * 1024
MAX_CASES = 20
FIELDS = ('inputs', 'prompt', 'expected', 'evidence')
FILE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
CASE_MESSAGE = ('Provide a regular UTF-8 test-case.json (max 64 KiB): one case, or {"cases": [...]} with '
                f'1-{MAX_CASES} cases. Each case needs nonempty text fields inputs, prompt, expected, evidence, '
                'and an optional "files" list of plain file names. See the agent authoring guide.')


class _Problem(ValueError):
    def __init__(self, file: str, message: str):
        super().__init__(message)
        self.file, self.message = file, message


def _plain_mode(path: Path) -> int:
    info = path.lstat()
    if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return 0
    return info.st_mode


def _words(text: str) -> str:
    return ' '.join(text.split()).casefold()


def _cases(doc) -> list[dict]:
    cases = doc.get('cases') if isinstance(doc, dict) and set(doc) == {'cases'} else [doc]
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise ValueError
    for case in cases:
        if not isinstance(case, dict) or not all(
                isinstance(case.get(key), str) and case[key].strip() for key in FIELDS):
            raise ValueError
        files = case.get('files', [])
        if not isinstance(files, list) or not all(
                isinstance(f, str) and FILE_NAME.fullmatch(f) and f.strip('.') for f in files):
            raise ValueError
    return cases


def _check(repo: Path, folder: Path, path: Path) -> None:
    rel = path.relative_to(repo).as_posix()
    try:
        if not stat.S_ISREG(_plain_mode(path)):
            raise ValueError
        with path.open('rb') as stream:
            raw = stream.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError
        cases = _cases(json.loads(raw.decode('utf-8')))
    except (OSError, ValueError, RecursionError):
        raise _Problem(rel, CASE_MESSAGE) from None

    # Every attachment a case needs ships with the agent, so any runner can upload it.
    store = folder / INPUTS
    for name in sorted({f for case in cases for f in case.get('files', [])}):
        try:
            ok = stat.S_ISDIR(_plain_mode(store)) and stat.S_ISREG(_plain_mode(store / name))
        except OSError:
            ok = False
        if not ok:
            raise _Problem(f'{rel[:-len(CASE)]}{INPUTS}/{name}',
                           f'A test case lists this file under "files"; add it as a regular file in '
                           f'{INPUTS}/ (small, redistributable fixtures only).')

    # The README Usage example and the runnable case must not drift apart.
    readme = folder / 'README.md'
    try:
        text = _words(readme.read_text(encoding='utf-8')) if stat.S_ISREG(_plain_mode(readme)) else ''
    except (OSError, ValueError):
        text = ''
    if not any(_words(case['prompt']) in text for case in cases):
        raise _Problem(readme.relative_to(repo).as_posix(),
                       'Include at least one test-case.json prompt, verbatim, as a usage example in README.md.')


def check_agent_cases(repo: Path, changed_files: list[str]) -> list[Failure]:
    agents = set()
    for path in changed_files:
        parts = path.replace('\\', '/').split('/')
        if (len(parts) < 3 or parts[0] != 'agents' or parts[1] == 'tmp'
                or not re.fullmatch(r'[a-z0-9-]+', parts[1])):
            continue
        if (parts[2:] in (['agent.yaml'], ['metadata.yaml'], [CASE]) or parts[2] == INPUTS or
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
            if not stat.S_ISDIR(mode):
                raise ValueError
            _check(repo, folder, path)
        except _Problem as problem:
            failures.append(Failure('DOC-106', problem.file, problem.message))
        except (OSError, ValueError, RecursionError):
            failures.append(Failure('DOC-106', path.relative_to(repo).as_posix(), CASE_MESSAGE))
    return failures