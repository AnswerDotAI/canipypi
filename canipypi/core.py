"""Check candidate PyPI project names against PyPI's public naming rules.

`check_name` validates syntax, checks against Python standard-library module names across Python versions, and compares against registered PyPI names using PEP 503 normalization and Warehouse's confusable-character normalization (`ultranormalize`). `pypi_names` caches the downloaded PyPI Simple index for the lifetime of the process.

```{python}
res = check_name('unicodemath', ['numpy', 'scipy'])
assert res.available
assert not check_name('my_pkg', ['my-pkg']).available
```

Network calls in `pypi_names` raise `httpx.HTTPError` on request failures.
"""
# - order: 1
# - title: Checking project names

from __future__ import annotations

import argparse
from dataclasses import dataclass
from functools import cache
from itertools import chain

import httpx, stdlib_list
from packaging.utils import InvalidName, canonicalize_name

__all__ = ['check_name', 'NameCheck', 'pypi_names', 'ultranormalize', 'main']

_SIMPLE_URL = 'https://pypi.org/simple/'
_SIMPLE_ACCEPT = 'application/vnd.pypi.simple.v1+json'
_ULTRA_TRANS = str.maketrans({'.': None, '_': None, '-': None, 'i': '1', 'l': '1', 'o': '0'})


def _namespace_stdlib_list(module_list):
    for module_name in module_list:
        parts = module_name.split(".")
        for i, _ in enumerate(parts): yield ".".join(parts[: i + 1])


_STDLIB_NAMES = {
    canonicalize_name(s.rstrip("-_.").lstrip("-_."))
    for s in chain.from_iterable(
        _namespace_stdlib_list(stdlib_list.stdlib_list(version))
        for version in stdlib_list.short_versions
    )
}


def check_name(
    name: str,                         # Candidate PyPI project name
    projects: list[str] | None = None, # Existing project names to check against (defaults to live `pypi_names()`)
) -> NameCheck:                        # Result with `available`, `reason`, and any `conflict`
    """Check a project name against the public rules enforced by PyPI.

    Validates PEP 508 syntax, rejects standard-library module names, then checks for exact PEP 503 matches (`reason='existing'`) and confusable `ultranormalize` matches (`reason='similar'`).
    """
    try: normalized = canonicalize_name(name, validate=True)
    except InvalidName: return NameCheck(name, 'invalid')

    if normalized in _STDLIB_NAMES: return NameCheck(name, 'stdlib')
    if projects is None: projects = pypi_names()

    similar = None
    ultranormalized = ultranormalize(name)
    for project in projects:
        if canonicalize_name(project) == normalized: return NameCheck(name, 'existing', project)
        if similar is None and ultranormalize(project) == ultranormalized: similar = project
    if similar is not None: return NameCheck(name, 'similar', similar)
    return NameCheck(name)


@dataclass(frozen=True)
class NameCheck:
    "Outcome of checking a candidate PyPI project name."
    name: str                   # Candidate project name as passed in
    reason: str | None = None   # Rejection reason (`'invalid'`, `'stdlib'`, `'existing'`, `'similar'`), or `None` when available
    conflict: str | None = None # Conflicting registered project name when `reason` is `'existing'` or `'similar'`

    @property
    def available(self) -> bool:
        "Return `True` when `name` passed all checks."
        return self.reason is None


@cache
def pypi_names() -> list[str]: # Registered project names from the PyPI Simple JSON index
    "Return all registered project names from PyPI (cached for the lifetime of the process)."
    response = httpx.get(_SIMPLE_URL, headers={'Accept': _SIMPLE_ACCEPT}, follow_redirects=True, timeout=30)
    response.raise_for_status()
    return [project['name'] for project in response.json()['projects']]


def ultranormalize(
    name: str, # Project name to normalize
) -> str:      # Lowercased name with separators removed and `i`/`l` -> `1`, `o` -> `0`
    "Apply Warehouse's extra normalization for confusable project names."
    return name.lower().translate(_ULTRA_TRANS)


def _message(result):
    if result.available: return f'{result.name}: appears available'
    if result.reason == 'invalid': return f'{result.name}: invalid project name'
    if result.reason == 'stdlib': return f'{result.name}: conflicts with a Python standard-library module'
    return f'{result.name}: {"conflicts with" if result.reason == "existing" else "is too similar to"} existing project {result.conflict!r}'


def main(argv=None):
    parser = argparse.ArgumentParser(description='Check whether PyPI will accept a project name.')
    parser.add_argument('names', nargs='+', metavar='name')
    args = parser.parse_args(argv)
    ok = True
    for name in args.names:
        try: result = check_name(name)
        except httpx.HTTPError as error: parser.exit(2, f'canipypi: PyPI request failed: {error}\n')
        print(_message(result))
        ok = ok and result.available
    return int(not ok)
