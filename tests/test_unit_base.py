import httpx
import pytest
from synapse_admin.base import Admin, Client, SynapseException
from conftest import make_json_response


def make_admin():
    return Admin("example.com", 443, "tok", "https://")


def test_validate_server_preserves_remote_server():
    admin = make_admin()
    assert admin.validate_server("local") == "local:example.com"
    assert admin.validate_server("local:example.com") == "local:example.com"
    assert admin.validate_server("@alice:remote.org") == "@alice:remote.org"
    assert admin.validate_server("!room:remote.org") == "!room:remote.org"


def test_validate_username_and_room_remote():
    admin = make_admin()
    assert admin.validate_username("alice") == "@alice:example.com"
    assert admin.validate_username("@alice:remote.org") == "@alice:remote.org"
    assert admin.validate_room("abc") == "!abc:example.com"
    assert admin.validate_room("!abc:remote.org") == "!abc:remote.org"
    with pytest.raises(ValueError):
        admin.validate_username("")
    with pytest.raises(ValueError):
        admin.validate_room("")


def test_validate_room_or_alias():
    admin = make_admin()
    assert admin.validate_room_or_alias("abc") == "!abc:example.com"
    assert admin.validate_room_or_alias("!abc") == "!abc:example.com"
    assert admin.validate_room_or_alias("!abc:remote.org") == "!abc:remote.org"
    assert admin.validate_room_or_alias("#alias:remote.org") == "#alias:remote.org"
    assert admin.validate_room_or_alias("#alias") == "#alias:example.com"
    with pytest.raises(ValueError):
        admin.validate_room_or_alias("")


def test_validate_domainless_room_id():
    admin = make_admin()
    room_id = "!" + "A" * 43
    assert admin.validate_room(room_id) == room_id
    assert admin.validate_room(room_id[1:]) == room_id
    assert admin.validate_room_or_alias(room_id) == room_id
    assert admin.validate_room_or_alias(room_id[1:]) == room_id
    assert admin.quote_path(room_id) == "%21" + "A" * 43


def test_quote_path():
    admin = make_admin()
    assert admin.quote_path("#alias:remote.org") == "%23alias%3Aremote.org"
    assert admin.quote_path("sub/user@example.com:1") == "sub%2Fuser%40example.com%3A1"


def test_admin_patterns_versions():
    admin = make_admin()
    assert admin.admin_patterns("/users", 1) == "/_synapse/admin/v1/users"
    assert admin.admin_patterns("users", 2) == "/_synapse/admin/v2/users"
    assert admin.admin_patterns("/users", 3) == "/_synapse/admin/v3/users"


def test_validate_group_removed():
    admin = make_admin()
    assert not hasattr(admin, "validate_group")


def test_client_delete_passes_params():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        return make_json_response({})

    client = Client(transport=httpx.MockTransport(handler))
    resp = client.delete("https://example.com/item", params={"a": "1"})
    assert resp.status_code == 200
    assert seen == {"method": "DELETE", "path": "/item", "params": {"a": "1"}}


def test_handle_error_non_json_body():
    resp = httpx.Response(status_code=502, text="Bad Gateway")
    admin = Admin("example.com", 443, "tok", "https://", suppress_exception=False)
    with pytest.raises(SynapseException) as exc:
        admin._handle_error(resp)
    assert exc.value.code == "HTTP_502"
    assert exc.value.msg == "Bad Gateway"

    suppressed = Admin("example.com", 443, "tok", "https://", suppress_exception=True)
    assert suppressed._handle_error(resp) == (
        False,
        {"errcode": "HTTP_502", "error": "Bad Gateway"},
    )
