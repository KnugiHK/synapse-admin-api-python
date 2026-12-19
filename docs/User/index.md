# Users

Manage accounts, moderation, rate limits, devices, and registration tokens via `synapse_admin.User`.

```python
from synapse_admin import User

user = User("example.com", 443, "syt_admin_token", "https://")
```

**Aliases:** `create` / `creates` / `modify` → `create_modify`, `details` → `query`.

---

## List & Search Users

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `lists(offset=0, limit=100, userid=None, name=None, guests=True, deactivated=False, order_by=None, _dir="f", admins=None, not_user_type=None, locked=None)` | `GET /v2/users` | `Contents` | `not_user_type` accepts a `str` or `list` (pass `""` to exclude untyped users) |
| `lists_v3(offset=0, limit=100, userid=None, name=None, guests=True, deactivated=None, order_by=None, _dir="f", admins=None, not_user_type=None, locked=None)` | `GET /v3/users` | `Contents` | Tri-state `deactivated`: `True` only deactivated, `False` exclude, `None` all |
| `query(userid)` | `GET /v2/users/<user_id>` | `dict` | Full account details |
| `username_available(userid)` | `GET /v1/username_available` | `bool` | Does **not** suppress exceptions |
| `find_by_external_id(provider, external_id)` | `GET /v1/auth_providers/<p>/users/<id>` | `str` | URL-encodes both segments; returns `user_id` |
| `find_by_threepid(medium, address)` | `GET /v1/threepid/<m>/users/<a>` | `str` | URL-encodes both segments; returns `user_id` |

Valid `User.ORDER` values: `name`, `is_guest`, `admin`, `user_type`, `deactivated`, `shadow_banned`, `displayname`, `avatar_url`, `creation_ts`, `last_seen_ts`.

```python
# Only active non-bot admins, ordered by last seen
admins = user.lists_v3(
    admins=True,
    deactivated=False,
    not_user_type=["bot", "support"],
    order_by="last_seen_ts",
    _dir="b",
)

# Look up SSO / email owner
uid = user.find_by_external_id("oidc-keycloak", "sub/123@example.org")
uid = user.find_by_threepid("email", "alice@example.com")
```

---

## Create & Modify Users

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `create_modify(userid, *, password=None, displayname=None, threepids=None, avatar_url=None, admin=None, deactivated=None, external_ids=None, user_type="", logout=None, locked=None)` | `PUT /v2/users/<user_id>` | `bool` | HTTP `200`/`201` → `True` |
| `register(username, shared_secret, *, displayname=None, password=None, admin=False, user_type=None)` | `POST /v1/register` | `dict` | Shared-secret registration with HMAC-SHA1 |
| `reset_password(userid, password=None, logout=True)` | `POST /v1/reset_password/<user_id>` | `bool` | Prompts interactively if `password=None` |
| `validity(userid, expiration=None, enable_renewal_emails=True)` | `POST /v1/account_validity/validity` | `int` | New `expiration_ts` (ms); omits `expiration_ts` when `None` |

!!! tip "Clearing fields in `create_modify()`"
    - Pass `""` to clear `displayname` or `avatar_url`, and `[]` to clear `threepids` or `external_ids`.
    - Omit `user_type` (default `""`) to leave it unchanged; pass `user_type=None` to send JSON `null` and clear it.

```python
user.create_modify("alice", password="secret", displayname="Alice", locked=False)
user.create_modify("alice", avatar_url="", user_type=None)  # clear avatar & user_type

new_user = user.register("bot1", shared_secret, password="pw", user_type="bot")
```

---

## Lifecycle & Moderation

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `deactivate(userid, erase=False)` | `POST /v1/deactivate/<user_id>` | `bool` | Returns `True` on HTTP 200 regardless of `id_server_unbind_result` |
| `reactivate(userid, password=None)` | `PUT /v2/users/<user_id>` | `bool` | Helper calling `modify(userid, password=..., deactivated=False)` |
| `suspend(userid, suspend=True)` | `PUT /v1/suspend/<user_id>` | `bool` | `suspend=False` unsuspends |
| `shadow_ban(userid)` | `POST /v1/users/<user_id>/shadow_ban` | `bool` | Prints warning banner |
| `unshadow_ban(userid)` | `DELETE /v1/users/<user_id>/shadow_ban` | `bool` | Removes shadow ban |
| `redact_events(userid, rooms, *, reason=None, limit=None, use_admin=None, after_ts=None, before_ts=None)` | `POST /v1/user/<user_id>/redact` | `str` | `rooms=[]` redacts across all joined rooms; returns `redact_id` |
| `redact_status(redact_id)` | `GET /v1/user/redact_status/<redact_id>` | `dict` | Contains `status` and optional `failed_redactions`/`error` |

```python
user.suspend("spammer", True)
job_id = user.redact_events("spammer", [], reason="spam", after_ts=1700000000000)
status = user.redact_status(job_id)  # {"status": "complete", "failed_redactions": {}}
```

---

## Admin Status & Auth

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `is_admin(userid)` | `GET /v1/users/<user_id>/admin` | `bool` | Current server-admin status |
| `set_admin(userid, activate=None)` | `PUT /v1/users/<user_id>/admin` | `Tuple[bool, bool]` | `(success, new_state)`; toggles if `activate=None` |
| `login(userid, valid_until_ms=None)` | `POST /v1/users/<user_id>/login` | `str` | Access token (no new device created) |
| `active_sessions(userid)` | `GET /v1/whois/<user_id>` | `list` | Active connection dicts |
| `allow_cross_signing_replacement_without_uia(userid)` | `POST /v1/users/<user_id>/_allow_cross_signing_replacement_without_uia` | `int` | `updatable_without_uia_before_ms` |

---

## Rooms, Media, Pushers & Account Data

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `joined_room(userid)` | `GET /v1/users/<user_id>/joined_rooms` | `Contents` | Currently joined room IDs |
| `memberships(userid)` | `GET /v1/users/<user_id>/memberships` | `dict` | `{room_id: membership_state}` |
| `join_room(userid, roomid)` | `POST /v1/join/<room_id_or_alias>` | `bool` | Accepts `!room:server` or `#alias:server` |
| `sent_invite_count(userid, from_ts)` | `GET /v1/users/<user_id>/sent_invite_count` | `int` | `from_ts` in ms (Synapse 1.122+) |
| `cumulative_joined_room_count(userid, from_ts)` | `GET /v1/users/<user_id>/cumulative_joined_room_count` | `int` | `from_ts` in ms (Synapse 1.122+) |
| `list_media(userid, limit=100, _from=0, order_by=None, _dir=None)` | `GET /v1/users/<user_id>/media` | `Contents` | Validated against `User.MEDIA_ORDER` |
| `pushers(userid)` | `GET /v1/users/<user_id>/pushers` | `Contents` | Registered pushers |
| `data(userid)` | `GET /v1/users/<user_id>/accountdata` | `dict` | `global` and per-room account data |

!!! tip "`list_media()` default ordering"
    Leave both `order_by` and `_dir` as `None` to use Synapse's default: **newest first** (`created_ts`, `dir=b`).
    Valid `User.MEDIA_ORDER` values: `media_id`, `upload_name`, `created_ts`, `last_access_ts`, `media_length`, `media_type`, `quarantined_by`, `safe_from_quarantine`.

---

## Rate Limits

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `get_ratelimit(userid)` | `GET /v1/users/<user_id>/override_ratelimit` | `Tuple[int, int] \| dict` | `(messages_per_second, burst_count)`, or `{}` if no override |
| `set_ratelimit(userid, mps, bc)` | `POST /v1/users/<user_id>/override_ratelimit` | `Tuple[int, int]` | Sets override |
| `disable_ratelimit(userid)` | `POST /v1/users/<user_id>/override_ratelimit` | `Tuple[int, int]` | Calls `set_ratelimit(userid, 0, 0)` |
| `delete_ratelimit(userid)` | `DELETE /v1/users/<user_id>/override_ratelimit` | `bool` | Restores global homeserver limits |

---

## Devices (`user.devices`)

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `lists(userid)` | `GET /v2/users/<user_id>/devices` | `list` | Active devices |
| `create(userid, device_id)` | `POST /v2/users/<user_id>/devices` | `bool` | No-op if `device_id` already exists |
| `show(userid, device)` | `GET /v2/users/<user_id>/devices/<device_id>` | `dict` | Single device details |
| `update(userid, device, display_name)` | `PUT /v2/users/<user_id>/devices/<device_id>` | `bool` | Updates `display_name` |
| `delete(userid, device)` | `DELETE /v2/.../devices/<id>` or `POST /v2/.../delete_devices` | `bool` | Pass a `str` or `list` of device IDs |

```python
user.devices.create("alice", "BOT_DEV_1")
user.devices.update("alice", "BOT_DEV_1", "CI Bot")
user.devices.delete("alice", ["OLD_DEV_1", "OLD_DEV_2"])
```

---

## Registration Tokens (`user.registration_tokens`)

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `lists(valid=None)` | `GET /v1/registration_tokens` | `list` | `valid=True`/`False` filters; `None` returns all |
| `query(token)` | `GET /v1/registration_tokens/<token>` | `dict` | Single token details |
| `create(token=None, uses_allowed=..., expiry_time=..., length=None)` | `POST /v1/registration_tokens/new` | `dict` | Uses sentinel so omitted args keep server defaults |
| `update(token, uses_allowed=..., expiry_time=...)` | `PUT /v1/registration_tokens/<token>` | `dict` | Pass `0` to disable, `None` to reset to unlimited/never |
| `delete(token)` | `DELETE /v1/registration_tokens/<token>` | `bool` | Deletes token |

!!! tip "Disabling vs resetting tokens"
    ```python
    user.registration_tokens.update("invite1", uses_allowed=0)                    # disable immediately
    user.registration_tokens.update("invite1", uses_allowed=None, expiry_time=None)  # unlimited, never expires
    user.registration_tokens.update("invite1", expiry_time=1893456000000)         # leaves uses_allowed unchanged
    ```
