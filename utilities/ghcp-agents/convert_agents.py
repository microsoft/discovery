"""Convert every Discovery (Foundry) agent in agents/ into a GitHub Copilot agent file.

Writes agents/<slug>/<slug>.agent.md alongside each catalog agent.yaml. This is the catalog copy,
not an installed custom agent. For local use, stage the chosen companion in the consuming project's
.github/agents/ and render with the project root if the tool build contexts have moved.
Uses the same format as the add-example-agents skill's Local mode:
  - frontmatter: name, description (first paragraph, one line), argument-hint, user-invocable
  - body: a container bootstrap preamble for agents with tools (Podman first, Docker fallback, local only),
    then agent.yaml#instructions verbatim (Discovery agents are tuned against that exact text)
  - no `tools:` key (Discovery tool IDs do not map to Copilot tool names)

usage:
  python utilities/ghcp-agents/convert_agents.py            write/refresh all files
  python utilities/ghcp-agents/convert_agents.py --check    exit 1 if any file is missing or out of date
  python utilities/ghcp-agents/convert_agents.py mace opsin only these agents
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / 'agents'

def project_path(root, path):
    root = root.absolute()
    path = path.absolute()
    if not path.is_relative_to(root) or path.resolve() != root.resolve() / path.relative_to(root) or '..' in path.relative_to(root).parts:
        raise ValueError(f'Unsafe project path: {path}')
    return path


def stage(root, path, data, created):
    path = project_path(root, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('xb') as f:
            created.append(str(path))
            f.write(data)
    except FileExistsError:
        if not path.is_file() or path.read_bytes() != data:
            raise FileExistsError(f'Refusing to replace existing {path}; use a fresh project or reconcile it manually.')


def local_images(folder):
    return [(p.parent.name.lower(), p.parent) for p in sorted(folder.glob('tools/*/Dockerfile'))]


def needs_connector(folder):
    spec = yaml.safe_load((folder / 'agent.yaml').read_bytes()) or {}
    return (folder / 'mcp').exists() or any(isinstance(t, dict) and str(t.get('type', '')).lower() == 'mcp' for t in spec.get('tools') or [])

PREAMBLE = """# Container image bootstrap

This agent runs its tools in local containers. **Before invoking a tool, check that its image exists and build it
only if it is missing.** Builds are expensive; do not rebuild an image that is already present.

| Image tag | Build context |
|---|---|
{rows}

For each image, Podman first, then Docker:

1. Podman: `podman image inspect <tag>`. Exit code 0 means the image exists; skip the build. If it is missing and
   `podman info` succeeds, run `podman build -t <tag> <build-context>`.
2. If Podman is unavailable or fails, use Docker the same way (`docker image inspect`, `docker info`, `docker build`).
3. If neither is available, stop and say that Podman or Docker must be installed before container tools can run.
4. Never push images or touch a registry. This bootstrap is local only.

Do this only when a tool is about to be invoked, not on every turn.

---

"""


def quote(value):
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def render(folder, root=None):
    root = root or ROOT  # the repo root the build-context paths are written relative to
    source = (folder / 'agent.yaml').read_text('utf-8')
    spec = yaml.safe_load(source) or {}
    name = str(spec.get('name') or folder.name)
    rows = []
    for tag, context in local_images(folder):
        rows.append(f'| `{tag}:latest` | `{context.relative_to(root).as_posix()}` |')
    desc = next((line.strip() for line in str(spec.get('description') or '').splitlines() if line.strip()), f'Discovery agent: {folder.name}')
    block = re.search(r'^description:[ \t]*[>|][-+]?[ \t]*\n(?:[ \t]*\n)*[ \t]+([^\n]+)', source, re.M)
    if block:
        desc = block[1].strip()
    plain = re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', name) and yaml.safe_load(name) == name
    front = ['---', f'name: {name if plain else quote(name)}', f'description: {quote(desc)}',
             f'argument-hint: {quote(f"Query or input for the {name} agent")}', 'user-invocable: true', '---']
    instructions = str(spec.get('instructions') or '(No instructions defined in agent.yaml.)')
    body = (PREAMBLE.format(rows='\n'.join(rows)) if rows else '') + instructions + ('' if instructions.endswith('\n') else '\n')
    return name, '\n'.join(front) + '\n\n' + body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('agents', nargs='*')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    folders = [f for f in sorted(AGENTS.iterdir()) if (f / 'agent.yaml').is_file() and (not a.agents or f.name in a.agents)]
    stale, names = [], {}
    for folder in folders:
        name, text = render(folder)
        if name in names:
            sys.exit(f'two agents share the name {name}: {names[name]} and {folder.name}')
        names[name] = folder.name
        path = folder / f'{folder.name}.agent.md'
        if path.is_file() and path.read_text('utf-8') == text:
            continue
        stale.append(path.relative_to(ROOT).as_posix())
        if not a.check:
            # Only the catalog CLI refreshes its derived outputs. Project staging
            # retains its create-only ownership contract.
            dest = project_path(ROOT, path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(text.encode('utf-8'))
    if a.check:
        if stale:
            print('Out of date (run convert_agents.py):\n  ' + '\n  '.join(stale))
            sys.exit(1)
        print(f'All {len(folders)} Copilot agent files are up to date.')
    else:
        print(f'{len(folders)} agents, {len(stale)} file(s) written.')


if __name__ == '__main__':
    main()
