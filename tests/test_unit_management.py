import pytest
from synapse_admin import Management
from synapse_admin.base import Contents, SynapseException
from conftest import attach_mock_transport, make_json_response, request_json


ERR_BODY = {"errcode": "M_NOT_FOUND", "error": "Not found"}


def make_mgt(suppress_exception=False, callback=None):
    mgt = Management("example.com", 443, "tok", "https://", suppress_exception=suppress_exception)
    if callback is not None:
        attach_mock_transport(mgt, callback)
    return mgt


def test_delete_group_removed():
    mgt = make_mgt()
    assert not hasattr(mgt, "delete_group")


def test_version_single_field():
    def handler(request):
        return make_json_response({"server_version": "1.167.1"})

    mgt = make_mgt(callback=handler)
    ver = mgt.version()
    assert ver.server_version == "1.167.1"
    assert ver.server == "1.167.1"
    assert not hasattr(ver, "python")


def test_event_reports_filter_empty_and_delete():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path, dict(request.url.params)))
        if request.method == "DELETE":
            return make_json_response({})
        return make_json_response({"event_reports": [], "total": 0})

    mgt = make_mgt(callback=handler)
    reports = mgt.event_reports(event_sender_user_id="@bad:example.com")
    assert isinstance(reports, Contents)
    assert list(reports) == []
    assert reports.total == 0
    assert calls[0][2]["event_sender_user_id"] == "@bad:example.com"

    assert mgt.delete_event_report(42) is True
    assert calls[1][0] == "DELETE"
    assert calls[1][1] == "/_synapse/admin/v1/event_reports/42"


def test_background_updates_enabled_and_event_resign():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path, request_json(request)))
        if request.method == "GET":
            return make_json_response({"enabled": False})
        return make_json_response({"status": "started"})

    mgt = make_mgt(callback=handler)
    assert mgt.background_updates_enabled() is False
    res = mgt.background_updates_run("event_resign", old_key="ed25519:old abc", before_ts=123456)
    assert res == {"status": "started"}
    assert calls[1][2] == {
        "job_name": "event_resign",
        "old_key": "ed25519:old abc",
        "before_ts": 123456,
    }
    with pytest.raises(ValueError):
        mgt.background_updates_run("nonexistent")


def test_announce_type_state_key_txn_and_validation():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path, request_json(request)))
        return make_json_response({"event_id": "$evt:example.com"})

    mgt = make_mgt(callback=handler)
    assert mgt.announce(
        "alice",
        "hello",
        event_type="m.room.notice",
        state_key="",
        txn_id="txn-1",
    ) == "$evt:example.com"
    assert calls[0] == (
        "PUT",
        "/_synapse/admin/v1/send_server_notice/txn-1",
        {
            "user_id": "@alice:example.com",
            "content": {"msgtype": "m.text", "body": "hello"},
            "type": "m.room.notice",
            "state_key": "",
        },
    )

    with pytest.raises(ValueError):
        mgt.announce(False, "hello")
    with pytest.raises(ValueError):
        mgt.announce("", "hello")


def test_announce_true_calls_announce_all(monkeypatch):
    mgt = make_mgt()
    called = {}

    def fake_all(announcement, data=None, *, event_type=None, state_key=None):
        called["args"] = (announcement, data, event_type, state_key)
        return {"@alice:example.com": "$evt"}

    monkeypatch.setattr(mgt, "announce_all", fake_all)
    assert mgt.announce(True, "broadcast", event_type="m.room.message") == {"@alice:example.com": "$evt"}
    assert called["args"] == ("broadcast", None, "m.room.message", None)


def test_new_management_endpoints():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path, list(request.url.params.multi_items()), request_json(request)))
        if raw_path == "/_synapse/admin/v1/scheduled_tasks":
            return make_json_response({"scheduled_tasks": [{"id": "t1"}]})
        if raw_path == "/_synapse/admin/v1/server_announcements":
            return make_json_response({"management_user_id": "@_sa:example.com", "rooms": []})
        if raw_path == "/_synapse/admin/v1/server_announcements/general":
            return make_json_response({"id": "general", "room_id": "!sa:example.com"})
        if raw_path.startswith("/_synapse/admin/v1/server_announcements/general/send"):
            return make_json_response({"event_id": "$e", "room_id": "!sa:example.com"})
        if raw_path.startswith("/_synapse/admin/v1/fetch_event/"):
            return make_json_response({"event": {"event_id": "$ev:example.com"}})
        if request.method == "GET" and raw_path.startswith("/_synapse/admin/v1/experimental_features/"):
            return make_json_response({"features": {"msc3575": True}})
        return make_json_response({})

    mgt = make_mgt(callback=handler)
    assert mgt.scheduled_tasks(
        action_name=["a1", "a2"],
        resource_id="!r:example.com",
        status=["scheduled", "complete"],
        max_timestamp=999,
    ) == [{"id": "t1"}]
    with pytest.raises(ValueError):
        mgt.scheduled_tasks(status="bogus")

    assert mgt.server_announcements()["management_user_id"] == "@_sa:example.com"
    assert mgt.server_announcement("general")["room_id"] == "!sa:example.com"
    assert mgt.send_server_announcement("general", {"body": "hi", "msgtype": "m.text"}) == {
        "event_id": "$e", "room_id": "!sa:example.com"
    }
    assert mgt.send_server_announcement_txn(
        "general", "txn-9", {"redacts": "$old"}, event_type="m.room.redaction"
    ) == {"event_id": "$e", "room_id": "!sa:example.com"}
    assert mgt.fetch_event("$ev:example.com") == {"event_id": "$ev:example.com"}
    assert mgt.experimental_features_get("alice") == {"msc3575": True}
    assert mgt.experimental_features_set("alice", {"msc3575": False}) is True

    assert ("action_name", "a1") in calls[0][2]
    assert ("action_name", "a2") in calls[0][2]
    assert ("status", "scheduled") in calls[0][2]
    assert ("status", "complete") in calls[0][2]
    assert ("resource_id", "!r:example.com") in calls[0][2]
    assert ("max_timestamp", "999") in calls[0][2]
    assert calls[3][0] == "POST" and calls[3][3] == {"content": {"body": "hi", "msgtype": "m.text"}}
    assert calls[4][0] == "PUT" and calls[4][1] == "/_synapse/admin/v1/server_announcements/general/send/txn-9"
    assert calls[4][3] == {"content": {"redacts": "$old"}, "type": "m.room.redaction"}
    assert calls[5][1] == "/_synapse/admin/v1/fetch_event/%24ev%3Aexample.com"
    assert calls[7][0] == "PUT" and calls[7][3] == {"features": {"msc3575": False}}


def test_management_error_and_suppression():
    def err_handler(request):
        return make_json_response(ERR_BODY, status_code=404)

    mgt = make_mgt(suppress_exception=False, callback=err_handler)
    with pytest.raises(SynapseException):
        mgt.event_reports()
    with pytest.raises(SynapseException):
        mgt.delete_event_report(1)
    with pytest.raises(SynapseException):
        mgt.scheduled_tasks()
    with pytest.raises(SynapseException):
        mgt.server_announcements()
    with pytest.raises(SynapseException):
        mgt.fetch_event("$e:example.com")
    with pytest.raises(SynapseException):
        mgt.experimental_features_get("alice")
    with pytest.raises(SynapseException):
        mgt.background_updates_enabled()

    suppressed = make_mgt(suppress_exception=True, callback=err_handler)
    assert suppressed.event_reports() == (False, ERR_BODY)
    assert suppressed.delete_event_report(1) == (False, ERR_BODY)
    assert suppressed.scheduled_tasks() == (False, ERR_BODY)
    assert suppressed.server_announcements() == (False, ERR_BODY)
    assert suppressed.server_announcement("x") == (False, ERR_BODY)
    assert suppressed.send_server_announcement("x", {}) == (False, ERR_BODY)
    assert suppressed.send_server_announcement_txn("x", "t", {}) == (False, ERR_BODY)
    assert suppressed.fetch_event("$e:example.com") == (False, ERR_BODY)
    assert suppressed.experimental_features_get("alice") == (False, ERR_BODY)
    assert suppressed.experimental_features_set("alice", {}) == (False, ERR_BODY)
    assert suppressed.background_updates_enabled() == (False, ERR_BODY)
    assert suppressed.version() == (False, ERR_BODY)
    assert suppressed.purge_history("!r:example.com", "$e:example.com") == (False, ERR_BODY)
    assert suppressed.purge_history_status("p1") == (False, ERR_BODY)
    assert suppressed.specific_event_report(1) == (False, ERR_BODY)
    assert suppressed.background_updates_get() == (False, ERR_BODY)
    assert suppressed.background_updates_set(True) == (False, ERR_BODY)
    assert suppressed.federation_list() == (False, ERR_BODY)
    assert suppressed._federation_list("matrix.org") == (False, ERR_BODY)
    assert suppressed.reset_connection("matrix.org") == (False, ERR_BODY)
    assert suppressed.federation_room("matrix.org") == (False, ERR_BODY)


def test_management_path_quoting():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path))
        if "/purge_history/" in raw_path:
            return make_json_response({"purge_id": "p1"})
        if "/purge_history_status/" in raw_path:
            return make_json_response({"status": "complete"})
        if request.method == "GET" and "/experimental_features/" in raw_path:
            return make_json_response({"features": {}})
        return make_json_response({})

    mgt = make_mgt(callback=handler)
    mgt.purge_history("!r/1#a:example.com", 100)
    mgt.purge_history_status("p/1?x=1")
    mgt.experimental_features_get("@a/b#c:example.com")
    mgt.experimental_features_set("@a/b#c:example.com", {"msc3575": True})
    mgt._federation_list("srv:8448/bad")

    assert calls[0] == ("POST", "/_synapse/admin/v1/purge_history/%21r%2F1%23a%3Aexample.com")
    assert calls[1] == ("GET", "/_synapse/admin/v1/purge_history_status/p%2F1%3Fx%3D1")
    assert calls[2] == ("GET", "/_synapse/admin/v1/experimental_features/%40a%2Fb%23c%3Aexample.com")
    assert calls[3] == ("PUT", "/_synapse/admin/v1/experimental_features/%40a%2Fb%23c%3Aexample.com")
    assert calls[4] == ("GET", "/_synapse/admin/v1/federation/destinations/srv%3A8448%2Fbad")


def test_announce_all_paginates_and_rejects_txn_id():
    sent = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        if raw_path == "/_synapse/admin/v2/users":
            offset = int(request.url.params.get("from", "0"))
            if offset == 0:
                return make_json_response({
                    "users": [{"name": "@u1:example.com"}],
                    "total": 2,
                    "next_token": 1,
                })
            return make_json_response({
                "users": [{"name": "@u2:example.com"}],
                "total": 2,
            })
        body = request_json(request)
        sent.append(body["user_id"])
        return make_json_response({"event_id": f"$e-{body['user_id']}"})

    mgt = make_mgt(callback=handler)
    attach_mock_transport(mgt.user, handler)
    events = mgt.announce_all("hello")
    assert sent == ["@u1:example.com", "@u2:example.com"]
    assert events == {
        "@u1:example.com": "$e-@u1:example.com",
        "@u2:example.com": "$e-@u2:example.com",
    }

    with pytest.raises(ValueError):
        mgt.announce(True, "hello", txn_id="t1")


def test_management_validation_gaps():
    mgt = make_mgt()
    with pytest.raises(TypeError):
        mgt.purge_history("!r:example.com", True)
    with pytest.raises(TypeError):
        mgt.purge_history("!r:example.com", None)
    with pytest.raises(ValueError):
        mgt.purge_history("!r:example.com", "")
    with pytest.raises(TypeError):
        mgt.background_updates_set("yes")
    with pytest.raises(ValueError):
        mgt.federation_list(_dir="x")
    with pytest.raises(ValueError):
        mgt.federation_list(orderby="invalid")
    with pytest.raises(TypeError):
        mgt.federation_list(orderby=123)
    with pytest.raises(ValueError):
        mgt.federation_list(destination="")
    with pytest.raises(TypeError):
        mgt.federation_list(destination=123)
    with pytest.raises(ValueError):
        mgt.federation_list(destination="matrix.org", _dir="x")
    with pytest.raises(ValueError):
        mgt.federation_room("matrix.org", _dir="x")
    with pytest.raises(ValueError):
        mgt.federation_room("")
