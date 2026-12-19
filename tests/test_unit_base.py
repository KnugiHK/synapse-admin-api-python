import pytest
from synapse_admin.base import Admin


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


def test_validate_room_or_alias():
    admin = make_admin()
    assert admin.validate_room_or_alias("abc") == "!abc:example.com"
    assert admin.validate_room_or_alias("!abc") == "!abc:example.com"
    assert admin.validate_room_or_alias("!abc:remote.org") == "!abc:remote.org"
    assert admin.validate_room_or_alias("#alias:remote.org") == "#alias:remote.org"
    assert admin.validate_room_or_alias("#alias") == "#alias:example.com"
    with pytest.raises(ValueError):
        admin.validate_room_or_alias("")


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
