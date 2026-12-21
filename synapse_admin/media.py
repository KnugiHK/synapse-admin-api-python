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

from synapse_admin.base import (
    Admin, SynapseException, Utility, Contents, USER_MEDIA_ORDER
)
from typing import NamedTuple, Union


class Media(Admin):
    """
    Wapper class for admin API for media management

    Reference:
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/statistics.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/media_admin_api.md
    """

    order = {"user_id", "displayname", "media_length", "media_count"}

    class ListOfMedia(NamedTuple):
        local: list
        remote: list

    def __init__(
        self,
        server_addr=None,
        server_port=443,
        access_token=None,
        server_protocol=None,
        suppress_exception=False
    ):
        super().__init__(
            server_addr,
            server_port,
            access_token,
            server_protocol,
            suppress_exception
        )
        self._create_alias()

    def _create_alias(self) -> None:
        """Create alias for some methods"""
        self.lists = self.list = self.list_media
        self.protect = self.protect_media
        self.unprotect = self.unprotect_media
        self.delete = self.delete_media
        self.database_rooms = self.largest_rooms

    def statistics(
        self,
        _from: int = None,
        limit: int = None,
        orderby: str = None,
        from_ts: int = None,
        until_ts: int = None,
        search: str = None,
        forward: bool = True,
        _dir: str = None
    ) -> Contents:
        """Query the media usage statistics

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/statistics.md#users-media-usage-statistics

        Args:
            _from (int, optional): equivalent to "from". Defaults to None.
            limit (int, optional): equivalent to "limit". Defaults to None.
            orderby (str, optional): equivalent to "order_by". Defaults to None.
            from_ts (int, optional): equivalent to "from_ts". Defaults to None.
            until_ts (int, optional): equivalent to "until_ts". Defaults to None.
            search (str, optional): equivalent to "search_term". Defaults to None.
            forward (bool, optional): equivalent to "dir", True for "f" and False for "b". Defaults to True. # noqa: E501
            _dir (str, optional): explicit direction ("f" or "b"). Overrides forward when set. Defaults to None. # noqa: E501

        Returns:
            Contents: list of media usage per user
        """
        if _dir is not None:
            if _dir not in ("f", "b"):
                raise ValueError("Argument '_dir' must be 'f' or 'b'")
            direction = _dir
        else:
            direction = "f" if forward else "b"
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
            elif orderby not in Media.order:
                raise ValueError(
                    "Argument 'orderby' must be included in Media.order, "
                    "for details please read documentation."
                )
            params["order_by"] = orderby
        if from_ts is not None:
            params["from_ts"] = from_ts
        if until_ts is not None:
            params["until_ts"] = until_ts
        if search is not None:
            params["search_term"] = search

        resp = self.connection.request(
            "GET",
            self.admin_patterns("/statistics/users/media", 1),
            params=params,
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(
                data["users"],
                data["total"],
                data.get("next_token", None)
            )
        return self._handle_error(resp)

    def largest_rooms(self) -> list:
        """Get the 10 largest rooms by estimated database size (PostgreSQL only)

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/statistics.md#get-largest-rooms-by-size-in-database

        Returns:
            list: list of dicts with room_id and estimated_size
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/statistics/database/rooms", 1),
        )
        if resp.status_code == 200:
            return resp.json()["rooms"]
        return self._handle_error(resp)

    def query_media(self, server_name: str, mediaid: str) -> dict:
        """Query information about a piece of local or cached remote media

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/media_admin_api.md#query-a-piece-of-media-by-id

        Args:
            server_name (str): origin server name of the media
            mediaid (str): media ID or mxc:// URI

        Returns:
            dict: media_info object describing the media
        """
        mediaid = self.extract_media_id(mediaid)
        encoded_server = self.quote_path(server_name)
        encoded_media = self.quote_path(mediaid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/media/{encoded_server}/{encoded_media}", 1),
        )
        if resp.status_code == 200:
            return resp.json()["media_info"]
        return self._handle_error(resp)

    def quarantine_changes(self, _from: int = 0) -> dict:
        """List quarantined/unquarantined media changes (max 100 per page)

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/media_admin_api.md#listing-quarantined-media-changes

        Args:
            _from (int, optional): pagination token from previous next_batch. Defaults to 0. # noqa: E501

        Returns:
            dict: raw response dict containing next_batch and changes
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/media/quarantine_changes", 1),
            params={"from": _from},
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def list_media(self, roomid: str) -> ListOfMedia:
        """List all media in a specific room

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#list-all-media-in-a-room

        Args:
            roomid (str): the room you want to query

        Returns:
            ListOfMedia: local: list of local media, remote: list of remote media  # noqa: E501
        """
        roomid = self.validate_room(roomid)
        encoded_room = self.quote_path(roomid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/room/{encoded_room}/media", 1),
        )
        if resp.status_code == 200:
            data = resp.json()
            return Media.ListOfMedia(data["local"], data["remote"])
        return self._handle_error(resp)

    def quarantine_id(self, mediaid: str, server_name: str = None) -> bool:
        """Quarantine a media by its id

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#quarantining-media-by-id

        Args:
            mediaid (str): the media you want it to be quarantined
            server_name (str, optional): the source of the media. Defaults to your local server name (None). # noqa: E501

        Returns:
            bool: True on HTTP 200, or (False, error_dict) when suppressed
        """
        if server_name is None:
            server_name = self.server_addr
        mediaid = self.extract_media_id(mediaid)
        encoded_server = self.quote_path(server_name)
        encoded_media = self.quote_path(mediaid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(
                f"/media/quarantine/{encoded_server}/{encoded_media}",
                1
            ),
            json={},
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def quarantine_room(self, roomid: str) -> int:
        """Quarantine all media in a room

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#quarantining-media-in-a-room

        Args:
            roomid (str): the room you want its media to be quarantined

        Returns:
            int: number of quarantined media
        """
        roomid = self.validate_room(roomid)
        encoded_room = self.quote_path(roomid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/room/{encoded_room}/media/quarantine", 1),
            json={},
        )
        if resp.status_code == 200:
            return resp.json()["num_quarantined"]
        return self._handle_error(resp)

    def quarantine_user(self, userid: str) -> int:
        """Quarantine all media sent by a specific user

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#quarantining-all-media-of-a-user

        Args:
            userid (str): the user you want their media to be quarantined

        Returns:
            int: number of quarantined media
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/user/{encoded_user}/media/quarantine", 1),
            json={},
        )
        if resp.status_code == 200:
            return resp.json()["num_quarantined"]
        return self._handle_error(resp)

    def quarantine_remove(self, mediaid: str, server_name: str = None) -> bool:
        """Remove a media from quarantine

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#remove-media-from-quarantine-by-id

        Args:
            mediaid (str): the media you want to remove from quarantine
            server_name (str, optional): the source of the media. Defaults to your local server name (None). # noqa: E501

        Returns:
            bool: True on HTTP 200, or (False, error_dict) when suppressed
        """
        if server_name is None:
            server_name = self.server_addr
        mediaid = self.extract_media_id(mediaid)
        encoded_server = self.quote_path(server_name)
        encoded_media = self.quote_path(mediaid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(
                f"/media/unquarantine/{encoded_server}/{encoded_media}",
                1
            ),
            json={},
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def protect_media(self, mediaid: str) -> bool:
        """Protect a media from being quarantined

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#protecting-media-from-being-quarantined

        Args:
            mediaid (str): the media you want to protect from quarantine

        Returns:
            bool: the operation is successful or not
        """
        mediaid = self.extract_media_id(mediaid)
        encoded_media = self.quote_path(mediaid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/media/protect/{encoded_media}", 1),
            json={},
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def unprotect_media(self, mediaid: str) -> bool:
        """Remove quarantine protection for a media

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#unprotecting-media-from-being-quarantined

        Args:
            mediaid (str): the media you want to unprotect from quarantine

        Returns:
            bool: the operation is successful or not
        """
        mediaid = self.extract_media_id(mediaid)
        encoded_media = self.quote_path(mediaid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/media/unprotect/{encoded_media}", 1),
            json={},
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def delete_media(
        self,
        mediaid: Union[str, list] = None,
        *,
        timestamp: int = None,
        size_gt: int = None,
        keep_profiles: bool = None,
        server_name: str = None,
        remote: bool = False
    ) -> Union[bool, int, list]:
        """Helper method for deleting both local and remote media

        Args:
            mediaid (str, optional): the media id that is intended for deletion. Defaults to None. # noqa: E501
            timestamp (int, optional): timestamp in millisecond. Defaults to None. # noqa: E501
            size_gt (int, optional): file size in byte. Defaults to None.
            keep_profiles (bool, optional): whether to keep media related to profiles. Defaults to None. # noqa: E501
            server_name (str, optional): designated homeserver address. Defaults to None. # noqa: E501
            remote (bool, optional): whether to delete remote media cache. Defaults to False. # noqa: E501

        Returns:
            If mediaid is not None and is a string return bool: the deletion is success or not
            If mediaid is not None and is a list return list: media that are deleted successfully
            If remote is False returns Contents: a list of deleted media
            If remote is True returns int: number of deleted media
        """
        has_condition = (
            timestamp is not None
            or size_gt is not None
            or keep_profiles is not None
        )
        if mediaid is not None and has_condition:
            raise ValueError(
                "Argument mediaid cannot be mixed with "
                "timestamp, size_gt and keep_profiles"
            )

        if remote:
            if mediaid is not None:
                raise ValueError(
                    "Argument 'mediaid' cannot be used when remote is True"
                )
            if size_gt is not None or keep_profiles is not None:
                raise ValueError(
                    "Arguments 'size_gt' and 'keep_profiles' cannot be used "
                    "when remote is True"
                )
            return self.purge_remote_media(timestamp)

        if mediaid:
            if isinstance(mediaid, str):
                mediaid = self.extract_media_id(mediaid)
                return self.delete_local_media(mediaid, server_name)
            elif isinstance(mediaid, list):
                deleted = []
                for medium in mediaid:
                    mid = self.extract_media_id(medium)
                    if self.delete_local_media(mid, server_name):
                        deleted.append(mid)
                return deleted

        if has_condition:
            if keep_profiles is None:
                keep_profiles = True
            if size_gt is None:
                size_gt = 0

            return self.delete_local_media_by_condition(
                timestamp,
                size_gt,
                keep_profiles,
                server_name
            )

        raise ValueError(
            "Must specify mediaid, a condition (timestamp, size_gt, "
            "keep_profiles), or remote=True"
        )

    def delete_local_media(
        self,
        mediaid: str,
        server_name: str = None
    ) -> bool:
        """Delete a local media

        https://github.com/matrix-org/synapse/blob/develop/docs/admin_api/media_admin_api.md#delete-a-specific-local-media

        Args:
            mediaid (str): the media you want to delete
            server_name (str, optional): the source of the media. Defaults to your local server name (None). # noqa: E501

        Returns:
            bool: True if deleted, or (False, error_dict) when suppressed
        """
        # TODO: remove quarantine if needed
        if server_name is None:
            server_name = self.server_addr
        mediaid = self.extract_media_id(mediaid)
        encoded_server = self.quote_path(server_name)
        encoded_media = self.quote_path(mediaid)

        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"/media/{encoded_server}/{encoded_media}", 1),
            json={},
        )
        if resp.status_code == 200:
            return mediaid in resp.json().get("deleted_media", [])
        return self._handle_error(resp)

    def delete_local_media_by_condition(
        self,
        timestamp: int = None,
        size_gt: int = 0,
        keep_profiles: bool = True,
        server_name: str = None
    ) -> Contents:
        """Delete local media with condition

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/media_admin_api.md#delete-local-media-by-date-or-size

        Args:
            timestamp (int, optional): delete media sent before this timestamp in ms. Defaults to current time at call. # noqa: E501
            size_gt (int, optional): delete media whose size is greater than this size in bytes. Defaults to 0.
            keep_profiles (bool, optional): whether to keep profiles media or not. Defaults to True.
            server_name (str, optional): deprecated/unused server name parameter. Defaults to None.

        Returns:
            Contents: a list of deleted media
        """
        if timestamp is None:
            timestamp = Utility.get_current_time()

        if isinstance(size_gt, bool) or not isinstance(size_gt, int):
            raise TypeError("Argument 'size_gt' must be an integer")
        if size_gt < 0:
            raise ValueError("Argument 'size_gt' must be a non-negative integer")
        if isinstance(timestamp, bool) or not isinstance(timestamp, int):
            raise TypeError("Argument 'timestamp' must be an integer")

        params = {
            "before_ts": timestamp,
            "size_gt": size_gt,
            "keep_profiles": Utility.get_bool(keep_profiles),
        }
        resp = self.connection.request(
            "POST",
            self.admin_patterns("/media/delete", 1),
            params=params,
            json={},
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(data["deleted_media"], data["total"])
        return self._handle_error(resp)

    def delete_media_by_user(
        self,
        userid: str,
        limit: int = 100,
        _from: int = 0,
        order_by: str = None,
        _dir: str = None
    ) -> Contents:
        """Delete local media uploaded by a specific user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#delete-media-uploaded-by-a-user
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/user_admin_api.md#list-media-uploaded-by-a-user

        Args:
            userid (str): the user you want to delete their uploaded media
            limit (int, optional): equivalent to "limit". Defaults to 100.
            _from (int, optional): equivalent to "from". Defaults to 0.
            order_by (str, optional): equivalent to "order_by". Defaults to None. # noqa: E501
            _dir (str, optional): equivalent to "dir" ("f" or "b"). Defaults to None (server default: newest-first when neither order_by nor dir is set). # noqa: E501

        Returns:
            Contents: list of media deleted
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
            if order_by not in USER_MEDIA_ORDER:
                raise ValueError(
                    "Argument 'order_by' must be included in USER_MEDIA_ORDER, "
                    "for details please read the documentation."
                )
            params["order_by"] = order_by
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"/users/{encoded_user}/media", 1),
            params=params,
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(data["deleted_media"], data["total"])
        return self._handle_error(resp)

    def purge_remote_media(
        self,
        timestamp: int = None
    ) -> int:
        """Purge remote homeserver media

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/media_admin_api.md#purge-remote-media-api

        Args:
            timestamp (int, optional): timestamp in millisecond. Defaults to current time at call. # noqa: E501

        Returns:
            int: number of deleted media
        """
        if timestamp is None:
            timestamp = Utility.get_current_time()
        if isinstance(timestamp, bool) or not isinstance(timestamp, int):
            raise TypeError(
                "Argument 'timestamp' should be an "
                f"int but not {type(timestamp)}"
            )
        resp = self.connection.request(
            "POST",
            self.admin_patterns("/purge_media_cache", 1),
            params={"before_ts": timestamp},
            json={},
        )
        if resp.status_code == 200:
            return resp.json()["deleted"]
        return self._handle_error(resp)
