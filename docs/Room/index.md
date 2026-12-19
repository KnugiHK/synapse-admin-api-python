# Rooms

Inspect rooms, read messages and space hierarchies, and manage room lifecycle via `synapse_admin.Room`.

```python
from synapse_admin import Room

room = Room("example.com", 443, "syt_admin_token", "https://")
```

**Alias:** `members` → `list_members`.

---

## List & Inspect Rooms

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `lists(_from=None, limit=None, orderby=None, recent_first=False, search=None, public_rooms=None, empty_rooms=None, _dir=None)` | `GET /v1/rooms` | `Contents` | Default direction is `"f"`; `_dir` overrides `recent_first` |
| `details(roomid)` | `GET /v1/rooms/<room_id>` | `dict` | Full room metadata |
| `list_members(roomid)` | `GET /v1/rooms/<room_id>/members` | `Contents` | Joined member MXIDs |
| `get_state(roomid, type=None)` | `GET /v1/rooms/<room_id>/state` | `list` | Optional state event `type` filter |

Valid `Room.order` values: `name`, `canonical_alias`, `joined_members`, `joined_local_members`, `version`, `creator`, `encryption`, `federatable`, `public`, `join_rules`, `guest_access`, `history_visibility`, `state_events`.

```python
empty = room.lists(empty_rooms=True, orderby="joined_members", _dir="b")
power = room.get_state("!abc:example.com", type="m.room.power_levels")
```

---

## Messages, Events & Space Hierarchy

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `messages(roomid, _from, to=None, limit=10, filter=None, _dir="f")` | `GET /v1/rooms/<room_id>/messages` | `dict` | `filter` accepts a JSON string or `dict`; returns `chunk`, `start`, `end`, `state` |
| `timestamp_to_event(roomid, ts, _dir="f")` | `GET /v1/rooms/<room_id>/timestamp_to_event` | `dict` | `ts` in ms; returns `event_id` and `origin_server_ts` |
| `event_context(roomid, event_id)` | `GET /v1/rooms/<room_id>/context/<event_id>` | `dict` | Surrounding events and state |
| `hierarchy(roomid, _from=None, limit=None, max_depth=None)` | `GET /v1/rooms/<room_id>/hierarchy` | `dict` | Space tree (`rooms`, optional `next_batch`) |

```python
closest = room.timestamp_to_event("!abc:example.com", 1700000000000, _dir="b")
page = room.messages("!abc:example.com", "s123", limit=20, filter={"types": ["m.room.message"]})
tree = room.hierarchy("!space:example.com", max_depth=2)
```

---

## Create & Administer Rooms

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `create(public=False, *, alias=None, name=None, members=None, federation=True, leave=False, encrypted=True, room_type=None)` | Client API + `User.join_room` | `RoomInformation(roomid, joined)` | Pass `room_type="m.space"` to create a Space |
| `set_admin(roomid, userid=None)` | `POST /v1/rooms/<room_id_or_alias>/make_room_admin` | `bool` | Accepts `!room:server` or `#alias:server`; `userid=None` promotes yourself |

```python
info = room.create(public=True, alias="team", name="Team", members=["alice", "bob"], encrypted=False)
room.set_admin("#team:example.com", "alice")
```

---

## Block & Delete Rooms

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `block(roomid, blocked=True)` | `PUT /v1/rooms/<room_id>/block` | `bool` | Returns resulting `block` state |
| `block_status(roomid)` | `GET /v1/rooms/<room_id>/block` | `bool` | Whether the room is blocked |
| `delete(roomid, new_room_userid=None, room_name=None, message=None, block=False, purge=True, force_purge=None)` | `DELETE /v1/rooms/<room_id>` | `dict` | Synchronous (v1) |
| `delete_async(roomid, new_room_userid=None, room_name=None, message=None, block=False, purge=True, force_purge=None)` | `DELETE /v2/rooms/<room_id>` | `str` | Asynchronous (v2); returns `delete_id` |
| `delete_status(*, roomid=None, deleteid=None)` | `GET /v2/...` | `dict` | Pass exactly one of `roomid` or `deleteid` |
| `delete_status_room(roomid)` | `GET /v2/rooms/<room_id>/delete_status` | `dict` | Returns `results` list |
| `delete_status_id(deleteid)` | `GET /v2/rooms/delete_status/<delete_id>` | `dict` | Single job status |

```python
job_id = room.delete_async("!bad:example.com", block=True, purge=True)
status = room.delete_status(deleteid=job_id)
```

---

## Forward Extremities

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `forward_extremities_check(roomid)` | `GET /v1/rooms/<room_id_or_alias>/forward_extremities` | `Contents` | Accepts `!room:server` or `#alias:server` |
| `forward_extremities_delete(roomid)` | `DELETE /v1/rooms/<room_id_or_alias>/forward_extremities` | `int` | Returns count of deleted extremities |

!!! warning "Do not automate `forward_extremities_delete()`"
    Only delete forward extremities manually when troubleshooting a known DAG buildup (see Synapse issue #1760).
