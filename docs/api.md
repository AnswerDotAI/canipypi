---
title: Python API
description: Check PyPI project name availability and manage uploaded releases from Python
module: canipypi.core
---

`canipypi` checks candidate names against PyPI's public naming rules and provides helpers for inspecting and deleting uploaded releases.

Release-management helpers live in the `canipypi.manage` submodule and are not re-exported from `canipypi`:

```python
from canipypi.manage import delete_release, prune_releases, release_sizes
```

## Checking project names

`check_name` validates syntax, checks against Python standard-library module names, and compares against registered PyPI names using both PEP 503 normalization and Warehouse's confusable-character normalization. `pypi_names` caches the downloaded index for the lifetime of the process.

```python
projects = pypi_names()
result = check_name('unicodemath', projects)
result.available
```

{{< doc check_name >}}

{{< doc NameCheck >}}

{{< doc pypi_names >}}

{{< doc ultranormalize >}}

## Release management

`release_sizes` reads uploaded byte totals per release from PyPI's public JSON API. `delete_release` and `prune_releases` operate through a `fastcdp` `Page` attached to a signed-in PyPI browser tab so cookies and CSRF tokens stay in the browser. Deletion is permanent and deleted filenames cannot be re-uploaded.

```python
sizes = release_sizes('my-project')
await delete_release(page, 'my-project', '0.1.0')
await prune_releases(page, 'my-project', keep=5)
```

{{< doc canipypi.manage.release_sizes >}}

{{< doc canipypi.manage.delete_release >}}

{{< doc canipypi.manage.prune_releases >}}
