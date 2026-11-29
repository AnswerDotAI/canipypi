"""Inspect uploaded PyPI release sizes and permanently delete older releases through a signed-in browser tab.

`canipypi.manage` is not re-exported from `canipypi`; import helpers from it directly. `release_sizes` reads uploaded byte totals per release from PyPI's public JSON API. `delete_release` and `prune_releases` operate through a `fastcdp` `Page` attached to a signed-in `https://pypi.org` tab so session cookies and CSRF tokens stay in the browser. Deletion is permanent and deleted filenames cannot be re-uploaded.

```python
from canipypi.manage import delete_release, prune_releases, release_sizes

sizes = release_sizes('my-project')
await delete_release(page, 'my-project', '0.1.0')
await prune_releases(page, 'my-project', keep=5)
```

Functions raise `InvalidName` for invalid project names, `httpx.HTTPStatusError` when the PyPI JSON request fails, `ValueError` when `keep < 1`, and JavaScript evaluation errors if the browser tab is not signed into `https://pypi.org`.
"""
# - order: 2
# - title: Release management

import json

import httpx
from packaging.utils import canonicalize_name
from packaging.version import Version

__all__ = ['release_sizes', 'delete_release', 'prune_releases']


def release_sizes(
    project: str,    # PyPI project name
) -> dict[str, int]: # Mapping of `{version: total_uploaded_bytes}`
    "Return total uploaded bytes per release from PyPI's public JSON API."
    project = canonicalize_name(project, validate=True)
    response = httpx.get(f'https://pypi.org/pypi/{project}/json')
    response.raise_for_status()
    return {version: sum(f['size'] for f in files) for version, files in response.json()['releases'].items()}

_MANAGE_RELEASES = r'''async ({project, version}) => {
    if (location.origin !== 'https://pypi.org') throw new Error('Use a browser tab logged into https://pypi.org');
    const listing = `/manage/project/${encodeURIComponent(project)}/releases/`;
    const target = `/manage/project/${encodeURIComponent(project)}/release/${encodeURIComponent(version)}/`;
    const parse = html => new DOMParser().parseFromString(html, 'text/html');
    const forms = doc => [...doc.forms].filter(f => f.elements.namedItem('confirm_delete_version'));
    const find = doc => forms(doc).find(f => f.getAttribute('action') === target);
    const initial = await fetch(listing);
    if (!initial.ok || new URL(initial.url).pathname !== listing)
        throw new Error(`Cannot read ${project} releases: HTTP ${initial.status}; check your PyPI login`);
    const doc = parse(await initial.text());
    if (version === null) return forms(doc).map(f => decodeURIComponent(f.getAttribute('action').split('/').at(-2)));
    const form = find(doc);
    if (!form) throw new Error(`No delete form for ${project} ${version}; check the release and your PyPI login`);
    for (const input of form.querySelectorAll('input[type="checkbox"]')) input.checked = true;
    form.elements.namedItem('confirm_delete_version').value = version;
    const response = await fetch(target, {method:'POST', body:new URLSearchParams(new FormData(form))});
    const remaining = parse(await response.text());
    if (!response.ok || new URL(response.url).pathname !== listing || find(remaining))
        throw new Error(`Deletion failed for ${project} ${version}: HTTP ${response.status}; check your PyPI login`);
    return version;
}'''


async def _manage_releases(page, project, version=None):
    args = json.dumps({'project': canonicalize_name(project, validate=True), 'version': version})
    return await page.eval(f'({_MANAGE_RELEASES})({args})')


async def delete_release(
    page,         # Signed-in `fastcdp` `Page` open on `https://pypi.org`
    project: str, # PyPI project name
    version: str, # Exact release version to permanently delete
) -> str:         # Deleted version string
    "Permanently delete one release from PyPI and verify its removal."
    return await _manage_releases(page, project, version)


async def prune_releases(
    page,          # Signed-in `fastcdp` `Page` open on `https://pypi.org`
    project: str,  # PyPI project name
    keep: int = 5, # Number of newest PEP 440 releases to retain (must be at least 1)
) -> list[str]:    # Deleted version strings in ascending version order
    "Permanently delete older releases from PyPI's management list, retaining the newest `keep` versions."
    if keep < 1: raise ValueError('keep must be at least 1')
    versions = sorted(await _manage_releases(page, project), key=Version)
    return [await delete_release(page, project, version) for version in versions[:-keep]]
