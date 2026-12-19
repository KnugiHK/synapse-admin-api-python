# Synapse Admin API Python

[![Latest on PyPI](https://img.shields.io/pypi/v/matrix-synapse-admin?label=PyPI)](https://pypi.org/project/matrix-synapse-admin/)
[![License MIT](https://img.shields.io/pypi/l/matrix-synapse-admin)](https://github.com/KnugiHK/synapse-admin-api-python/blob/main/LICENSE)
[![Python](https://img.shields.io/pypi/pyversions/matrix-synapse-admin)](https://pypi.org/project/matrix-synapse-admin/)

A lightweight Python wrapper for the [Matrix Synapse Admin API](https://element-hq.github.io/synapse/latest/usage/administration/admin_api/).

!!! note "Synapse compatibility"
    Targets **Synapse 1.167.1** (Python 3.7+, powered by `httpx`).

---

## Install

```bash
pip install matrix-synapse-admin
```

---

## Quickstart

### Explicit credentials (recommended for scripts & services)

```python
from synapse_admin import User

user = User("example.com", 443, "syt_admin_token", "https://")
users = user.lists(limit=10)

for u in users:
    print(u["name"])
print(f"Total: {users.total}, next_token: {users.next}")
```

All handlers support context managers (`with User(...) as user:`). `Mgt` is exported as a shorthand alias for `Management`.

### Interactive config (`api.cfg`)

Call any handler with no arguments to load or interactively create `~/api.cfg` (or `%APPDATA%\Synapse-Admin-API\api.cfg` on Windows):

```python
from synapse_admin import User

user = User()
print(user.lists().total)
```

---

## Core Concepts

### IDs & Shorthand

You don't have to type full Matrix IDs for local resources — remote IDs are preserved untouched.

| Input | Normalized |
|---|---|
| `"alice"` | `"@alice:example.com"` |
| `"@bob:remote.org"` | `"@bob:remote.org"` |
| `"abc123"` | `"!abc123:example.com"` |
| `"#lobby:remote.org"` | `"#lobby:remote.org"` (on `<room_id_or_alias>` endpoints) |

### Pagination (`Contents`)

List endpoints return a `Contents` object — a normal Python `list` with `.total` and `.next`:

```python
offset = 0
while True:
    page = user.lists(offset=offset, limit=100)
    handle(page)
    if page.next is None:
        break
    offset = page.next
```

### Error Handling

By default, non-200 responses raise `SynapseException` (with `.code` and `.msg`). Pass `suppress_exception=True` to receive `(False, error_dict)` instead:

```python
from synapse_admin import User
from synapse_admin.base import SynapseException

# Default: raise SynapseException
user = User("example.com", 443, "token", "https://")
try:
    user.query("nobody")
except SynapseException as err:
    print(err.code, err.msg)

# Suppressed: return (False, data)
quiet = User("example.com", 443, "token", "https://", suppress_exception=True)
result = quiet.query("nobody")
# (False, {"errcode": "M_NOT_FOUND", "error": "User not found"})
```

---

## Modules at a Glance

| Module | What it covers |
|---|---|
| [Users](User/index.md) | Accounts (v2/v3), creation, suspension, redaction, sessions, rate limits, devices, registration tokens |
| [Rooms](Room/index.md) | Listing, state, messages, timestamps, space hierarchy, creation, blocking, deletion, forward extremities |
| [Media](Media/index.md) | Stats, largest rooms, lookup, quarantine & changes, protection, local deletion, remote purge |
| [Management](Management/index.md) | Server version, notices, experimental announcements, event reports, history purge, background updates, scheduled tasks, experimental features, federation |
| [Client & Helpers](Client/index.md) | `ClientAPI` (Matrix Client/Media v3 helpers), `Admin` config/validation helpers, `Contents`, `Utility`, `SynapseException` |
