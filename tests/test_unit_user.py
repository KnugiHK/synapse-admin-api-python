import pytest
from synapse_admin import User
from synapse_admin.base import Contents, SynapseException
from conftest import attach_mock_transport, make_json_response, request_json


ERR_BODY = {"errcode": "M_NOT_FOUND", "error": "Not found"}


def make_user(suppress_exception=False, callback=None):
    user = User("example.com", 443, "tok", "https://", suppress_exception=suppress_exception)
    if callback is not None:
        attach_mock_transport(user, callback)
    return user


def test_lists_v2_params_and_last_seen_ts():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["params"] = list(request.url.params.multi_items())
        return make_json_response({
            "users": [{"name": "@alice:example.com"}],
            "total": 1,
            "next_token": "10",
        })

    user = make_user(callback=handler)
    res = user.lists(
        admins=True,
        not_user_type=["bot", ""],
        locked=True,
        order_by="last_seen_ts",
    )
    assert isinstance(res, Contents)
    assert res.total == 1
    assert res.next == "10"
    assert seen["method"] == "GET"
    assert seen["path"] == "/_synapse/admin/v2/users"
    assert ("admins", "true") in seen["params"]
    assert ("not_user_type", "bot") in seen["params"]
    assert ("not_user_type", "") in seen["params"]
    assert ("locked", "true") in seen["params"]
    assert ("order_by", "last_seen_ts") in seen["params"]


def test_lists_v2_single_empty_not_user_type():
    seen = {}

    def handler(request):
        seen["params"] = list(request.url.params.multi_items())
        return make_json_response({"users": [], "total": 0})

    user = make_user(callback=handler)
    user.lists(not_user_type="")
    assert ("not_user_type", "") in seen["params"]


def test_lists_v3_tristate_deactivated():
    calls = []

    def handler(request):
        calls.append((request.url.path, list(request.url.params.multi_items())))
        return make_json_response({"users": [], "total": 0})

    user = make_user(callback=handler)
    user.lists_v3()
    user.lists_v3(deactivated=True)
    user.lists_v3(deactivated=False)

    assert calls[0][0] == "/_synapse/admin/v3/users"
    assert all(k != "deactivated" for k, _ in calls[0][1])
    assert ("deactivated", "true") in calls[1][1]
    assert ("deactivated", "false") in calls[2][1]


def test_create_modify_clearing_and_locked():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["body"] = request_json(request)
        return make_json_response({}, status_code=201)

    user = make_user(callback=handler)
    assert user.create_modify(
        "alice",
        displayname="",
        avatar_url="",
        threepids=[],
        external_ids=[],
        user_type=None,
        locked=True,
    ) is True
    assert seen["method"] == "PUT"
    assert seen["path"] == "/_synapse/admin/v2/users/@alice:example.com"
    assert seen["body"] == {
        "displayname": "",
        "avatar_url": "",
        "threepids": [],
        "external_ids": [],
        "user_type": None,
        "locked": True,
    }


def test_create_modify_user_type_omitted_by_default():
    seen = {}

    def handler(request):
        seen["body"] = request_json(request)
        return make_json_response({})

    user = make_user(callback=handler)
    assert user.create_modify("alice", locked=False) is True
    assert seen["body"] == {"locked": False}


def test_deactivate_default_erase_false_and_no_support():
    seen = {}

    def handler(request):
        seen["body"] = request_json(request)
        return make_json_response({"id_server_unbind_result": "no-support"})

    user = make_user(callback=handler)
    assert user.deactivate("alice") is True
    assert seen["body"] == {"erase": False}


def test_validity_omits_expiration_when_none():
    calls = []

    def handler(request):
        calls.append(request_json(request))
        return make_json_response({"expiration_ts": 12345})

    user = make_user(callback=handler)
    assert user.validity("alice") == 12345
    assert "expiration_ts" not in calls[0]
    assert user.validity("alice", expiration=99999) == 12345
    assert calls[1]["expiration_ts"] == 99999


def test_register_optional_displayname_and_admin_mac():
    calls = []

    def handler(request):
        if request.method == "GET":
            return make_json_response({"nonce": "n1"})
        body = request_json(request)
        calls.append(body)
        return make_json_response({"user_id": "@bob:example.com", "access_token": "syt_abc"})

    user = make_user(callback=handler)
    res = user.register("bob", "secret", password="pw", admin=True)
    assert res["user_id"] == "@bob:example.com"
    assert "displayname" not in calls[0]
    assert "user_type" not in calls[0]
    assert calls[0]["mac"] == user._generate_mac("n1", "bob", "pw", "secret", True)

    user.register("bot1", "secret", password="pw", admin=False, user_type="bot")
    assert calls[1]["user_type"] == "bot"
    assert calls[1]["mac"] == user._generate_mac("n1", "bot1", "pw", "secret", False, "bot")


def test_join_room_alias_and_remote_id():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.raw_path.decode("ascii"), request_json(request)))
        return make_json_response({"room_id": "!resolved:remote.org"})

    user = make_user(callback=handler)
    assert user.join_room("alice", "#lobby:remote.org") is True
    assert user.join_room("alice", "!room:remote.org") is True
    assert calls[0][0] == "POST"
    assert calls[0][1] == "/_synapse/admin/v1/join/%23lobby%3Aremote.org"
    assert calls[0][2] == {"user_id": "@alice:example.com"}
    assert calls[1][1] == "/_synapse/admin/v1/join/%21room%3Aremote.org"


def test_list_media_order_by_validation():
    calls = []

    def handler(request):
        calls.append(dict(request.url.params))
        return make_json_response({"media": [], "total": 0})

    user = make_user(callback=handler)
    res = user.list_media("alice")
    assert isinstance(res, Contents)
    assert "dir" not in calls[0]
    assert "order_by" not in calls[0]

    user.list_media("alice", order_by="media_length", _dir="b")
    assert calls[1]["order_by"] == "media_length"
    assert calls[1]["dir"] == "b"

    with pytest.raises(ValueError):
        user.list_media("alice", order_by="invalid_field")
    with pytest.raises(TypeError):
        user.list_media("alice", order_by=123)
    with pytest.raises(ValueError):
        user.list_media("alice", _dir="x")


def test_new_user_endpoints():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path, dict(request.url.params), request_json(request)))
        if raw_path.endswith("/memberships"):
            return make_json_response({"memberships": {"!r:example.com": "join"}})
        if raw_path.endswith("/sent_invite_count"):
            return make_json_response({"invite_count": 7})
        if raw_path.endswith("/cumulative_joined_room_count"):
            return make_json_response({"cumulative_joined_room_count": 12})
        if raw_path.endswith("/_allow_cross_signing_replacement_without_uia"):
            return make_json_response({"updatable_without_uia_before_ms": 987654})
        if "/auth_providers/" in raw_path or "/threepid/" in raw_path:
            return make_json_response({"user_id": "@alice:example.com"})
        if raw_path.endswith("/redact"):
            return make_json_response({"redact_id": "red-1"})
        if "/redact_status/" in raw_path:
            return make_json_response({"status": "complete", "failed_redactions": {}})
        return make_json_response({})

    user = make_user(callback=handler)
    assert user.suspend("alice", True) is True
    assert user.memberships("alice") == {"!r:example.com": "join"}
    assert user.sent_invite_count("alice", 1000) == 7
    assert user.cumulative_joined_room_count("alice", 2000) == 12
    assert user.allow_cross_signing_replacement_without_uia("alice") == 987654
    assert user.find_by_external_id("oidc/foo", "user@bar:baz/qux") == "@alice:example.com"
    assert user.find_by_threepid("email", "alice@example.com") == "@alice:example.com"
    assert user.redact_events(
        "alice", [], reason="spam", limit=50, use_admin=True, after_ts=10, before_ts=20
    ) == "red-1"
    assert user.redact_status("red-1") == {"status": "complete", "failed_redactions": {}}

    assert calls[0][0] == "PUT" and calls[0][1] == "/_synapse/admin/v1/suspend/%40alice%3Aexample.com"
    assert calls[0][3] == {"suspend": True}
    assert calls[2][2] == {"from_ts": "1000"}
    assert calls[3][2] == {"from_ts": "2000"}
    assert calls[5][1] == "/_synapse/admin/v1/auth_providers/oidc%2Ffoo/users/user%40bar%3Abaz%2Fqux"
    assert calls[6][1] == "/_synapse/admin/v1/threepid/email/users/alice%40example.com"
    assert calls[7][0] == "POST" and calls[7][1] == "/_synapse/admin/v1/user/%40alice%3Aexample.com/redact"
    assert calls[7][3] == {
        "rooms": [],
        "reason": "spam",
        "limit": 50,
        "use_admin": True,
        "after_ts": 10,
        "before_ts": 20,
    }
    assert calls[8][0] == "GET" and calls[8][1] == "/_synapse/admin/v1/user/redact_status/red-1"


def test_device_create():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["body"] = request_json(request)
        return make_json_response({})

    user = make_user(callback=handler)
    assert user.devices.create("alice", "DEV123") is True
    assert seen["method"] == "POST"
    assert seen["path"] == "/_synapse/admin/v2/users/@alice:example.com/devices"
    assert seen["body"] == {"device_id": "DEV123"}


def test_registration_tokens_zero_and_null_handling():
    bodies = []

    def handler(request):
        bodies.append((request.method, request.url.path, request_json(request)))
        return make_json_response({"token": "t1", "uses_allowed": 0, "expiry_time": None})

    user = make_user(callback=handler)
    user.registration_tokens.create(token="t1", uses_allowed=0, expiry_time=0, length=8)
    user.registration_tokens.create()
    user.registration_tokens.update("t1", uses_allowed=0)
    user.registration_tokens.update("t1", uses_allowed=None, expiry_time=None)
    user.registration_tokens.update("t1")

    assert bodies[0][2] == {"token": "t1", "uses_allowed": 0, "expiry_time": 0, "length": 8}
    assert bodies[1][2] == {}
    assert bodies[2][2] == {"uses_allowed": 0}
    assert bodies[3][2] == {"uses_allowed": None, "expiry_time": None}
    assert bodies[4][2] == {}


def test_user_error_and_suppression():
    def err_handler(request):
        return make_json_response(ERR_BODY, status_code=404)

    user = make_user(suppress_exception=False, callback=err_handler)
    with pytest.raises(SynapseException):
        user.suspend("alice")
    with pytest.raises(SynapseException):
        user.find_by_external_id("p", "e")
    with pytest.raises(SynapseException):
        user.find_by_threepid("email", "a@b.com")
    with pytest.raises(SynapseException):
        user.redact_events("alice", [])
    with pytest.raises(SynapseException):
        user.redact_status("bad")
    with pytest.raises(SynapseException):
        user.devices.create("alice", "D")

    suppressed = make_user(suppress_exception=True, callback=err_handler)
    assert suppressed.lists_v3() == (False, ERR_BODY)
    assert suppressed.suspend("alice") == (False, ERR_BODY)
    assert suppressed.memberships("alice") == (False, ERR_BODY)
    assert suppressed.sent_invite_count("alice", 0) == (False, ERR_BODY)
    assert suppressed.cumulative_joined_room_count("alice", 0) == (False, ERR_BODY)
    assert suppressed.allow_cross_signing_replacement_without_uia("alice") == (False, ERR_BODY)
    assert suppressed.find_by_external_id("p", "e") == (False, ERR_BODY)
    assert suppressed.find_by_threepid("email", "a@b.com") == (False, ERR_BODY)
    assert suppressed.redact_events("alice", []) == (False, ERR_BODY)
    assert suppressed.redact_status("bad") == (False, ERR_BODY)
    assert suppressed.devices.create("alice", "D") == (False, ERR_BODY)
    assert suppressed.deactivate("alice") == (False, ERR_BODY)
    assert suppressed.active_sessions("alice") == (False, ERR_BODY)
    assert suppressed.is_admin("alice") == (False, ERR_BODY)
    assert suppressed.get_ratelimit("alice") == (False, ERR_BODY)
    assert suppressed.data("alice") == (False, ERR_BODY)
    assert suppressed.devices.lists("alice") == (False, ERR_BODY)
    assert suppressed.devices.delete("alice", "D") == (False, ERR_BODY)
    assert suppressed.devices._delete_multiple("alice", ["D1", "D2"]) == (False, ERR_BODY)
    assert suppressed.devices.show("alice", "D") == (False, ERR_BODY)
    assert suppressed.devices.update("alice", "D", "name") == (False, ERR_BODY)


def test_get_ratelimit_shapes():
    responses = iter([
        make_json_response({}),
        make_json_response({"messages_per_second": 5, "burst_count": 10}),
    ])
    user = make_user(callback=lambda request: next(responses))
    assert user.get_ratelimit("alice") == {}
    assert user.get_ratelimit("alice") == (5, 10)


def test_device_and_registration_token_path_quoting():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.raw_path.decode("ascii")))
        return make_json_response({})

    user = make_user(callback=handler)
    user.devices.show("alice", "DEV/1#a")
    user.devices.update("alice", "DEV?2", "My Phone")
    user.devices.delete("alice", "DEV%3")
    user.registration_tokens.query("tok/1")
    user.registration_tokens.update("tok#2", uses_allowed=1)
    user.registration_tokens.delete("tok?3")

    assert calls[0] == ("GET", "/_synapse/admin/v2/users/%40alice%3Aexample.com/devices/DEV%2F1%23a")
    assert calls[1] == ("PUT", "/_synapse/admin/v2/users/%40alice%3Aexample.com/devices/DEV%3F2")
    assert calls[2] == ("DELETE", "/_synapse/admin/v2/users/%40alice%3Aexample.com/devices/DEV%253")
    assert calls[3] == ("GET", "/_synapse/admin/v1/registration_tokens/tok%2F1")
    assert calls[4] == ("PUT", "/_synapse/admin/v1/registration_tokens/tok%232")
    assert calls[5] == ("DELETE", "/_synapse/admin/v1/registration_tokens/tok%3F3")


def test_core_user_path_quoting_and_username_available_params():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path, dict(request.url.params)))
        if raw_path == "/_synapse/admin/v1/username_available":
            return make_json_response({"available": True})
        if raw_path.endswith("/redact"):
            return make_json_response({"redact_id": "r1"})
        return make_json_response({})

    user = make_user(callback=handler)
    user.query("@a/b?c#d:example.com")
    user.suspend("@a/b?c#d:example.com")
    user.redact_events("@a/b?c#d:example.com", [])
    assert user.username_available("a?b#c&d=e") is True

    assert calls[0][1] == "/_synapse/admin/v2/users/%40a%2Fb%3Fc%23d%3Aexample.com"
    assert calls[1][1] == "/_synapse/admin/v1/suspend/%40a%2Fb%3Fc%23d%3Aexample.com"
    assert calls[2][1] == "/_synapse/admin/v1/user/%40a%2Fb%3Fc%23d%3Aexample.com/redact"
    assert calls[3] == ("GET", "/_synapse/admin/v1/username_available", {"username": "a?b#c&d=e"})


def test_user_findings_fixes():
    import httpx

    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path, dict(request.url.params), request_json(request)))
        if raw_path.endswith("/media"):
            return make_json_response({"media": [], "total": 0})
        if raw_path.endswith("/override_ratelimit"):
            return make_json_response({"messages_per_second": 0, "burst_count": 0})
        if raw_path.endswith("/devices"):
            return make_json_response({"devices": [{"device_id": "D1"}], "total": 5})
        if raw_path.endswith("/registration_tokens"):
            return make_json_response({"registration_tokens": []})
        return make_json_response({})

    user = make_user(callback=handler)
    assert user.list_media("alice").next is None
    assert user.set_ratelimit("alice") == (0, 0)
    assert calls[1][3] == {}
    devs = user.devices.lists("alice")
    assert isinstance(devs, Contents)
    assert devs.total == 5
    user.registration_tokens.lists(valid=True)
    assert calls[3][2] == {"valid": "true"}

    with pytest.raises(ValueError):
        user.lists(_dir="invalid")
    assert user.create_modify("alice", password="") is True
    assert calls[-1][3] == {"password": ""}
    with pytest.raises(TypeError):
        user.create_modify("alice", admin="yes")
    with pytest.raises(TypeError):
        user.set_ratelimit("alice", mps=True)
    with pytest.raises(ValueError):
        user.set_ratelimit("alice", bc=-1)
    with pytest.raises(ValueError):
        user.devices.delete("alice", [])
    with pytest.raises(TypeError):
        user.registration_tokens.lists(valid="true")

    suppressed = make_user(
        suppress_exception=True,
        callback=lambda req: httpx.Response(status_code=502, text="Bad Gateway"),
    )
    assert suppressed.username_available("alice") == (
        False,
        {"errcode": "HTTP_502", "error": "Bad Gateway"},
    )
