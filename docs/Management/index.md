# Management

Server operations, notices, announcements, reports, background jobs, experimental features, and federation via `synapse_admin.Management` (alias: `Mgt`).

```python
from synapse_admin import Management

mgt = Management("example.com", 443, "syt_admin_token", "https://")
```

**Aliases:** `Mgt` → `Management`, `event_report` → `specific_event_report`.

---

## Server Version & Events

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `version()` | `GET /v1/server_version` | `SynapseVersion(server_version)` | Also exposes `.server` property alias |
| `fetch_event(event_id)` | `GET /v1/fetch_event/<event_id>` | `dict` | Fetches an event regardless of room membership |

```python
print(mgt.version().server_version)
event = mgt.fetch_event("$event_id:example.com")
```

---

## Server Notices

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `announce(userid, announcement=None, attachment=None, *, event_type=None, state_key=None, txn_id=None)` | `POST` / `PUT /v1/send_server_notice[/<txnId>]` | `str \| list \| dict` | `userid=True` broadcasts to all local users; `txn_id` enables idempotent `PUT` |
| `_announce(userid, announcement, data=None, *, event_type=None, state_key=None, txn_id=None)` | `POST` / `PUT /v1/send_server_notice[/<txnId>]` | `str` | Low-level single-user notice |
| `announce_all(announcement, data=None, *, event_type=None, state_key=None)` | `POST /v1/send_server_notice` | `dict` | `{user_id: event_id}` |

!!! note "Constraints"
    - `userid=False` or `""` raises `ValueError`.
    - `txn_id` cannot be combined with sending both `announcement` and `attachment` in one `announce()` call.

```python
# Idempotent text notice
mgt.announce("alice", "Maintenance at 02:00 UTC", txn_id="maint-2026-12")

# Custom event type / state event
mgt.announce("alice", "Notice", event_type="m.room.message", state_key="")

# File attachment
mgt.announce("alice", "See attached", attachment="/path/to/report.pdf")
```

---

## Server Announcements (Experimental)

Manage announcement rooms configured under `experimental_features.server_announcements.rooms`.

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `server_announcements()` | `GET /v1/server_announcements` | `dict` | Contains `management_user_id` and `rooms` |
| `server_announcement(config_id)` | `GET /v1/server_announcements/<id>` | `dict` | Single room entry |
| `send_server_announcement(config_id, content, event_type=None)` | `POST /v1/server_announcements/<id>/send` | `dict` | Returns `event_id`, `room_id`; no state events |
| `send_server_announcement_txn(config_id, txn_id, content, event_type=None)` | `PUT /v1/server_announcements/<id>/send/<txnId>` | `dict` | Idempotent send |

```python
mgt.send_server_announcement_txn(
    "general",
    "maint-001",
    {"msgtype": "m.text", "body": "Restarting in 10 minutes."},
)
```

---

## Event Reports

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `event_reports(limit=100, _from=0, recent_first=True, userid=None, roomid=None, event_sender_user_id=None)` | `GET /v1/event_reports` | `Contents` | Returns empty `Contents([], 0)` when no reports match |
| `specific_event_report(reportid)` | `GET /v1/event_reports/<report_id>` | `dict` | Full report details including `event_json` |
| `delete_event_report(reportid)` | `DELETE /v1/event_reports/<report_id>` | `bool` | Deletes report |

---

## Purge Room History

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `purge_history(roomid, event_id_ts, include_local_event=False)` | `POST /v1/purge_history/<room_id>` | `str` | `event_id_ts` accepts an event ID (`str`) or ms timestamp (`int`); returns `purge_id` |
| `purge_history_status(purge_id)` | `GET /v1/purge_history_status/<purge_id>` | `str` | `"active"`, `"complete"`, or `"failed"` |

---

## Background Updates & Scheduled Tasks

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `background_updates_get()` | `GET /v1/background_updates/status` | `Tuple[bool, dict]` | `(enabled, current_updates)` |
| `background_updates_enabled()` | `GET /v1/background_updates/enabled` | `bool` | Enabled state only |
| `background_updates_set(enabled)` | `POST /v1/background_updates/enabled` | `bool` | Pause (`False`) or resume (`True`) |
| `background_updates_run(job_name, old_key=None, before_ts=None)` | `POST /v1/background_updates/start_job` | `dict` | `job_name`: `populate_stats_process_rooms`, `regenerate_directory`, or `event_resign` |
| `scheduled_tasks(action_name=None, resource_id=None, status=None, max_timestamp=None)` | `GET /v1/scheduled_tasks` | `list` | `action_name` and `status` are repeatable (`str` or `list`) |

Valid `status` values for `scheduled_tasks()`: `scheduled`, `active`, `complete`, `cancelled`, `failed`.

```python
mgt.background_updates_run("event_resign", old_key="ed25519:old base64pubkey", before_ts=1700000000000)
tasks = mgt.scheduled_tasks(status=["scheduled", "active"])
```

---

## Experimental Features

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `experimental_features_get(userid)` | `GET /v1/experimental_features/<user_id>` | `dict` | `{feature_name: bool}` |
| `experimental_features_set(userid, features)` | `PUT /v1/experimental_features/<user_id>` | `bool` | `features` is a `{str: bool}` dict |

```python
mgt.experimental_features_set("alice", {"msc3575": True})
```

---

## Federation

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `federation_list(_from=0, limit=100, orderby=None, _dir="f", destination=None)` | `GET /v1/federation/destinations[/<dest>]` | `Contents \| dict` | Returns a single `dict` when `destination` is given |
| `federation_room(destination, _from=0, limit=100, _dir="f")` | `GET /v1/federation/destinations/<dest>/rooms` | `Contents` | Rooms federated with `destination` |
| `reset_connection(destination)` | `POST /v1/federation/destinations/<dest>/reset_connection` | `bool` | Cancels exponential backoff cooldown |
