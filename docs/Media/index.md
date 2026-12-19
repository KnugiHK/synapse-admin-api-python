# Media

Query media stats, quarantine content, and delete local or remote media via `synapse_admin.Media`.

```python
from synapse_admin import Media

media = Media("example.com", 443, "syt_admin_token", "https://")
```

**Aliases:** `list` / `lists` → `list_media`, `protect` → `protect_media`, `unprotect` → `unprotect_media`, `delete` → `delete_media`, `database_rooms` → `largest_rooms`.

---

## Usage & Database Statistics

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `statistics(_from=None, limit=None, orderby=None, from_ts=None, until_ts=None, search=None, forward=True, _dir=None)` | `GET /v1/statistics/users/media` | `Contents` | Default direction is `"f"`; `_dir` overrides `forward` |
| `largest_rooms()` | `GET /v1/statistics/database/rooms` | `list` | Top 10 rooms by estimated DB size |

Valid `Media.order` values: `user_id`, `displayname`, `media_length`, `media_count`.

!!! note "PostgreSQL only"
    `largest_rooms()` uses PostgreSQL planner statistics and returns an error on SQLite.

```python
top_users = media.statistics(orderby="media_length", _dir="b", limit=10)
biggest = media.largest_rooms()
```

---

## Query & List Media

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `query_media(server_name, mediaid)` | `GET /v1/media/<server_name>/<media_id>` | `dict` | Accepts a bare ID or `mxc://` URI; returns `media_info` |
| `list_media(roomid)` | `GET /v1/room/<room_id>/media` | `ListOfMedia(local, remote)` | Only covers unencrypted events |

```python
info = media.query_media("remote.org", "mxc://remote.org/abc123")
room_media = media.list_media("!abc:example.com")
print(room_media.local, room_media.remote)
```

---

## Quarantine & Protection

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `quarantine_id(mediaid, server_name=None)` | `POST /v1/media/quarantine/<server>/<id>` | `bool` | Defaults to local server name |
| `quarantine_room(roomid)` | `POST /v1/room/<room_id>/media/quarantine` | `int` | Number quarantined |
| `quarantine_user(userid)` | `POST /v1/user/<user_id>/media/quarantine` | `int` | Local user media only |
| `quarantine_remove(mediaid, server_name=None)` | `POST /v1/media/unquarantine/<server>/<id>` | `bool` | Defaults to local server name |
| `quarantine_changes(_from=0)` | `GET /v1/media/quarantine_changes` | `dict` | Max 100 records per page (`next_batch`, `changes`) |
| `protect_media(mediaid)` | `POST /v1/media/protect/<media_id>` | `bool` | Protects local media from quarantine |
| `unprotect_media(mediaid)` | `POST /v1/media/unprotect/<media_id>` | `bool` | Removes protection |

```python
media.quarantine_id("mxc://example.com/bad123")
page = media.quarantine_changes(_from=0)
next_page = media.quarantine_changes(_from=page["next_batch"])
```

---

## Delete Local & Purge Remote Media

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `delete_media(mediaid=None, *, timestamp=None, size_gt=None, keep_profiles=None, server_name=None, remote=False)` | Helper | `bool \| list \| Contents \| int` | Routes to single/bulk local delete, conditional delete, or remote purge |
| `delete_local_media(mediaid, server_name=None)` | `DELETE /v1/media/<server>/<id>` | `bool` | Deletes one local media item |
| `delete_local_media_by_condition(timestamp=None, size_gt=0, keep_profiles=True, server_name=None)` | `POST /v1/media/delete` | `Contents` | Always sends `keep_profiles` explicitly; resolves `timestamp=None` at call time |
| `delete_media_by_user(userid, limit=100, _from=0, order_by=None, _dir=None)` | `DELETE /v1/users/<user_id>/media` | `Contents` | Validated against `USER_MEDIA_ORDER`; omits `dir` when `None` (newest-first) |
| `purge_remote_media(timestamp=None)` | `POST /v1/purge_media_cache` | `int` | Resolves `timestamp=None` at call time; returns deleted count |

```python
from synapse_admin.base import Utility

cutoff = Utility.get_current_time(offset=-30 * 24 * 3600 * 1000)

# Delete unused local files > 5 MB older than 30 days (including profile avatars)
deleted = media.delete_local_media_by_condition(cutoff, size_gt=5_000_000, keep_profiles=False)

# Purge remote cache older than 30 days
count = media.purge_remote_media(cutoff)
```
