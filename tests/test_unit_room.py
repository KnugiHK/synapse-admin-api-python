import json
import pytest
from synapse_admin import Room
from synapse_admin.base import Contents, SynapseException
from conftest import attach_mock_transport, make_json_response


ERR_BODY = {"errcode": "M_NOT_FOUND", "error": "Room not found"}


def make_room(suppress_exception=False, callback=None):
    room = Room("example.com", 443, "tok", "https://", suppress_exception=suppress_exception)
    if callback is not None:
        attach_mock_transport(room, callback)
    return room


def test_room_order_and_removed_methods():
    room = make_room()
    assert "alphabetical" in Room.order
    assert "size" in Room.order
    assert not hasattr(room, "delete_old")
    assert not hasattr(room, "purge_room")
    assert not hasattr(room, "shutdown_room")


def test_room_lists_filters_and_default_dir():
    calls = []

    def handler(request):
        calls.append((request.url.path, dict(request.url.params)))
        return make_json_response({
            "rooms": [{"room_id": "!r:example.com"}],
            "total_rooms": 1,
            "offset": 0,
            "next_batch": 1,
            "prev_batch": 0,
        })

    room = make_room(callback=handler)
    res = room.lists()
    assert isinstance(res, Contents)
    assert res.next == 1
    assert res.prev == 0
    assert res.offset == 0
    assert calls[0][1]["dir"] == "f"

    room.lists(recent_first=True, public_rooms=True, empty_rooms=False, orderby="name")
    assert calls[1][1]["dir"] == "b"
    assert calls[1][1]["public_rooms"] == "true"
    assert calls[1][1]["empty_rooms"] == "false"
    assert calls[1][1]["order_by"] == "name"

    room.lists(_dir="b", orderby="alphabetical")
    assert calls[2][1]["dir"] == "b"
    assert calls[2][1]["order_by"] == "alphabetical"

    room.lists(orderby="size")
    assert calls[3][1]["order_by"] == "size"

    with pytest.raises(ValueError):
        room.lists(_dir="x")
    with pytest.raises(ValueError):
        room.lists(orderby="nonexistent")


def test_room_get_state_with_type():
    calls = []

    def handler(request):
        calls.append(dict(request.url.params))
        return make_json_response({"state": [{"type": "m.room.name"}]})

    room = make_room(callback=handler)
    assert room.get_state("!r:example.com") == [{"type": "m.room.name"}]
    assert room.get_state("!r:example.com", type="m.room.name") == [{"type": "m.room.name"}]
    assert calls[0] == {}
    assert calls[1] == {"type": "m.room.name"}


def test_room_or_alias_endpoints():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii")
        calls.append((request.method, raw_path))
        if request.method == "GET":
            return make_json_response({"results": [], "count": 0})
        if request.method == "DELETE":
            return make_json_response({"deleted": 3})
        return make_json_response({})

    room = make_room(callback=handler)
    assert room.set_admin("#alias:remote.org", "alice") is True
    assert room.forward_extremities_check("#alias:remote.org") == []
    assert room.forward_extremities_delete("!room:remote.org") == 3

    assert calls[0] == ("POST", "/_synapse/admin/v1/rooms/%23alias%3Aremote.org/make_room_admin")
    assert calls[1] == ("GET", "/_synapse/admin/v1/rooms/%23alias%3Aremote.org/forward_extremities")
    assert calls[2] == ("DELETE", "/_synapse/admin/v1/rooms/%21room%3Aremote.org/forward_extremities")


def test_room_new_endpoints():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path, dict(request.url.params)))
        if raw_path.endswith("/messages"):
            return make_json_response({"chunk": [], "start": "s1", "end": "e1", "state": []})
        if raw_path.endswith("/timestamp_to_event"):
            return make_json_response({"event_id": "$ev:example.com", "origin_server_ts": 1234})
        if raw_path.endswith("/hierarchy"):
            return make_json_response({"rooms": [], "next_batch": "nb"})
        return make_json_response({})

    room = make_room(callback=handler)
    msgs = room.messages("!r:example.com", "s1", to="e2", limit=5, filter={"types": ["m.room.message"]}, _dir="b")
    assert msgs["start"] == "s1"
    ts_ev = room.timestamp_to_event("!r:example.com", 1234, _dir="b")
    assert ts_ev["event_id"] == "$ev:example.com"
    hier = room.hierarchy("!r:example.com", _from="tok", limit=20, max_depth=2)
    assert hier["next_batch"] == "nb"

    assert calls[0][1] == "/_synapse/admin/v1/rooms/%21r%3Aexample.com/messages"
    assert calls[0][2]["from"] == "s1"
    assert calls[0][2]["to"] == "e2"
    assert calls[0][2]["limit"] == "5"
    assert calls[0][2]["dir"] == "b"
    assert json.loads(calls[0][2]["filter"]) == {"types": ["m.room.message"]}
    assert calls[1][1] == "/_synapse/admin/v1/rooms/%21r%3Aexample.com/timestamp_to_event"
    assert calls[1][2] == {"ts": "1234", "dir": "b"}
    assert calls[2][1] == "/_synapse/admin/v1/rooms/%21r%3Aexample.com/hierarchy"
    assert calls[2][2] == {"from": "tok", "limit": "20", "max_depth": "2"}


def test_room_error_and_suppression():
    def err_handler(request):
        return make_json_response(ERR_BODY, status_code=404)

    room = make_room(suppress_exception=False, callback=err_handler)
    with pytest.raises(SynapseException):
        room.messages("!r:example.com", "s1")
    with pytest.raises(SynapseException):
        room.timestamp_to_event("!r:example.com", 100)
    with pytest.raises(SynapseException):
        room.hierarchy("!r:example.com")
    with pytest.raises(SynapseException):
        room.forward_extremities_check("!r:example.com")

    suppressed = make_room(suppress_exception=True, callback=err_handler)
    assert suppressed.messages("!r:example.com", "s1") == (False, ERR_BODY)
    assert suppressed.timestamp_to_event("!r:example.com", 100) == (False, ERR_BODY)
    assert suppressed.hierarchy("!r:example.com") == (False, ERR_BODY)
    assert suppressed.forward_extremities_check("!r:example.com") == (False, ERR_BODY)
    assert suppressed.details("!r:example.com") == (False, ERR_BODY)
    assert suppressed.list_members("!r:example.com") == (False, ERR_BODY)
    assert suppressed.delete("!r:example.com") == (False, ERR_BODY)
    assert suppressed.block("!r:example.com") == (False, ERR_BODY)
    assert suppressed.block_status("!r:example.com") == (False, ERR_BODY)


def test_room_delete_force_purge():
    from conftest import request_json
    bodies = []

    def handler(request):
        bodies.append(request_json(request))
        return make_json_response({"kicked_users": [], "failed_to_kick_users": [], "local_aliases": []})

    room = make_room(callback=handler)
    room.delete("!r:example.com")
    room.delete("!r:example.com", force_purge=True)
    assert "force_purge" not in bodies[0]
    assert bodies[1]["force_purge"] is True


def test_room_older_methods_quote_paths():
    calls = []

    def handler(request):
        raw_path = request.url.raw_path.decode("ascii").split("?")[0]
        calls.append((request.method, raw_path))
        if raw_path.endswith("/members"):
            return make_json_response({"members": [], "total": 0})
        if raw_path.endswith("/state"):
            return make_json_response({"state": []})
        if raw_path.endswith("/delete_status"):
            return make_json_response({"results": []})
        if raw_path.endswith("/block"):
            return make_json_response({"block": True})
        if request.method == "DELETE":
            return make_json_response({"delete_id": "d1"})
        return make_json_response({})

    room = make_room(callback=handler)
    room.details("!r#1:example.com")
    room.list_members("!r#1:example.com")
    room.delete("!r#1:example.com")
    room.get_state("!r#1:example.com")
    room.event_context("!r#1:example.com", "$ev/1:example.com")
    room.delete_async("!r#1:example.com")
    room.delete_status_room("!r#1:example.com")
    room.delete_status_id("del/1")
    room.block("!r#1:example.com")
    room.block_status("!r#1:example.com")

    assert calls[0] == ("GET", "/_synapse/admin/v1/rooms/%21r%231%3Aexample.com")
    assert calls[1] == ("GET", "/_synapse/admin/v1/rooms/%21r%231%3Aexample.com/members")
    assert calls[2] == ("DELETE", "/_synapse/admin/v1/rooms/%21r%231%3Aexample.com")
    assert calls[3] == ("GET", "/_synapse/admin/v1/rooms/%21r%231%3Aexample.com/state")
    assert calls[4] == ("GET", "/_synapse/admin/v1/rooms/%21r%231%3Aexample.com/context/%24ev%2F1%3Aexample.com")
    assert calls[5] == ("DELETE", "/_synapse/admin/v2/rooms/%21r%231%3Aexample.com")
    assert calls[6] == ("GET", "/_synapse/admin/v2/rooms/%21r%231%3Aexample.com/delete_status")
    assert calls[7] == ("GET", "/_synapse/admin/v2/rooms/delete_status/del%2F1")
    assert calls[8] == ("PUT", "/_synapse/admin/v1/rooms/%21r%231%3Aexample.com/block")
    assert calls[9] == ("GET", "/_synapse/admin/v1/rooms/%21r%231%3Aexample.com/block")


def test_room_block_status_include_user():
    def handler(request):
        return make_json_response({"block": True, "user_id": "@admin:example.com"})

    room = make_room(callback=handler)
    assert room.block_status("!r:example.com") is True
    assert room.block_status("!r:example.com", include_user=True) == {
        "block": True,
        "user_id": "@admin:example.com",
    }
