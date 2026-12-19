# Client & Helpers

Supporting Matrix Client-Server v3 helpers (`ClientAPI`) and base utilities (`synapse_admin.base`).

---

## `ClientAPI` (`synapse_admin.client`)

Uses `/_matrix/client/v3` and `/_matrix/media/v3`.

```python
from synapse_admin.client import ClientAPI

client = ClientAPI("example.com", 443, "syt_token", "https://")
```

**Aliases:** `client_create` → `client_create_room`, `client_leave` → `client_leave_room`.

| Method | Endpoint | Returns | Notes |
|---|---|---|---|
| `admin_login(protocol, host, port, username=None, password=None, suppress_exception=False, no_admin=False)` | `POST /_matrix/client/v3/login` | `str` | `@staticmethod`; verifies admin access unless `no_admin=True` |
| `client_create_room(public=False, alias=None, name=None, invite=None, federation=True, encrypted=True, room_type=None)` | `POST /_matrix/client/v3/createRoom` | `str` | Retries on `M_LIMIT_EXCEEDED`; returns `room_id` |
| `client_leave_room(roomid)` | `POST /_matrix/client/v3/rooms/<room_id>/leave` | `bool` | Leaves room as current user |
| `client_upload_attachment(attachment)` | `POST /_matrix/media/v3/upload` | `Tuple[str, str]` | Accepts file path or `bytes`; returns `(mxc_uri, mime_type)` |

```python
token = ClientAPI.admin_login("https://", "example.com", 443, "admin", "password")
room_id = client.client_create(name="Ops", room_type="m.space", encrypted=False)
mxc, mime = client.client_upload_attachment(b"\xff\xd8...")
```

---

## `synapse_admin.base`

### `Admin` Config & Validation Helpers

All wrapper classes (`User`, `Room`, `Media`, `Management`, `ClientAPI`) inherit from `Admin`.

| Method | What it does |
|---|---|
| `create_config(protocol=None, host=None, port=None, access_token=None, save_to_file=False)` | Creates config (interactively if values are omitted) |
| `read_config(config_path)` | Loads `protocol`, `homeserver`, `port`, `token` from an INI file |
| `modify_config(server_addr=None, server_port=None, access_token=None, server_protocol=None, save_to_file=True)` | Updates connection settings and optionally saves `api.cfg` |
| `validate_server(string)` | Appends `:<server_addr>` only when `:` is absent (preserves remote servers) |
| `validate_username(user)` | Normalizes to `@localpart:server` |
| `validate_room(roomid)` | Normalizes to `!room:server` |
| `validate_room_or_alias(room_id_or_alias)` | Preserves `!room:server` and `#alias:server`; adds `!` for bare local shorthand |
| `validate_alias(alias)` | Normalizes to `#alias:server` |
| `quote_path(value)` | Percent-encodes path segments via `urllib.parse.quote(..., safe="")` |
| `admin_patterns(path, version=1)` | Builds `/_synapse/admin/v<version>/<path>` |
| `extract_media_id(uri)` | Strips `mxc://server/` prefix if present |

### `Contents`, `SynapseException`, `Utility`

| Symbol | Summary |
|---|---|
| `Contents(data, total, next_token=None)` | `list` subclass with `.total` (`int`) and `.next` (`str \| int \| None`) |
| `SynapseException(code, msg)` | Raised on non-200 responses when `suppress_exception=False` |
| `Utility.get_bool(boolean)` | Converts Python `bool` to `"true"` / `"false"` |
| `Utility.get_current_time(offset=0)` | Current Unix timestamp in milliseconds (`+ offset`) |
| `Utility.get_password(prompt=..., validate=True)` | Interactive password prompt with optional confirmation |
| `Utility.guess_type(stream)` | Lightweight magic-byte MIME detection for `bytes` uploads |
| `USER_MEDIA_ORDER` | Shared set of valid `order_by` values for user media list/delete endpoints |
