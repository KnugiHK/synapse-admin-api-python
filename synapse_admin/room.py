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

import json
from synapse_admin.base import Admin, SynapseException, Contents, Utility
from synapse_admin import User
from synapse_admin.client import ClientAPI
from typing import NamedTuple, Union


class Room(Admin):
    """
    Wapper class for admin API for room management

    Reference:
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md
    """

    order = {
        "name", "canonical_alias",
        "joined_members", "joined_local_members", "version",
        "creator", "encryption", "federatable", "public",
        "join_rules", "guest_access", "history_visibility", "state_events"
    }

    class RoomInformation(NamedTuple):
        roomid: str
        joined: list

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
        if server_addr is not None and access_token is not None:
            self.user = User(
                server_addr,
                server_port,
                access_token,
                server_protocol,
                suppress_exception
            )
            self.client_api = ClientAPI(
                server_addr,
                server_port,
                access_token,
                server_protocol,
                suppress_exception
            )
        else:
            self.user = User()
            self.client_api = ClientAPI()
        self._create_alias()

    def _create_alias(self) -> None:
        """Create alias for some methods"""
        self.members = self.list_members

    def lists(
        self,
        _from: int = None,
        limit: int = None,
        orderby: str = None,
        recent_first: bool = False,
        search: str = None,
        public_rooms: bool = None,
        empty_rooms: bool = None,
        _dir: str = None
    ) -> Contents:
        """List all local rooms

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#list-room-api

        Args:
            _from (int, optional): equivalent to "from". Defaults to None.
            limit (int, optional): equivalent to "limit". Defaults to None.
            orderby (str, optional): equivalent to "order_by". Defaults to None.
            recent_first (bool, optional): equivalent to "dir", True for "b" and False for "f". Defaults to False. # noqa: E501
            search (str, optional): equivalent to "search_term". Defaults to None.
            public_rooms (bool, optional): filter by public rooms. Defaults to None (no filter). # noqa: E501
            empty_rooms (bool, optional): filter by empty rooms. Defaults to None (no filter). # noqa: E501
            _dir (str, optional): explicit sort direction ("f" or "b"). Overrides recent_first when set. Defaults to None. # noqa: E501

        Returns:
            Contents: list of rooms
        """
        if _dir is not None:
            if _dir not in ("f", "b"):
                raise ValueError("Argument '_dir' must be 'f' or 'b'")
            direction = _dir
        else:
            direction = "b" if recent_first else "f"

        params = {"dir": direction}
        if _from is not None:
            params["from"] = _from
        if limit is not None:
            params["limit"] = limit
        if orderby is not None:
            if not isinstance(orderby, str):
                raise TypeError(
                    "Argument 'orderby' should be a "
                    f"str but not {type(orderby)}"
                )
            elif orderby not in Room.order:
                raise ValueError(
                    "Argument 'orderby' must be included in Room.order, "
                    "for details please read documentation."
                )
            params["order_by"] = orderby
        if search:
            params["search_term"] = search
        if public_rooms is not None:
            params["public_rooms"] = Utility.get_bool(public_rooms)
        if empty_rooms is not None:
            params["empty_rooms"] = Utility.get_bool(empty_rooms)

        resp = self.connection.request(
            "GET",
            self.admin_patterns("/rooms", 1),
            params=params,
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(
                data["rooms"],
                data["total_rooms"],
                data.get("next_batch", None)
            )
        return self._handle_error(resp)

    def details(self, roomid: str) -> dict:
        """Query a room

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#room-details-api

        Args:
            roomid (str): the room you want to query

        Returns:
            dict: a dict containing the room's details
        """
        roomid = self.validate_room(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{roomid}", 1),
        )
        data = resp.json()
        if resp.status_code == 200:
            return data
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def list_members(self, roomid: str) -> Contents:
        """List all members in the room

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#room-members-api

        Args:
            roomid (str): the room you want to query

        Returns:
            Contents: a list of members
        """
        roomid = self.validate_room(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{roomid}/members", 1),
        )
        data = resp.json()
        if resp.status_code == 200:
            return Contents(data["members"], data["total"])
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def create(
        self,
        public: bool = False,
        *,
        alias: str = None,
        name: str = None,
        members: list = None,
        federation: bool = True,
        leave: bool = False,
        encrypted: bool = True,
        room_type: str = None
    ) -> RoomInformation:
        """Create a room and force users to be a member

        Args:
            public (bool, optional): is the room public? Defaults to False.
            alias (str, optional): the alias of the room. Defaults to None.
            name (str, optional): the name of the room. Defaults to None.
            members (list, optional): a list of user that should be the members of the room. Defaults to None. # noqa: E501
            federation (bool, optional): can the room be federated. Defaults to True.
            leave (bool, optional): whether to leave the room yourself after the creation. Defaults to False.
            room_type (str, optional): the type of room. Defaults to None.

        Returns:
            RoomInformation: roomid: room id, joined: a list of joined users
        """
        if members is None and leave:
            raise ValueError(
                "You cannot create a room and leave"
                " the room immediately since you"
                " are the only member of the room"
            )

        roomid = self.client_api.client_create(
            public,
            alias,
            name,
            federation=federation,
            encrypted=encrypted,
            room_type=room_type
        )
        joined = []
        if members is not None:
            for member in members:
                userid = self.validate_username(member)
                if self.user.join_room(userid, roomid):
                    joined.append(userid)
        if leave:
            self.client_api.client_leave(roomid)

        return Room.RoomInformation(roomid, joined)

    def delete(
        self,
        roomid: str,
        new_room_userid: str = None,
        room_name: str = None,
        message: str = None,
        block: bool = False,
        purge: bool = True
    ) -> dict:
        """Delete a room

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/rooms.md#version-1-old-version

        Args:
            roomid (str): the room you want to delete
            new_room_userid (str, optional): equivalent to "new_room_user_id". Defaults to None. # noqa: E501
            room_name (str, optional): equivalent to "room_name". Defaults to None.
            message (str, optional): equivalent to "message". Defaults to None.
            block (bool, optional): equivalent to "block". Defaults to False.
            purge (bool, optional): whether or not to purge all information of the rooom from the database. Defaults to True.

        Returns:
            dict: a dict containing kicked_users, failed_tokick_users, local_aliases, new_room_id
        """
        roomid = self.validate_room(roomid)
        data = {"block": block, "purge": purge}
        if new_room_userid is not None:
            new_room_userid = self.validate_username(new_room_userid)
            data["new_room_user_id"] = new_room_userid
        if room_name is not None:
            data["room_name"] = room_name
        if message is not None:
            data["message"] = message

        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"/rooms/{roomid}", 1),
            json=data,
        )
        data = resp.json()
        if resp.status_code == 200:
            return data
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def set_admin(self, roomid: str, userid: str = None) -> bool:
        """Set a member to be the admin in the room

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#make-room-admin-api

        Args:
            roomid (str): the room ID or alias to grant admin privilege in # noqa: E501
            userid (str, optional): the user you wanted them as an admin in the room. Defaults to None (self).

        Returns:
            bool: The modification is successful or not
        """
        roomid = self.validate_room_or_alias(roomid)
        encoded_room = self.quote_path(roomid)
        if userid is not None:
            userid = self.validate_username(userid)
            body = {"user_id": userid}
        else:
            body = {}
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/rooms/{encoded_room}/make_room_admin", 1),
            json=body
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def forward_extremities_check(self, roomid: str) -> Contents:
        """Query forward extremities in a room

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#check-for-forward-extremities

        Args:
            roomid (str): the room ID or alias you want to query

        Returns:
            Contents: a list of forward extremities
        """
        roomid = self.validate_room_or_alias(roomid)
        encoded_room = self.quote_path(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{encoded_room}/forward_extremities", 1)
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(data["results"], data["count"])
        return self._handle_error(resp)

    def forward_extremities_delete(self, roomid: str) -> int:
        """Delete forward extremities in a room (Do not use this method when writing automated script)

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#deleting-forward-extremities

        Args:
            roomid (str): the room ID or alias whose forward extremities should be deleted # noqa: E501

        Returns:
            int: number of forward extremities deleted
        """
        roomid = self.validate_room_or_alias(roomid)
        encoded_room = self.quote_path(roomid)
        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"/rooms/{encoded_room}/forward_extremities", 1)
        )
        if resp.status_code == 200:
            return resp.json()["deleted"]
        return self._handle_error(resp)

    def get_state(self, roomid: str, type: str = None) -> list:
        """Query the room state

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#room-state-api

        Args:
            roomid (str): the room you want to query
            type (str, optional): filter state events by event type. Defaults to None.

        Returns:
            list: a list of state events
        """
        roomid = self.validate_room(roomid)
        params = {}
        if type is not None:
            params["type"] = type
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{roomid}/state", 1),
            params=params,
        )
        if resp.status_code == 200:
            return resp.json()["state"]
        return self._handle_error(resp)

    def messages(
        self,
        roomid: str,
        _from: str,
        to: str = None,
        limit: int = 10,
        filter: Union[str, dict] = None,
        _dir: str = "f"
    ) -> dict:
        """Fetch messages in a room within a given window

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#room-messages-api

        Args:
            roomid (str): the room ID to fetch messages from
            _from (str): pagination token to start returning events from
            to (str, optional): pagination token to stop returning events at. Defaults to None. # noqa: E501
            limit (int, optional): maximum number of events to return. Defaults to 10.
            filter (Union[str, dict], optional): JSON-encoded RoomEventFilter string or dict. Defaults to None. # noqa: E501
            _dir (str, optional): direction ("f" or "b"). Defaults to "f".

        Returns:
            dict: raw response dict containing chunk, start, end, state
        """
        if _dir not in ("f", "b"):
            raise ValueError("Argument '_dir' must be 'f' or 'b'")
        roomid = self.validate_room(roomid)
        encoded_room = self.quote_path(roomid)
        params = {"from": _from, "limit": limit, "dir": _dir}
        if to is not None:
            params["to"] = to
        if filter is not None:
            params["filter"] = json.dumps(filter) if isinstance(filter, dict) else filter
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{encoded_room}/messages", 1),
            params=params,
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def timestamp_to_event(self, roomid: str, ts: int, _dir: str = "f") -> dict:
        """Find the event closest to a given timestamp in a room

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#room-timestamp-to-event-api

        Args:
            roomid (str): the room ID to query
            ts (int): timestamp in milliseconds since Unix epoch
            _dir (str, optional): direction ("f" or "b"). Defaults to "f".

        Returns:
            dict: raw response dict containing event_id and origin_server_ts
        """
        if isinstance(ts, bool) or not isinstance(ts, int):
            raise TypeError(f"Argument 'ts' must be an int not a {type(ts)}")
        if _dir not in ("f", "b"):
            raise ValueError("Argument '_dir' must be 'f' or 'b'")
        roomid = self.validate_room(roomid)
        encoded_room = self.quote_path(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{encoded_room}/timestamp_to_event", 1),
            params={"ts": ts, "dir": _dir},
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def hierarchy(
        self,
        roomid: str,
        _from: str = None,
        limit: int = None,
        max_depth: int = None
    ) -> dict:
        """Fetch the space/room hierarchy for a given room or space

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#admin-space-hierarchy-endpoint

        Args:
            roomid (str): the root room or space ID
            _from (str, optional): pagination token. Defaults to None.
            limit (int, optional): maximum number of rooms to return. Defaults to None.
            max_depth (int, optional): maximum recursion depth. Defaults to None.

        Returns:
            dict: raw response dict containing rooms and optional next_batch
        """
        roomid = self.validate_room(roomid)
        encoded_room = self.quote_path(roomid)
        params = {}
        if _from is not None:
            params["from"] = _from
        if limit is not None:
            params["limit"] = limit
        if max_depth is not None:
            params["max_depth"] = max_depth
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{encoded_room}/hierarchy", 1),
            params=params,
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def event_context(self, roomid: str, event_id: str) -> dict:
        """Query the context of an event

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/rooms.md#event-context-api

        Args:
            roomid (str): the room where the event exist
            event_id (str): the event you want to query

        Returns:
            dict: a dict with event context
        """
        roomid = self.validate_room(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{roomid}/context/{event_id}", 1),
        )
        data = resp.json()
        if resp.status_code == 200:
            return data
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def delete_async(
        self,
        roomid: str,
        new_room_userid: str = None,
        room_name: str = None,
        message: str = None,
        block: bool = False,
        purge: bool = True,
        force_purge: bool = None
    ) -> str:
        """Delete a room asynchronously

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/rooms.md#version-2-new-version

        Args:
            roomid (str): the room you want to delete
            new_room_userid (str, optional): equivalent to "new_room_user_id". Defaults to None. # noqa: E501
            room_name (str, optional): equivalent to "room_name". Defaults to None.
            message (str, optional): equivalent to "message". Defaults to None.
            block (bool, optional): equivalent to "block". Defaults to False.
            purge (bool, optional): whether or not to purge all information of the rooom from the database. Defaults to True.
            force_purge (bool, optional): equivalent to "force_purge". Defaults to None.

        Returns:
            str: delete_id for the asynchronous room deletion job
        """
        roomid = self.validate_room(roomid)
        data = {"block": block, "purge": purge}
        if new_room_userid is not None:
            new_room_userid = self.validate_username(new_room_userid)
            data["new_room_user_id"] = new_room_userid
        if room_name is not None:
            data["room_name"] = room_name
        if message is not None:
            data["message"] = message
        if force_purge is not None:
            data["force_purge"] = force_purge

        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"/rooms/{roomid}", 2),
            json=data,
        )
        data = resp.json()
        if resp.status_code == 200:
            return data["delete_id"]
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def delete_status(
        self,
        *,
        roomid: str = None,
        deleteid: str = None
    ) -> dict:
        """Query the deletion of room(s)

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/rooms.md#status-of-deleting-rooms

        Args:
            roomid (str): the room to be queried
            deleteid (str): the delete id to be queried

        Returns:
            dict: a dict with room deletion status
        """
        if roomid is not None and deleteid is not None:
            raise ValueError(
                "roomid and deleteid cannot "
                "be presented at the same time"
            )
        if roomid is not None:
            return self.delete_status_room(roomid)
        if deleteid is not None:
            return self.delete_status_id(deleteid)
        raise ValueError("Either roomid or deleteid should be specified")

    def delete_status_room(self, roomid: str) -> dict:
        """Query the deletion of room by room id

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/rooms.md#query-by-room_id

        Args:
            roomid (str): the room to be queried

        Returns:
            dict: a dict with room deletion status
        """
        roomid = self.validate_room(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{roomid}/delete_status", 2),
        )
        data = resp.json()
        if resp.status_code == 200:
            return data["results"]
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def delete_status_id(self, deleteid: str) -> dict:
        """Query the deletion of room by id

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/rooms.md#query-by-delete_id

        Args:
            deleteid (str): the delete id to be queried

        Returns:
            dict: a dict with room deletion status
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/delete_status/{deleteid}", 2),
        )
        data = resp.json()
        if resp.status_code == 200:
            return data
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def block(self, roomid: str, blocked: bool = True) -> bool:
        """Block or unblock a room

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/rooms.md#block-or-unblock-a-room

        Args:
            roomid (str): the room to block or unblock
            blocked (bool, optional): whether the room should be blocked or unblocked, True to blocked, False to unblocked. Defaults to True.  # noqa: E501

        Returns:
            bool: whether the room is blocked or not
        """
        roomid = self.validate_room(roomid)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(f"/rooms/{roomid}/block", 1),
            json={"block": blocked}
        )
        data = resp.json()
        if resp.status_code == 200:
            return data["block"]
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])

    def block_status(self, roomid: str) -> bool:
        """Check if a room is blocked

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/rooms.md#get-block-status

        Args:
            roomid (str): the room to be queried

        Returns:
            bool: whether the room is blocked or not
        """
        roomid = self.validate_room(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/rooms/{roomid}/block", 1)
        )
        data = resp.json()
        if resp.status_code == 200:
            # TBD: whether return the user_id in the response.
            return data["block"]
        else:
            if self.suppress_exception:
                return False, data
            else:
                raise SynapseException(data["errcode"], data["error"])
