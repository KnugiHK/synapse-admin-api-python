import pytest
from synapse_admin import Media
from synapse_admin.base import Contents, SynapseException, Utility
from conftest import attach_mock_transport, make_json_response


ERR_BODY = {"errcode": "M_NOT_FOUND", "error": "Not found"}


def make_media(suppress_exception=False, callback=None):
    media = Media("example.com", 443, "tok", "https://", suppress_exception=suppress_exception)
    if callback is not None:
        attach_mock_transport(media, callback)
    return media


def test_delete_local_media_by_condition_keep_profiles_and_call_time_ts(monkeypatch):
    seen = []
    times = iter([1000, 2000])
    monkeypatch.setattr(Utility, "get_current_time", staticmethod(lambda offset=0: next(times)))

    def handler(request):
        seen.append((request.method, request.url.path, dict(request.url.params)))
        return make_json_response({"deleted_media": ["m1"], "total": 1})

    media = make_media(callback=handler)
    res = media.delete_local_media_by_condition(keep_profiles=False)
    assert isinstance(res, Contents) and res == ["m1"]
    media.delete_local_media_by_condition(keep_profiles=True)

    assert seen[0][2]["keep_profiles"] == "false"
    assert seen[0][2]["before_ts"] == "1000"
    assert seen[1][2]["keep_profiles"] == "true"
    assert seen[1][2]["before_ts"] == "2000"


def test_purge_remote_media_and_delete_media_remote_timestamp(monkeypatch):
    seen = []
    monkeypatch.setattr(Utility, "get_current_time", staticmethod(lambda offset=0: 5555))

    def handler(request):
        seen.append((request.url.path, dict(request.url.params)))
        return make_json_response({"deleted": 4, "deleted_media": [], "total": 0})

    media = make_media(callback=handler)
    assert media.purge_remote_media() == 4
    assert media.delete_media(remote=True, timestamp=1234) == 4
    assert media.delete_media(keep_profiles=False) == []

    assert seen[0] == ("/_synapse/admin/v1/purge_media_cache", {"before_ts": "5555"})
    assert seen[1] == ("/_synapse/admin/v1/purge_media_cache", {"before_ts": "1234"})
    assert seen[2] == (
        "/_synapse/admin/v1/media/delete",
        {"before_ts": "5555", "size_gt": "0", "keep_profiles": "false"},
    )


def test_statistics_uses_order_by_and_handles_errors():
    calls = []

    def handler(request):
        calls.append(dict(request.url.params))
        return make_json_response({"users": [], "total": 0})

    media = make_media(callback=handler)
    res = media.statistics(orderby="media_count", from_ts=0, until_ts=10)
    assert isinstance(res, Contents)
    assert calls[0]["dir"] == "f"
    assert calls[0]["order_by"] == "media_count"
    assert calls[0]["from_ts"] == "0"
    assert calls[0]["until_ts"] == "10"

    media.statistics(forward=False)
    assert calls[1]["dir"] == "b"

    media.statistics(_dir="b")
    assert calls[2]["dir"] == "b"

    with pytest.raises(ValueError):
        media.statistics(_dir="x")


def test_delete_media_by_user_validation_and_safe_params():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path, dict(request.url.params)))
        return make_json_response({"deleted_media": ["m1"], "total": 1})

    media = make_media(callback=handler)
    res = media.delete_media_by_user("alice")
    assert isinstance(res, Contents) and res == ["m1"]
    assert calls[0][0] == "DELETE"
    assert calls[0][1] == "/_synapse/admin/v1/users/@alice:example.com/media"
    assert "dir" not in calls[0][2]
    assert "order_by" not in calls[0][2]

    media.delete_media_by_user("alice", order_by="created_ts", _dir="f")
    assert calls[1][2]["order_by"] == "created_ts"
    assert calls[1][2]["dir"] == "f"

    with pytest.raises(ValueError):
        media.delete_media_by_user("alice", order_by="created_ts&foo=bar")
    with pytest.raises(TypeError):
        media.delete_media_by_user("alice", order_by=123)
    with pytest.raises(ValueError):
        media.delete_media_by_user("alice", _dir="invalid")


def test_new_media_and_statistics_endpoints():
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path, dict(request.url.params)))
        if request.url.path == "/_synapse/admin/v1/media/remote.org/abc123":
            return make_json_response({"media_info": {"media_id": "abc123", "media_origin": "remote.org"}})
        if request.url.path == "/_synapse/admin/v1/media/quarantine_changes":
            return make_json_response({"next_batch": 5, "changes": [{"media_id": "abc123", "quarantined": True}]})
        if request.url.path == "/_synapse/admin/v1/statistics/database/rooms":
            return make_json_response({"rooms": [{"room_id": "!r:example.com", "estimated_size": 100}]})
        return make_json_response({}, status_code=404)

    media = make_media(callback=handler)
    assert media.query_media("remote.org", "mxc://remote.org/abc123")["media_id"] == "abc123"
    assert media.quarantine_changes(2)["next_batch"] == 5
    assert media.largest_rooms() == [{"room_id": "!r:example.com", "estimated_size": 100}]
    assert media.database_rooms() == [{"room_id": "!r:example.com", "estimated_size": 100}]
    assert calls[1][2] == {"from": "2"}


def test_media_error_and_suppression():
    def err_handler(request):
        return make_json_response(ERR_BODY, status_code=404)

    media = make_media(suppress_exception=False, callback=err_handler)
    with pytest.raises(SynapseException):
        media.statistics()
    with pytest.raises(SynapseException):
        media.delete_local_media_by_condition(timestamp=100)
    with pytest.raises(SynapseException):
        media.query_media("example.com", "abc")
    with pytest.raises(SynapseException):
        media.quarantine_changes()
    with pytest.raises(SynapseException):
        media.largest_rooms()
    with pytest.raises(SynapseException):
        media.list_media("!r:example.com")
    with pytest.raises(SynapseException):
        media.quarantine_id("abc")
    with pytest.raises(SynapseException):
        media.quarantine_room("!r:example.com")
    with pytest.raises(SynapseException):
        media.quarantine_user("alice")
    with pytest.raises(SynapseException):
        media.quarantine_remove("abc")
    with pytest.raises(SynapseException):
        media.protect_media("abc")
    with pytest.raises(SynapseException):
        media.unprotect_media("abc")
    with pytest.raises(SynapseException):
        media.delete_local_media("abc")
    with pytest.raises(SynapseException):
        media.delete_media_by_user("alice")

    suppressed = make_media(suppress_exception=True, callback=err_handler)
    assert suppressed.statistics() == (False, ERR_BODY)
    assert suppressed.delete_local_media_by_condition(timestamp=100) == (False, ERR_BODY)
    assert suppressed.query_media("example.com", "abc") == (False, ERR_BODY)
    assert suppressed.quarantine_changes() == (False, ERR_BODY)
    assert suppressed.largest_rooms() == (False, ERR_BODY)
    assert suppressed.list_media("!r:example.com") == (False, ERR_BODY)
    assert suppressed.quarantine_id("abc") == (False, ERR_BODY)
    assert suppressed.quarantine_room("!r:example.com") == (False, ERR_BODY)
    assert suppressed.quarantine_user("alice") == (False, ERR_BODY)
    assert suppressed.quarantine_remove("abc") == (False, ERR_BODY)
    assert suppressed.protect_media("abc") == (False, ERR_BODY)
    assert suppressed.unprotect_media("abc") == (False, ERR_BODY)
    assert suppressed.delete_local_media("abc") == (False, ERR_BODY)
    assert suppressed.delete_media_by_user("alice") == (False, ERR_BODY)


def test_media_path_quoting_and_list_delete():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path))
        if raw_path.endswith("/media") and request.method == "GET":
            return make_json_response({"local": [], "remote": []})
        if "/media/quarantine/" in raw_path or "/media/unquarantine/" in raw_path:
            return make_json_response({})
        if raw_path.endswith("/media/quarantine"):
            return make_json_response({"num_quarantined": 1})
        if "/protect/" in raw_path or "/unprotect/" in raw_path:
            return make_json_response({})
        if request.method == "DELETE":
            return make_json_response({"deleted_media": ["id/1", "id#2"] if "id%232" in raw_path else ["id/1"]})
        return make_json_response({})

    media = make_media(callback=handler)
    media.list_media("!room/1:example.com")
    media.quarantine_id("id?a=b", server_name="srv:8448")
    media.quarantine_room("!room#1:example.com")
    media.quarantine_user("@alice/1:example.com")
    media.quarantine_remove("id#1", server_name="srv:8448")
    media.protect_media("id%1")
    media.unprotect_media("id 1")
    deleted = media.delete_media(["mxc://example.com/id1", "mxc://example.com/id2"])

    assert calls[0] == ("GET", "/_synapse/admin/v1/room/%21room%2F1%3Aexample.com/media")
    assert calls[1] == ("POST", "/_synapse/admin/v1/media/quarantine/srv%3A8448/id%3Fa%3Db")
    assert calls[2] == ("POST", "/_synapse/admin/v1/room/%21room%231%3Aexample.com/media/quarantine")
    assert calls[3] == ("POST", "/_synapse/admin/v1/user/%40alice%2F1%3Aexample.com/media/quarantine")
    assert calls[4] == ("POST", "/_synapse/admin/v1/media/unquarantine/srv%3A8448/id%231")
    assert calls[5] == ("POST", "/_synapse/admin/v1/media/protect/id%251")
    assert calls[6] == ("POST", "/_synapse/admin/v1/media/unprotect/id%201")
    assert calls[7] == ("DELETE", "/_synapse/admin/v1/media/example.com/id1")
    assert calls[8] == ("DELETE", "/_synapse/admin/v1/media/example.com/id2")
    assert isinstance(deleted, list)


def test_media_delete_validation_and_empty_deleted_media():
    def handler(request):
        return make_json_response({"deleted_media": []})

    media = make_media(callback=handler)
    assert media.delete_local_media("m1") is False

    with pytest.raises(ValueError):
        media.delete_media()
    with pytest.raises(ValueError):
        media.delete_media(mediaid="m1", remote=True)
    with pytest.raises(ValueError):
        media.delete_media(remote=True, size_gt=10)
    with pytest.raises(ValueError):
        media.delete_media(remote=True, keep_profiles=False)
    with pytest.raises(ValueError):
        media.delete_media(mediaid="", timestamp=1234)
    with pytest.raises(ValueError):
        media.delete_media(mediaid=[], timestamp=1234)
    with pytest.raises(TypeError):
        media.delete_local_media_by_condition(size_gt="10")
    with pytest.raises(TypeError):
        media.delete_local_media_by_condition(size_gt=True)
    with pytest.raises(ValueError):
        media.delete_local_media_by_condition(size_gt=-1)
