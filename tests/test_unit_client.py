import httpx
import pytest
from synapse_admin.base import SynapseException
from synapse_admin.client import ClientAPI
from conftest import attach_mock_transport, make_json_response, request_json


def make_client(suppress_exception=False, callback=None):
    client = ClientAPI("example.com", 443, "tok", "https://", suppress_exception=suppress_exception)
    if callback is not None:
        attach_mock_transport(client, callback)
    return client


def test_client_base_path_v3():
    assert ClientAPI.BASE_PATH == "/_matrix/client/v3"


def test_client_room_and_upload_paths():
    calls = []

    def handler(request):
        body = request.content if request.url.path.endswith("/upload") else request_json(request)
        calls.append((request.method, request.url.path, body))
        if request.url.path.endswith("/createRoom"):
            return make_json_response({"room_id": "!new:example.com"})
        if request.url.path.endswith("/leave"):
            return make_json_response({})
        if request.url.path.endswith("/upload"):
            return make_json_response({"content_uri": "mxc://example.com/id1"})
        return make_json_response({}, status_code=404)

    client = make_client(callback=handler)
    assert client.client_create(name="Test", encrypted=False) == "!new:example.com"
    assert client.client_leave("!new:example.com") is True
    mxc, mime = client.client_upload_attachment(b"\xff\xd8jpegdata")
    assert mxc == "mxc://example.com/id1"
    assert mime == "image/jpeg"

    assert calls[0][0] == "POST" and calls[0][1] == "/_matrix/client/v3/createRoom"
    assert calls[1][0] == "POST" and calls[1][1] == "/_matrix/client/v3/rooms/!new:example.com/leave"
    assert calls[2][0] == "POST" and calls[2][1] == "/_matrix/media/v3/upload"


def test_admin_login_uses_v3(monkeypatch):
    seen = {}

    def fake_post(self, url, json=None, **kwargs):
        seen["url"] = url
        seen["json"] = json
        return httpx.Response(status_code=200, json={"access_token": "syt_test"})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    token = ClientAPI.admin_login("https://", "example.com", 443, "alice", "pw", no_admin=True)
    assert token == "syt_test"
    assert seen["url"] == "https://example.com:443/_matrix/client/v3/login"
    assert seen["json"] == {
        "identifier": {"type": "m.id.user", "user": "alice"},
        "type": "m.login.password",
        "password": "pw",
        "initial_device_display_name": "matrix-synapse-admin",
    }


def test_client_methods_handle_non_json_errors():
    def bad_gateway(request):
        return httpx.Response(status_code=502, text="<html>502 Bad Gateway</html>")

    client = make_client(suppress_exception=False, callback=bad_gateway)
    for fn in (
        lambda: client.client_create_room(name="x"),
        lambda: client.client_leave_room("!r:example.com"),
        lambda: client.client_upload_attachment(b"data"),
    ):
        with pytest.raises(SynapseException) as exc:
            fn()
        assert exc.value.code == "HTTP_502"

    expected = (False, {"errcode": "HTTP_502", "error": "<html>502 Bad Gateway</html>"})
    suppressed = make_client(suppress_exception=True, callback=bad_gateway)
    assert suppressed.client_create_room(name="x") == expected
    assert suppressed.client_leave_room("!r:example.com") == expected
    assert suppressed.client_upload_attachment(b"data") == expected
