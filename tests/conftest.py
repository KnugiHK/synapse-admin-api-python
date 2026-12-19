import json
import httpx
from synapse_admin.base import Client


def attach_mock_transport(handler, callback):
    """Attach an httpx.MockTransport to a synapse_admin handler's HTTPConnection."""
    client = Client(
        headers=handler.header,
        transport=httpx.MockTransport(callback),
    )
    handler.connection.conn = client
    handler.connection.method_map = {
        "GET": client.get,
        "POST": client.post,
        "PUT": client.put,
        "DELETE": client.delete,
    }
    return handler


def make_json_response(payload, status_code=200):
    return httpx.Response(status_code=status_code, json=payload)


def request_json(request):
    if not request.content:
        return None
    return json.loads(request.content.decode("utf-8"))
