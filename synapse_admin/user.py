"""MIT License

Copyright (c) 2020 Knugi

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""

import hashlib
import hmac
from synapse_admin.base import (
    Admin, SynapseException, Utility, Contents, USER_MEDIA_ORDER
)
from typing import Union, Tuple

_UNSET = object()


class User(Admin):
    """
    Wapper class for admin API for user management

    Reference:
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/account_validity.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/room_membership.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/register_api.md
        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/registration_tokens.md
    """

    ORDER = ("name", "is_guest", "admin", "user_type", "deactivated",
             "shadow_banned", "displayname", "avatar_url", "creation_ts",
             "last_seen_ts")
    MEDIA_ORDER = USER_MEDIA_ORDER

    def __init__(
        self,
        server_addr: str = None,
        server_port: int = 443,
        access_token: str = None,
        server_protocol: str = None,
        suppress_exception: bool = False
    ):
        super().__init__(
            server_addr,
            server_port,
            access_token,
            server_protocol,
            suppress_exception
        )
        self.devices = _Device(
            self.server_addr,
            self.connection,
            suppress_exception
        )
        self.registration_tokens = _RegistrationTokens(
            self.server_addr,
            self.connection,
            suppress_exception
        )
        self._create_alias()

    def _create_alias(self) -> None:
        """Create alias for some methods"""
        self.creates = self.create = self.create_modify  # For compatibility
        self.modify = self.create_modify
        self.details = self.query

    def _build_list_params(
        self,
        offset: int,
        limit: int,
        userid: str,
        name: str,
        guests: bool,
        deactivated: bool,
        order_by: str,
        _dir: str,
        admins: bool,
        not_user_type: Union[str, list],
        locked: bool
    ) -> list:
        if _dir not in ("f", "b"):
            raise ValueError("Argument '_dir' must be 'f' or 'b'")
        params = [
            ("from", offset),
            ("limit", limit),
            ("guests", Utility.get_bool(guests)),
            ("dir", _dir),
        ]
        if deactivated is not None:
            params.append(("deactivated", Utility.get_bool(deactivated)))
        if userid is not None:
            params.append(("user_id", self.validate_username(userid)))
        if name is not None:
            params.append(("name", name))
        if order_by is not None:
            if order_by not in User.ORDER:
                raise ValueError(
                    "Argument 'order_by' must be included in User.ORDER, "
                    "for details please read the documentation."
                )
            params.append(("order_by", order_by))
        if admins is not None:
            params.append(("admins", Utility.get_bool(admins)))
        if not_user_type is not None:
            if isinstance(not_user_type, str):
                params.append(("not_user_type", not_user_type))
            elif isinstance(not_user_type, (list, tuple)):
                for ut in not_user_type:
                    params.append(("not_user_type", ut))
            else:
                raise TypeError("Argument 'not_user_type' must be str or list")
        if locked is not None:
            params.append(("locked", Utility.get_bool(locked)))
        return params

    def lists(
        self,
        offset: int = 0,
        limit: int = 100,
        userid: str = None,
        name: str = None,
        guests: bool = True,
        deactivated: bool = False,
        order_by: str = None,
        _dir: str = "f",
        admins: bool = None,
        not_user_type: Union[str, list] = None,
        locked: bool = None
    ) -> Contents:
        """List all local users (V2)

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-accounts-v2

        Args:
            offset (int, optional): equivalent to "from". Defaults to 0. # noqa: E501
            limit (int, optional): equivalent to "limit". Defaults to 100.
            userid (str, optional): equivalent to "user_id". Defaults to None.
            name (str, optional): equivalent to "name". Defaults to None.
            guests (bool, optional): equivalent to "guests". Defaults to True.
            deactivated (bool, optional): equivalent to "deactivated". Defaults to False. # noqa: E501
            order_by (str, optional): equivalent to "order_by". Defaults to None.
            _dir (str, optional): equivalent to "dir". Defaults to "f".
            admins (bool, optional): equivalent to "admins". Defaults to None.
            not_user_type (Union[str, list], optional): exclude user types (repeatable). Defaults to None. # noqa: E501
            locked (bool, optional): equivalent to "locked" (Synapse 1.93+). Defaults to None. # noqa: E501

        Returns:
            Contents: list of users
        """
        params = self._build_list_params(
            offset, limit, userid, name, guests, deactivated,
            order_by, _dir, admins, not_user_type, locked
        )
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/users", 2),
            params=params
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(
                data["users"],
                data["total"],
                data.get("next_token", None)
            )
        return self._handle_error(resp)

    def lists_v3(
        self,
        offset: int = 0,
        limit: int = 100,
        userid: str = None,
        name: str = None,
        guests: bool = True,
        deactivated: bool = None,
        order_by: str = None,
        _dir: str = "f",
        admins: bool = None,
        not_user_type: Union[str, list] = None,
        locked: bool = None
    ) -> Contents:
        """List all local users (V3)

        Unlike V2, `deactivated` is a tri-state filter: True returns only
        deactivated users, False excludes them, and None does not filter.

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-accounts-v3

        Args:
            offset (int, optional): equivalent to "from". Defaults to 0. # noqa: E501
            limit (int, optional): equivalent to "limit". Defaults to 100.
            userid (str, optional): equivalent to "user_id". Defaults to None.
            name (str, optional): equivalent to "name". Defaults to None.
            guests (bool, optional): equivalent to "guests". Defaults to True.
            deactivated (bool, optional): tri-state filter for deactivated users. Defaults to None. # noqa: E501
            order_by (str, optional): equivalent to "order_by". Defaults to None.
            _dir (str, optional): equivalent to "dir". Defaults to "f".
            admins (bool, optional): equivalent to "admins". Defaults to None.
            not_user_type (Union[str, list], optional): exclude user types (repeatable). Defaults to None. # noqa: E501
            locked (bool, optional): equivalent to "locked" (Synapse 1.93+). Defaults to None. # noqa: E501

        Returns:
            Contents: list of users
        """
        params = self._build_list_params(
            offset, limit, userid, name, guests, deactivated,
            order_by, _dir, admins, not_user_type, locked
        )
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/users", 3),
            params=params
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(
                data["users"],
                data["total"],
                data.get("next_token", None)
            )
        return self._handle_error(resp)

    def create_modify(
        self,
        userid: str,
        *,
        password: str = None,
        displayname: str = None,
        threepids: list = None,
        avatar_url: str = None,
        admin: bool = None,
        deactivated: bool = None,
        external_ids: list = None,
        user_type: Union[str, None] = "",
        logout: bool = None,
        locked: bool = None
    ) -> bool:
        """Create or modify a user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#create-or-modify-account

        Args:
            userid (str): The user id of the user
            password (str, optional): equivalent to "password". Defaults to None. # noqa: E501
            displayname (str, optional): equivalent to "displayname". Pass "" to clear. Defaults to None.
            threepids (list, optional): equivalent to "threepids". Pass [] to clear. Defaults to None.
            avatar_url (str, optional): equivalent to "avatar_url". Pass "" to clear. Defaults to None.
            admin (bool, optional): equivalent to "admin". Defaults to None.
            deactivated (bool, optional): equivalent to "deactivated". Defaults to None.
            external_ids (list, optional): equivalent to "external_ids". Pass [] to clear. Defaults to None.
            user_type (Union[str, None], optional): equivalent to "user_type", empty str to leave unchanged, None to clear. Defaults to "".
            logout (bool, optional): equivalent to "logout_devices". Defaults to None.
            locked (bool, optional): equivalent to "locked". Defaults to None.

        Returns:
            bool: The creation or modification of user is successful or not
        """
        body = {}
        if password is not None:
            if not isinstance(password, str):
                raise TypeError(
                    f"Argument 'password' must be a str not a {type(password)}"
                )
            if password == "":
                raise ValueError("Argument 'password' must be a non-empty string")
            body["password"] = password
        for key, val in (
            ("displayname", displayname),
            ("threepids", threepids),
            ("avatar_url", avatar_url),
            ("external_ids", external_ids),
        ):
            if val is not None:
                body[key] = val
        for key, val in (
            ("admin", admin),
            ("deactivated", deactivated),
            ("logout_devices", logout),
            ("locked", locked),
        ):
            if val is not None:
                if not isinstance(val, bool):
                    raise TypeError(
                        f"Argument '{key}' must be a bool not a {type(val)}"
                    )
                body[key] = val
        if user_type != "":
            body["user_type"] = user_type

        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(f"/users/{encoded_user}", 2),
            json=body
        )
        if resp.status_code == 200 or resp.status_code == 201:
            return True
        return self._handle_error(resp)

    def query(self, userid: str) -> dict:
        """Query a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#query-user-account

        Args:
            userid (str): the user you want to query

        Returns:
            dict: account information
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}", 2)
        )
        if resp.status_code == 200 or resp.status_code == 201:
            return resp.json()
        return self._handle_error(resp)

    def active_sessions(self, userid: str) -> list:
        """Query a user for their current sessions

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#query-current-sessions-for-a-user

        Args:
            userid (str): the user you want to query

        Returns:
            list: list of sessions
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/whois/{encoded_user}", 1)
        )
        if resp.status_code == 200:
            data = resp.json()["devices"][""]
            return data["sessions"][0]["connections"]
        return self._handle_error(resp)

    def deactivate(self, userid: str, erase: bool = False) -> bool:
        """Deactivate a user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#deactivate-account

        Args:
            userid (str): the account you want to deactivate
            erase (bool, optional): whether to erase all information related to the user. Defaults to False. # noqa: E501

        Returns:
            bool: True on HTTP 200, or (False, error_dict) when suppressed
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/deactivate/{encoded_user}", 1),
            json={"erase": erase}
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def suspend(self, userid: str, suspend: bool = True) -> bool:
        """Suspend or unsuspend a user account

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#suspendunsuspend-account

        Args:
            userid (str): the user account to suspend or unsuspend
            suspend (bool, optional): True to suspend, False to unsuspend. Defaults to True. # noqa: E501

        Returns:
            bool: True on HTTP 200, or (False, error_dict) when suppressed
        """
        if not isinstance(suspend, bool):
            raise TypeError(
                "Argument 'suspend' must be a "
                f"bool not a {type(suspend)}"
            )
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(f"/suspend/{encoded_user}", 1),
            json={"suspend": suspend}
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def reactivate(self, userid: str, password: str = None) -> bool:
        """Reactivate a deactivated account

        Args:
            userid (str): the account you want to reactivate
            password (str, optional): a new password for the account. Defaults to None. # noqa: E501

        Returns:
            bool: success or not
        """
        if password is None:
            password = Utility.get_password()
        if not isinstance(password, str):
            raise TypeError(
                "Argument 'password' should be a "
                f"string but not {type(password)}"
            )
        return self.modify(userid, password=password, deactivated=False)

    def reset_password(
        self,
        userid: str,
        password: str = None,
        logout: bool = True
    ) -> bool:
        """Reset a user password

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#reset-password

        Args:
            userid (str): the account you want to reset their password
            password (str, optional): the new password. Defaults to None.
            logout (bool, optional): whether or not to logout all current devices. Defaults to True. # noqa: E501

        Returns:
            bool: success or not
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        if password is None:
            password = Utility.get_password()
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/reset_password/{encoded_user}", 1),
            json={"new_password": password, "logout_devices": logout}
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def is_admin(self, userid: str) -> bool:
        """To see if a user is a server admin

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#get-whether-a-user-is-a-server-administrator-or-not

        Args:
            userid (str): the user you want to query

        Returns:
            bool: is or is not an admin
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/admin", 1)
        )
        if resp.status_code == 200:
            return resp.json()["admin"]
        return self._handle_error(resp)

    def set_admin(
        self,
        userid: str,
        activate: bool = None
    ) -> Tuple[bool, bool]:
        """Set or revoke server admin role for a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#change-whether-a-user-is-a-server-administrator-or-not

        Args:
            userid (str): the user you want to set or revoke
            activate (bool, optional): True to set as admin, False to revoke their admin, leave None to let the program decide. Defaults to None. # noqa: E501

        Returns:
            Tuple[bool, bool]: success or not, is the user admin or not now
        """
        if activate is None:
            activate = not self.is_admin(userid)
        elif not isinstance(activate, bool):
            raise TypeError(
                "Argument 'activate' only accept "
                f"boolean but not {type(activate)}."
            )
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(f"/users/{encoded_user}/admin", 1),
            json={"admin": activate}
        )
        if resp.status_code == 200:
            # TBD: whether or not to return both action status and admin status
            return True, activate
        return self._handle_error(resp)

    def memberships(self, userid: str) -> dict:
        """List all room memberships of a user (join, leave, invite, knock, etc.)

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-room-memberships-of-a-user

        Args:
            userid (str): the user you want to query

        Returns:
            dict: mapping of room_id to membership state
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/memberships", 1)
        )
        if resp.status_code == 200:
            return resp.json()["memberships"]
        return self._handle_error(resp)

    def joined_room(self, userid: str) -> Contents:
        """Query the room a user joined

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-joined-rooms-of-a-user

        Args:
            userid (str): the user you want to query

        Returns:
            Contents: list of joined_room
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/joined_rooms", 1)
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(data["joined_rooms"], data["total"])
        return self._handle_error(resp)

    def sent_invite_count(self, userid: str, from_ts: int) -> int:
        """Get the number of invites sent by a user after a given timestamp

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#get-the-number-of-invites-sent-by-the-user

        Args:
            userid (str): the user you want to query
            from_ts (int): timestamp in milliseconds since Unix epoch

        Returns:
            int: number of invites sent
        """
        if isinstance(from_ts, bool) or not isinstance(from_ts, int):
            raise TypeError(
                "Argument 'from_ts' must be an "
                f"int not a {type(from_ts)}"
            )
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/sent_invite_count", 1),
            params={"from_ts": from_ts}
        )
        if resp.status_code == 200:
            return resp.json()["invite_count"]
        return self._handle_error(resp)

    def cumulative_joined_room_count(self, userid: str, from_ts: int) -> int:
        """Get the cumulative number of rooms a user has joined after a given timestamp

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#get-the-cumulative-number-of-rooms-a-user-has-joined-after-a-given-timestamp

        Args:
            userid (str): the user you want to query
            from_ts (int): timestamp in milliseconds since Unix epoch

        Returns:
            int: cumulative joined room count
        """
        if isinstance(from_ts, bool) or not isinstance(from_ts, int):
            raise TypeError(
                "Argument 'from_ts' must be an "
                f"int not a {type(from_ts)}"
            )
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(
                f"/users/{encoded_user}/cumulative_joined_room_count",
                1
            ),
            params={"from_ts": from_ts}
        )
        if resp.status_code == 200:
            return resp.json()["cumulative_joined_room_count"]
        return self._handle_error(resp)

    def join_room(self, userid: str, roomid: str) -> bool:
        """Force an user to join a room

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/room_membership.md

        Args:
            userid (str): the user you want to add to the room
            roomid (str): the room ID or alias you want to add the user into

        Returns:
            bool: success or not
        """
        userid = self.validate_username(userid)
        roomid = self.validate_room_or_alias(roomid)
        encoded_room = self.quote_path(roomid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/join/{encoded_room}", 1),
            json={"user_id": userid}
        )
        if resp.status_code == 200:
            data = resp.json()
            return "room_id" in data
        return self._handle_error(resp)

    def validity(
        self,
        userid: str,
        expiration: int = None,
        enable_renewal_emails: bool = True
    ) -> int:
        """Set an account validity

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/account_validity.md#renew-account

        Args:
            userid (str): the user you want to set
            expiration (int, optional): target expiration timestamp in millisecond. Defaults to None (server default). # noqa: E501
            enable_renewal_emails (bool, optional): enable or disable the renewal email. Defaults to True. # noqa: E501

        Returns:
            int: the new expiration timestamp in millisecond
        """
        if expiration is not None and (
            isinstance(expiration, bool) or not isinstance(expiration, int)
        ):
            raise TypeError(
                "Argument 'expiration' only accept "
                f"int but not {type(expiration)}."
            )

        userid = self.validate_username(userid)
        data = {
            "user_id": userid,
            "enable_renewal_emails": enable_renewal_emails,
        }
        if expiration is not None:
            data["expiration_ts"] = expiration

        resp = self.connection.request(
            "POST",
            self.admin_patterns("/account_validity/validity", 1),
            json=data
        )
        if resp.status_code == 200:
            return resp.json()["expiration_ts"]
        return self._handle_error(resp)

    def register(
        self,
        username: str,
        shared_secret: Union[str, bytes],
        *,
        displayname: str = None,
        password: str = None,
        admin: bool = False,
        user_type: str = None
    ) -> dict:
        """Register a new user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/register_api.md#shared-secret-registration

        Args:
            username (str): the username
            shared_secret (Union[str, bytes]): the shared secret defined in homeserver.yaml # noqa: E501
            displayname (str, optional): the display name for the user. Defaults to None (username). # noqa: E501
            password (str, optional): the password for the user. Defaults to None.
            admin (bool, optional): whether or not to set the user as server admin. Defaults to False. # noqa: E501
            user_type (str, optional): optional Synapse user_type (e.g. "bot", "support"). Defaults to None. # noqa: E501

        Returns:
            dict: a dict including access token and other information of the new account
        """
        nonce = self._get_register_nonce()
        if password is None:
            password = Utility.get_password()
        data = {
            "nonce": nonce,
            "username": username,
            "password": password,
            "admin": admin,
            "mac": self._generate_mac(
                nonce, username, password, shared_secret, admin, user_type
            )
        }
        if displayname is not None:
            data["displayname"] = displayname
        if user_type is not None:
            data["user_type"] = user_type
        resp = self.connection.request(
            "POST",
            self.admin_patterns("/register", 1),
            json=data
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def _get_register_nonce(self) -> str:
        """Get a register nonce

        Returns:
            str: register nonce
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/register", 1)
        )
        if resp.status_code == 200:
            return resp.json()["nonce"]
        return self._handle_error(resp)

    def _generate_mac(
        self,
        nonce: Union[str, bytes],
        user: Union[str, bytes],
        password: Union[str, bytes],
        shared_secret: Union[str, bytes],
        admin: bool = False,
        user_type: Union[str, bytes] = None
    ) -> str:
        """Generate a HMAC for register

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/register_api.md#shared-secret-registration

        Args:
            nonce (Union[str, bytes]): nonce for registation, can be obtained from the homeserver
            user (Union[str, bytes]): the username
            password (Union[str, bytes]): the password
            shared_secret (Union[str, bytes]): shared secret for registation, can be obtained from homeserver.yaml  # noqa: E501
            admin (bool, optional): whether the user is admin or not. Defaults to False.
            user_type (Union[str, bytes], optional): the type of the user. Defaults to None.

        Returns:
            str: HMAC-SHA1 digest in hex
        """
        if isinstance(nonce, str):
            nonce = nonce.encode()
        elif not isinstance(nonce, bytes):
            raise TypeError("Argument nonce must be str or bytes")
        if isinstance(user, str):
            user = user.encode()
        elif not isinstance(user, bytes):
            raise TypeError("Argument user must be str or bytes")
        if isinstance(password, str):
            password = password.encode()
        elif not isinstance(password, bytes):
            raise TypeError("Argument password must be str or bytes")
        if isinstance(shared_secret, str):
            shared_secret = shared_secret.encode()
        elif not isinstance(shared_secret, bytes):
            raise TypeError("Argument shared_secret must be str or bytes")
        if user_type is not None:
            if isinstance(user_type, str):
                user_type = user_type.encode()
            elif not isinstance(user_type, bytes):
                raise TypeError(
                    "Argument user_type must be"
                    "str or bytes or None"
                )

        if admin:
            admin = b"admin"
        else:
            admin = b"notadmin"

        msg = b"%s\x00%s\x00%s\x00%s" % (nonce, user, password, admin)
        if user_type:
            msg += b"\x00%s" % (user_type,)

        digest = hmac.new(
            shared_secret,
            msg,
            digestmod=hashlib.sha1,
        ).hexdigest()

        return digest

    def list_media(
        self,
        userid: str,
        limit: int = 100,
        _from: int = 0,
        order_by: str = None,
        _dir: str = None
    ) -> Contents:
        """list all media sent by the user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-media-uploaded-by-a-user

        Args:
            userid (str): the user you want to query
            limit (int, optional): equivalent to "limit". Defaults to 100.
            _from (int, optional): equivalent to "from". Defaults to 0.
            order_by (str, optional): equivalent to "order_by". Defaults to None. # noqa: E501
            _dir (str, optional): equivalent to "dir" ("f" or "b"). Defaults to None (server default: newest-first when neither order_by nor dir is set). # noqa: E501

        Returns:
            Contents: list of media # noqa: E501
        """
        userid = self.validate_username(userid)
        params = {"limit": limit, "from": _from}
        if _dir is not None:
            if _dir not in ("f", "b"):
                raise ValueError("Argument '_dir' must be 'f' or 'b'")
            params["dir"] = _dir
        if order_by is not None:
            if not isinstance(order_by, str):
                raise TypeError(
                    "Argument 'order_by' must be a "
                    f"str not a {type(order_by)}"
                )
            if order_by not in User.MEDIA_ORDER:
                raise ValueError(
                    "Argument 'order_by' must be included in User.MEDIA_ORDER, "
                    "for details please read the documentation."
                )
            params["order_by"] = order_by
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/media", 1),
            params=params
        )
        if resp.status_code == 200:
            data = resp.json()
            next_token = data.get("next_token", None)
            return Contents(data["media"], data["total"], next_token)
        return self._handle_error(resp)

    def allow_cross_signing_replacement_without_uia(self, userid: str) -> int:
        """Temporarily allow a user to replace their master cross-signing key without UIA

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#allow-replacing-master-cross-signing-key-without-user-interactive-auth

        Args:
            userid (str): the user ID

        Returns:
            int: updatable_without_uia_before_ms timestamp in milliseconds
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(
                f"/users/{encoded_user}/_allow_cross_signing_replacement_without_uia",
                1
            ),
            json={}
        )
        if resp.status_code == 200:
            return resp.json()["updatable_without_uia_before_ms"]
        return self._handle_error(resp)

    def login(self, userid: str, valid_until_ms: int = None) -> str:
        """Login as a user and get their access token

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#login-as-a-user

        Args:
            userid (str): the user you want to login
            valid_until_ms (int, optional): the validity period in millisecond. Defaults to None. # noqa: E501

        Returns:
            str: access token of the user
        """
        if isinstance(valid_until_ms, int):
            data = {"valid_until_ms": valid_until_ms}
        elif valid_until_ms is None:
            data = {}
        else:
            raise TypeError(
                "Argument valid_until_ms must be int "
                f"but not {type(valid_until_ms)}."
            )

        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/users/{encoded_user}/login", 1),
            json=data
        )
        if resp.status_code == 200:
            return resp.json()["access_token"]
        return self._handle_error(resp)

    def get_ratelimit(self, userid: str) -> Union[Tuple[int, int], dict]:
        """Query the ratelimit applied to a user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#get-status-of-ratelimit-override

        Args:
            userid (str): the user you want to query

        Returns:
            Union[Tuple[int, int], dict]: (messages_per_second, burst_count) if overridden,
                or empty dict {} when no override is configured
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(
                f"/users/{encoded_user}/"
                "override_ratelimit",
                1
            )
        )
        if resp.status_code == 200:
            data = resp.json()
            if data == {}:
                return data
            return data["messages_per_second"], data["burst_count"]
        return self._handle_error(resp)

    def set_ratelimit(
        self,
        userid: str,
        mps: int = None,
        bc: int = None
    ) -> Tuple[int, int]:
        """Set the ratelimit applied to a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#set-ratelimit

        Args:
            userid (str): the user you want to set
            mps (int, optional): messages per second. Defaults to None (server default: 0).
            bc (int, optional): burst count. Defaults to None (server default: 0).

        Returns:
            Tuple[int, int]: the current messages per second and burst count
        """
        data = {}
        if mps is not None:
            if isinstance(mps, bool) or not isinstance(mps, int):
                raise TypeError(f"Argument 'mps' must be an int not a {type(mps)}")
            if mps < 0:
                raise ValueError("Argument 'mps' must be a non-negative integer")
            data["messages_per_second"] = mps
        if bc is not None:
            if isinstance(bc, bool) or not isinstance(bc, int):
                raise TypeError(f"Argument 'bc' must be an int not a {type(bc)}")
            if bc < 0:
                raise ValueError("Argument 'bc' must be a non-negative integer")
            data["burst_count"] = bc

        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(
                f"/users/{encoded_user}/"
                "override_ratelimit",
                1
            ),
            json=data
        )
        if resp.status_code == 200:
            data = resp.json()
            return data["messages_per_second"], data["burst_count"]
        return self._handle_error(resp)

    def disable_ratelimit(self, userid: str) -> Tuple[int, int]:
        """Disable the ratelimit applied to a user

        Args:
            userid (str): the user you want to disable their ratelimit

        Returns:
            Tuple[int, int]: the current messages per second and burst count
        """
        return self.set_ratelimit(userid, 0, 0)

    def delete_ratelimit(self, userid: str) -> bool:
        """Delete the ratelimit applied to a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#delete-ratelimit

        Args:
            userid (str): the user you want to delete their ratelimit

        Returns:
            bool: success or not
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(
                f"/users/{encoded_user}/"
                "override_ratelimit",
                1
            )
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def pushers(self, userid: str) -> Contents:
        """list pushers of a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-all-pushers

        Args:
            userid (str): the user you want to query

        Returns:
            Contents: list of pushers
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/pushers", 1)
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(data["pushers"], data["total"])
        return self._handle_error(resp)

    def shadow_ban(self, userid: str) -> bool:
        """Shadow ban a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#controlling-whether-a-user-is-shadow-banned

        Args:
            userid (str): the user you want to shadow ban

        Returns:
            bool: success or not
        """
        print("WARNING! This action may Undermine the TRUST of YOUR USERS.")
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/users/{encoded_user}/shadow_ban", 1)
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def username_available(self, userid: str) -> bool:
        """Check if provided username is available or not

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#check-username-availability

        Args:
            userid (str): the username you want to check

        Returns:
            bool:
                True: the username is available
                False: the username is used
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/username_available", 1),
            params={"username": userid}
        )
        if resp.status_code == 200:
            data = resp.json()
            if "available" in data:
                return data["available"]
        try:
            data = resp.json()
        except ValueError:
            return self._handle_error(resp)
        if data.get("errcode") == "M_USER_IN_USE":
            return False
        return self._handle_error(resp)

    def unshadow_ban(self, userid: str) -> bool:
        """Un-shadow ban a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#controlling-whether-a-user-is-shadow-banned

        Args:
            userid (str): the user you want to un-shadow ban

        Returns:
            bool: success or not
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"/users/{encoded_user}/shadow_ban", 1)
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)
    
    def data(self, userid: str) -> dict:
        """Query the specified user account's data

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#account-data

        Args:
            userid (str): the user to be queried

        Returns:
            dict: a dict containing the account data
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/accountdata", 1)
        )
        if resp.status_code == 200:
            return resp.json()["account_data"]
        return self._handle_error(resp)

    def find_by_external_id(self, provider: str, external_id: str) -> str:
        """Find a user based on their external ID in an auth provider

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#find-a-user-based-on-their-id-in-an-auth-provider

        Args:
            provider (str): authentication provider ID
            external_id (str): user ID from the authentication provider

        Returns:
            str: matching Matrix user ID
        """
        encoded_provider = self.quote_path(provider)
        encoded_external_id = self.quote_path(external_id)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(
                f"/auth_providers/{encoded_provider}/users/{encoded_external_id}",
                1
            )
        )
        if resp.status_code == 200:
            return resp.json()["user_id"]
        return self._handle_error(resp)

    def find_by_threepid(self, medium: str, address: str) -> str:
        """Find a user based on their third-party ID (3PID)

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#find-a-user-based-on-their-third-party-id-threepid-or-3pid

        Args:
            medium (str): type of third-party ID (e.g. "email" or "msisdn")
            address (str): value of the third-party ID

        Returns:
            str: matching Matrix user ID
        """
        encoded_medium = self.quote_path(medium)
        encoded_address = self.quote_path(address)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(
                f"/threepid/{encoded_medium}/users/{encoded_address}",
                1
            )
        )
        if resp.status_code == 200:
            return resp.json()["user_id"]
        return self._handle_error(resp)

    def redact_events(
        self,
        userid: str,
        rooms: list,
        *,
        reason: str = None,
        limit: int = None,
        use_admin: bool = None,
        after_ts: int = None,
        before_ts: int = None
    ) -> str:
        """Redact events sent by a user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#redact-events-of-a-user

        Args:
            userid (str): the user whose events to redact
            rooms (list): room IDs to redact in; empty list means all rooms the user is in
            reason (str, optional): redaction reason visible to users. Defaults to None.
            limit (int, optional): max events to search per room (server default 1000). Defaults to None.
            use_admin (bool, optional): issue redactions as the admin user. Defaults to None.
            after_ts (int, optional): redact only events at or after this ms timestamp. Defaults to None.
            before_ts (int, optional): redact only events at or before this ms timestamp. Defaults to None.

        Returns:
            str: redact_id for checking status with redact_status()
        """
        if not isinstance(rooms, list):
            raise TypeError(
                "Argument 'rooms' must be a "
                f"list not a {type(rooms)}"
            )
        body = {"rooms": rooms}
        for key, val in (
            ("reason", reason),
            ("limit", limit),
            ("use_admin", use_admin),
            ("after_ts", after_ts),
            ("before_ts", before_ts),
        ):
            if val is not None:
                body[key] = val
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/user/{encoded_user}/redact", 1),
            json=body
        )
        if resp.status_code == 200:
            return resp.json()["redact_id"]
        return self._handle_error(resp)

    def redact_status(self, redact_id: str) -> dict:
        """Check the status of a user event redaction job

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#check-the-status-of-a-redaction-process

        Args:
            redact_id (str): redaction job ID returned by redact_events()

        Returns:
            dict: status dictionary containing status and optional failed_redactions/error
        """
        encoded_id = self.quote_path(redact_id)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/user/redact_status/{encoded_id}", 1)
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)


class _Device(Admin):
    def __init__(self, server_addr, conn, suppress_exception):
        self.server_addr = server_addr
        self.connection = conn
        self.suppress_exception = suppress_exception

    def lists(self, userid: str) -> list:
        """List all active devices of a user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-all-devices

        Args:
            userid (str): the user you want to query

        Returns:
            list: list of active devices
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/users/{encoded_user}/devices", 2)
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(data["devices"], data.get("total", len(data["devices"])))
        return self._handle_error(resp)

    def create(self, userid: str, device_id: str) -> bool:
        """Create a device for a user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#create-a-device

        Args:
            userid (str): the owner of the new device
            device_id (str): the device ID to create

        Returns:
            bool: True on HTTP 200, or (False, error_dict) when suppressed
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/users/{encoded_user}/devices", 2),
            json={"device_id": device_id}
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def delete(self, userid: str, device: Union[str, list]) -> bool:
        """Delete active device(s)

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#delete-multiple-devices

        Args:
            userid (str): the owner of the device(s)
            device (Union[str, list]): the device(s) you want to delete

        Returns:
            bool: success or not
        """
        if isinstance(device, list):
            if len(device) == 0:
                raise ValueError("Argument 'device' must not be an empty list")
            if len(device) > 1:
                return self._delete_multiple(userid, device)
            device = device[0]

        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        encoded_device = self.quote_path(device)
        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(
                f"/users/{encoded_user}/devices/{encoded_device}", 2
            )
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def _delete_multiple(self, userid: str, devices: list) -> bool:
        """Delete multiple active devices (You should use User.delete)

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#delete-multiple-devices

        Args:
            userid (str): the owner of the device(s)
            device (list): the device(s) you want to delete

        Returns:
            bool: success or not
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/users/{encoded_user}/delete_devices", 2),
            json={"devices": devices}
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def show(self, userid: str, device: str) -> dict:
        """Show details of a device

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#show-a-device

        Args:
            userid (str): the owner of the device
            device (str): the device you want to query

        Returns:
            dict: dict including last seen IP address and other information
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        encoded_device = self.quote_path(device)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(
                f"/users/{encoded_user}/devices/{encoded_device}", 2
            )
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def update(self, userid: str, device: str, display_name: str) -> bool:
        """Update the display name of a device

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/user_admin_api.md#update-a-device

        Args:
            userid (str): the owner of the device
            device (str): the device you want to modify
            display_name (str): the new display name

        Returns:
            bool: success or not
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        encoded_device = self.quote_path(device)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(
                f"/users/{encoded_user}/devices/{encoded_device}", 2
            ),
            json={"display_name": display_name}
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)


class _RegistrationTokens(Admin):
    def __init__(self, server_addr, conn, suppress_exception):
        self.server_addr = server_addr
        self.connection = conn
        self.suppress_exception = suppress_exception

    def lists(self, valid: bool = None) -> list:
        """List all registration tokens

        https://github.com/matrix-org/synapse/blob/develop/docs/usage/administration/admin_api/registration_tokens.md#list-all-tokens

        Args:
            valid (bool, optional): filter returned tokens based on their validity. Defaults to None (return all tokens).  # noqa: E501

        Returns:
            list: a list of registration tokens and their details
        """
        params = {}
        if valid is not None:
            params["valid"] = Utility.get_bool(valid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/registration_tokens", 1),
            params=params
        )
        if resp.status_code == 200:
            return resp.json()["registration_tokens"]
        return self._handle_error(resp)

    def query(self, token: str) -> dict:
        """Get the details of a registration token

        https://github.com/matrix-org/synapse/blob/develop/docs/usage/administration/admin_api/registration_tokens.md#get-one-token

        Args:
            token (str): the token to query

        Returns:
            dict: details of the token
        """
        encoded_token = self.quote_path(token)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/registration_tokens/{encoded_token}", 1),
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def create(
        self,
        token: str = None,
        uses_allowed: Union[int, None] = _UNSET,
        expiry_time: Union[int, None] = _UNSET,
        length: int = None
    ) -> dict:
        """Create a registration token

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/registration_tokens.md#create-token

        Args:
            token (str, optional): equivalent to "token". Defaults to None (randomly generated).  # noqa: E501
            uses_allowed (Union[int, None], optional): equivalent to "uses_allowed". Omit for server default.
            expiry_time (Union[int, None], optional): equivalent to "expiry_time". Omit for server default.
            length (int, optional): equivalent to "length". Defaults to None.

        Returns:
            dict: details of created token
        """
        body = {}
        if token is not None:
            body["token"] = token
        if uses_allowed is not _UNSET:
            body["uses_allowed"] = uses_allowed
        if expiry_time is not _UNSET:
            body["expiry_time"] = expiry_time
        if length is not None:
            body["length"] = length

        resp = self.connection.request(
            "POST",
            self.admin_patterns("registration_tokens/new", 1),
            json=body
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def update(
        self,
        token: str,
        uses_allowed: Union[int, None] = _UNSET,
        expiry_time: Union[int, None] = _UNSET
    ) -> dict:
        """Update a registration token

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/registration_tokens.md#update-token

        Args:
            token (str): equivalent to "token".
            uses_allowed (Union[int, None], optional): equivalent to "uses_allowed". Pass None to reset to unlimited.  # noqa: E501
            expiry_time (Union[int, None], optional): equivalent to "expiry_time". Pass None to never expire.  # noqa: E501

        Returns:
            dict: new details of the token
        """
        body = {}
        if uses_allowed is not _UNSET:
            body["uses_allowed"] = uses_allowed
        if expiry_time is not _UNSET:
            body["expiry_time"] = expiry_time

        encoded_token = self.quote_path(token)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(f"registration_tokens/{encoded_token}", 1),
            json=body
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def delete(
        self,
        token: str
    ) -> bool:
        """Delete a registration token

        https://github.com/matrix-org/synapse/blob/develop/docs/usage/administration/admin_api/registration_tokens.md#delete-token

        Args:
            token (str): the token needed to be deleted

        Returns:
            bool: whether the deletion is successful or not
        """
        encoded_token = self.quote_path(token)
        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"registration_tokens/{encoded_token}", 1),
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)
