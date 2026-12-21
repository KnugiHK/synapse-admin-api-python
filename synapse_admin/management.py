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
import os
from synapse_admin import User
from synapse_admin.base import Admin, SynapseException, Contents
from synapse_admin.client import ClientAPI
from typing import NamedTuple, Union, Tuple


class Management(Admin):
    """
    Wapper class for admin API for server management

    Reference:
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/server_notices.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/version_api.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/register_api.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/purge_history_api.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/event_reports.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/scheduled_tasks.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/server_announcements.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/fetch_event.md
        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/experimental_features.md
        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/background_updates.md
        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/federation.md
    """

    SCHEDULED_TASK_STATUSES = {
        "scheduled", "active", "complete", "cancelled", "failed"
    }

    class SynapseVersion(NamedTuple):
        server_version: str

        @property
        def server(self) -> str:
            return self.server_version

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
        if server_addr is not None and access_token is not None:
            self.user = User(
                server_addr,
                server_port,
                access_token,
                server_protocol,
                suppress_exception
            )
            self.client = ClientAPI(
                server_addr,
                server_port,
                access_token,
                server_protocol,
                suppress_exception
            )
        else:
            self.user = User()
            self.client = ClientAPI()
        self._create_alias()

    def _create_alias(self) -> None:
        """Create alias for some methods"""
        self.event_report = self.specific_event_report

    def _prepare_attachment(
        self,
        attachment: Union[str, bytes]
    ) -> Tuple[str, str, str]:
        """Upload a media and return its information

        Args:
            attachment (Union[str, bytes]): the media, either in str or bytes

        Returns:
            Tuple[str, str, str]: media id, message type defined in matrix, file name  # noqa: E501
        """
        mediaid, mime = self.client.client_upload_attachment(attachment)
        if isinstance(attachment, bytes):
            filename = "unknown"
        else:
            filename = os.path.basename(attachment)
        if "image/" in mime:
            msgtype = "m.image"
        elif "video/" in mime:
            msgtype = "m.video"
        elif "audio/" in mime:
            msgtype = "m.audio"
        else:
            msgtype = "m.file"

        return mediaid, msgtype, filename

    def _build_attachment_data(self, attachment: Union[str, bytes]) -> dict:
        mediaid, msgtype, filename = self._prepare_attachment(attachment)
        return {
            "content": {
                "body": filename,
                "msgtype": msgtype,
                "url": mediaid
            }
        }

    def announce(
        self,
        userid: Union[str, bool],
        announcement: str = None,
        attachment: Union[str, bytes] = None,
        *,
        event_type: str = None,
        state_key: str = None,
        txn_id: str = None
    ) -> Union[str, list, dict]:
        """Send an announcement (server notice) to a user or all users

        Args:
            userid (Union[str, bool]): user ID or True to send to all users.
            announcement (str, optional): a text-based announcement. Defaults to None.
            attachment (Union[str, bytes], optional): media file path or bytes. Defaults to None.
            event_type (str, optional): event type (defaults server-side to m.room.message). Defaults to None. # noqa: E501
            state_key (str, optional): send as a state event when set. Defaults to None.
            txn_id (str, optional): idempotency transaction ID for single-user notices. Defaults to None. # noqa: E501

        Raises:
            ValueError: if userid is invalid, neither announcement nor attachment is provided,
                or txn_id is combined with both announcement and attachment.

        Returns:
            Union[str, list, dict]: event_id for a single notice, list of event_ids for text+attachment,
                or dict mapping user_id to event_id when broadcasting (userid=True).
        """
        if isinstance(userid, str) and userid:
            broadcast = False
        elif isinstance(userid, bool) and userid:
            broadcast = True
        else:
            raise ValueError("Argument 'userid' must be a non-empty str or True")

        if announcement is None and attachment is None:
            raise ValueError(
                "You must at least specify "
                "announcement or attachment"
            )

        data = self._build_attachment_data(attachment) if attachment is not None else None

        if broadcast:
            if txn_id is not None:
                raise ValueError(
                    "txn_id cannot be used when broadcasting (userid=True)"
                )
            return self._send_broadcast_announce(
                announcement, data, event_type=event_type, state_key=state_key
            )

        if data is not None and announcement is not None and txn_id is not None:
            raise ValueError(
                "txn_id cannot be used when sending both announcement and attachment"
            )
        return self._send_single_announce(
            userid, announcement, data,
            event_type=event_type, state_key=state_key, txn_id=txn_id
        )

    def _send_broadcast_announce(
        self,
        announcement: str,
        data: dict,
        *,
        event_type: str = None,
        state_key: str = None
    ) -> Union[dict, list]:
        if data is not None and announcement is not None:
            return [
                self.announce_all("", data, event_type=event_type, state_key=state_key),
                self.announce_all(announcement, event_type=event_type, state_key=state_key),
            ]
        text = announcement if announcement is not None else ""
        return self.announce_all(text, data, event_type=event_type, state_key=state_key)

    def _send_single_announce(
        self,
        userid: str,
        announcement: str,
        data: dict,
        *,
        event_type: str = None,
        state_key: str = None,
        txn_id: str = None
    ) -> Union[str, list]:
        userid = self.validate_username(userid)
        if data is not None and announcement is not None:
            return [
                self._announce(userid, "", data, event_type=event_type, state_key=state_key),
                self._announce(userid, announcement, event_type=event_type, state_key=state_key),
            ]
        text = announcement if announcement is not None else ""
        return self._announce(
            userid, text, data,
            event_type=event_type, state_key=state_key, txn_id=txn_id
        )

    def _announce(
        self,
        userid: str,
        announcement: str,
        data: dict = None,
        *,
        event_type: str = None,
        state_key: str = None,
        txn_id: str = None
    ) -> str:
        """Send an announcement (server notice) to a specific user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/server_notices.md#server-notices

        Args:
            userid (str): the user that the announcement should be delivered to
            announcement (str): the announcement text
            data (dict, optional): custom request body dict. Defaults to None.
            event_type (str, optional): optional event type (defaults to m.room.message). Defaults to None. # noqa: E501
            state_key (str, optional): optional state_key to send a state event. Defaults to None.
            txn_id (str, optional): optional transaction ID to send idempotently via PUT. Defaults to None. # noqa: E501

        Returns:
            str: event id of the announcement
        """
        userid = self.validate_username(userid)
        if data is None:
            payload = {
                "user_id": userid,
                "content": {
                    "msgtype": "m.text",
                    "body": announcement
                }
            }
        else:
            payload = dict(data)
            payload["user_id"] = userid
        if event_type is not None:
            payload["type"] = event_type
        if state_key is not None:
            payload["state_key"] = state_key

        if txn_id is not None:
            method = "PUT"
            path = self.admin_patterns(
                f"/send_server_notice/{self.quote_path(txn_id)}", 1
            )
        else:
            method = "POST"
            path = self.admin_patterns("/send_server_notice", 1)

        resp = self.connection.request(method, path, json=payload)
        if resp.status_code == 200:
            return resp.json()["event_id"]
        return self._handle_error(resp)

    def announce_all(
        self,
        announcement: str,
        data: dict = None,
        *,
        event_type: str = None,
        state_key: str = None
    ) -> dict:
        """Send an announcement to all local users

        Args:
            announcement (str): the announcement
            data (dict, optional): custom request body dict. Defaults to None.
            event_type (str, optional): optional event type. Defaults to None.
            state_key (str, optional): optional state_key. Defaults to None.

        Returns:
            dict: a dict with user id as key and the event id as value
        """
        events = {}
        offset = 0
        while True:
            page = self.user.lists(offset=offset)
            for user in page:
                events[user["name"]] = self._announce(
                    user["name"],
                    announcement,
                    data,
                    event_type=event_type,
                    state_key=state_key
                )
            next_token = getattr(page, "next", None)
            if next_token is None:
                break
            offset = next_token
        return events

    def version(self) -> SynapseVersion:
        """Get the Synapse server version

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/version_api.md#version-api

        Returns:
            SynapseVersion: NamedTuple containing server_version (with .server alias property) # noqa: E501
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/server_version", 1)
        )
        if resp.status_code == 200:
            data = resp.json()
            return Management.SynapseVersion(data["server_version"])
        return self._handle_error(resp)

    def purge_history(
        self,
        roomid: str,
        event_id_ts: Union[str, int],
        include_local_event: bool = False
    ) -> str:
        """Purge old events in a room from database

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/purge_history_api.md#purge-history-api

        Args:
            roomid (str): the room you want to perform the purging
            event_id_ts (Union[str, int]): purge up to an event id or timestamp
            include_local_event (bool, optional): whether to purge local events. Defaults to False. # noqa: E501

        Returns:
            str: purge id
        """
        roomid = self.validate_room(roomid)
        data = {"delete_local_events": include_local_event}
        if isinstance(event_id_ts, str):
            if not event_id_ts:
                raise ValueError(
                    "Argument 'event_id_ts' must be a non-empty str or int"
                )
            data["purge_up_to_event_id"] = event_id_ts
        elif isinstance(event_id_ts, int) and not isinstance(event_id_ts, bool):
            data["purge_up_to_ts"] = event_id_ts
        else:
            raise TypeError(
                "Argument 'event_id_ts' must be a str or int "
                f"not a {type(event_id_ts)}"
            )
        encoded_room = self.quote_path(roomid)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/purge_history/{encoded_room}", 1),
            json=data
        )
        if resp.status_code == 200:
            return resp.json()["purge_id"]
        return self._handle_error(resp)

    def purge_history_status(self, purge_id: str) -> str:
        """Query the purge job status

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/purge_history_api.md#purge-status-query

        Args:
            purge_id (str): the purge id you want to query

        Returns:
            str: the status of the purge job
        """
        encoded_purge = self.quote_path(purge_id)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/purge_history_status/{encoded_purge}", 1)
        )
        if resp.status_code == 200:
            return resp.json()["status"]
        return self._handle_error(resp)

    def event_reports(
        self,
        limit: int = 100,
        _from: int = 0,
        recent_first: bool = True,
        userid: str = None,
        roomid: str = None,
        event_sender_user_id: str = None
    ) -> Contents:
        """Query all reported events

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/event_reports.md#show-reported-events

        Args:
            limit (int, optional): equivalent to "limit". Defaults to 100.
            _from (int, optional): equivalent to "from". Defaults to 0.
            recent_first (bool, optional): equivalent to "dir". True as "b" False as "f". Defaults to True. # noqa: E501
            userid (str, optional): equivalent to "user_id". Defaults to None.
            roomid (str, optional): equivalent to "room_id". Defaults to None.
            event_sender_user_id (str, optional): filter by reported event sender. Defaults to None. # noqa: E501

        Returns:
            Contents: list of reported events (empty Contents([], 0) when total is 0)
        """
        params = {
            "from": _from,
            "limit": limit,
            "dir": "b" if recent_first else "f",
        }
        if userid is not None:
            params["user_id"] = userid
        if roomid is not None:
            params["room_id"] = self.validate_room(roomid)
        if event_sender_user_id is not None:
            params["event_sender_user_id"] = event_sender_user_id

        resp = self.connection.request(
            "GET",
            self.admin_patterns("/event_reports", 1),
            params=params,
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(
                data["event_reports"],
                data["total"],
                data.get("next_token", None)
            )
        return self._handle_error(resp)

    def specific_event_report(self, reportid: int) -> dict:
        """Query specific event report

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/event_reports.md#show-details-of-a-specific-event-report

        Args:
            reportid (int): the report id

        Returns:
            dict: a dict with all details of the report
        """
        encoded_report = self.quote_path(reportid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/event_reports/{encoded_report}", 1)
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def delete_event_report(self, reportid: int) -> bool:
        """Delete a specific event report

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/event_reports.md#delete-a-specific-event-report

        Args:
            reportid (int): the report ID to delete

        Returns:
            bool: True on HTTP 200, or (False, error_dict) when suppressed
        """
        encoded_report = self.quote_path(reportid)
        resp = self.connection.request(
            "DELETE",
            self.admin_patterns(f"/event_reports/{encoded_report}", 1)
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def scheduled_tasks(
        self,
        action_name: Union[str, list] = None,
        resource_id: str = None,
        status: Union[str, list] = None,
        max_timestamp: int = None
    ) -> list:
        """List scheduled tasks

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/scheduled_tasks.md

        Args:
            action_name (Union[str, list], optional): filter by action name(s). Defaults to None.
            resource_id (str, optional): filter by resource ID. Defaults to None.
            status (Union[str, list], optional): filter by status(es). Defaults to None.
            max_timestamp (int, optional): filter tasks with timestamp_ms < max_timestamp. Defaults to None. # noqa: E501

        Returns:
            list: list of scheduled task dicts
        """
        params = []
        if action_name is not None:
            if isinstance(action_name, str):
                params.append(("action_name", action_name))
            elif isinstance(action_name, (list, tuple)):
                for name in action_name:
                    params.append(("action_name", name))
            else:
                raise TypeError("Argument 'action_name' must be str or list")
        if resource_id is not None:
            params.append(("resource_id", resource_id))
        if status is not None:
            statuses = [status] if isinstance(status, str) else list(status)
            for item in statuses:
                if item not in Management.SCHEDULED_TASK_STATUSES:
                    raise ValueError(
                        f"Invalid scheduled task status: {item}"
                    )
                params.append(("status", item))
        if max_timestamp is not None:
            if isinstance(max_timestamp, bool) or not isinstance(max_timestamp, int):
                raise TypeError(
                    f"Argument 'max_timestamp' must be an int not a {type(max_timestamp)}"
                )
            params.append(("max_timestamp", max_timestamp))

        resp = self.connection.request(
            "GET",
            self.admin_patterns("/scheduled_tasks", 1),
            params=params,
        )
        if resp.status_code == 200:
            return resp.json()["scheduled_tasks"]
        return self._handle_error(resp)

    def server_announcements(self) -> dict:
        """List configured server announcement rooms

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/server_announcements.md#list-announcement-rooms

        Returns:
            dict: raw response dict containing management_user_id and rooms
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/server_announcements", 1),
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def server_announcement(self, config_id: str) -> dict:
        """Get a configured server announcement room by config ID

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/server_announcements.md#get-an-announcement-room

        Args:
            config_id (str): configuration entry id of the announcement room

        Returns:
            dict: announcement room configuration entry
        """
        encoded_id = self.quote_path(config_id)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/server_announcements/{encoded_id}", 1),
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def send_server_announcement(
        self,
        config_id: str,
        content: dict,
        event_type: str = None
    ) -> dict:
        """Send an event to a server announcement room

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/server_announcements.md#send-an-announcement

        Args:
            config_id (str): configuration entry id of the announcement room
            content (dict): event content JSON object
            event_type (str, optional): non-state event type (defaults server-side to m.room.message). Defaults to None. # noqa: E501

        Returns:
            dict: dict containing event_id and room_id
        """
        if not isinstance(content, dict):
            raise TypeError(
                f"Argument 'content' must be a dict not a {type(content)}"
            )
        body = {"content": content}
        if event_type is not None:
            body["type"] = event_type
        encoded_id = self.quote_path(config_id)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(f"/server_announcements/{encoded_id}/send", 1),
            json=body,
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def send_server_announcement_txn(
        self,
        config_id: str,
        txn_id: str,
        content: dict,
        event_type: str = None
    ) -> dict:
        """Send an event idempotently to a server announcement room using a transaction ID

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/server_announcements.md#send-an-announcement

        Args:
            config_id (str): configuration entry id of the announcement room
            txn_id (str): transaction ID for idempotent delivery
            content (dict): event content JSON object
            event_type (str, optional): non-state event type (defaults server-side to m.room.message). Defaults to None. # noqa: E501

        Returns:
            dict: dict containing event_id and room_id
        """
        if not isinstance(content, dict):
            raise TypeError(
                f"Argument 'content' must be a dict not a {type(content)}"
            )
        body = {"content": content}
        if event_type is not None:
            body["type"] = event_type
        encoded_id = self.quote_path(config_id)
        encoded_txn = self.quote_path(txn_id)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(
                f"/server_announcements/{encoded_id}/send/{encoded_txn}",
                1
            ),
            json=body,
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def fetch_event(self, event_id: str) -> dict:
        """Fetch an event regardless of room membership

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/fetch_event.md

        Args:
            event_id (str): the event ID to fetch

        Returns:
            dict: event object
        """
        encoded_event = self.quote_path(event_id)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/fetch_event/{encoded_event}", 1),
        )
        if resp.status_code == 200:
            return resp.json()["event"]
        return self._handle_error(resp)

    def experimental_features_get(self, userid: str) -> dict:
        """Get experimental feature flags for a user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/experimental_features.md#listing-enabled-features

        Args:
            userid (str): the user ID to query

        Returns:
            dict: mapping of feature name to bool
        """
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/experimental_features/{encoded_user}", 1),
        )
        if resp.status_code == 200:
            return resp.json()["features"]
        return self._handle_error(resp)

    def experimental_features_set(self, userid: str, features: dict) -> bool:
        """Enable or disable experimental feature flags for a user

        https://github.com/element-hq/synapse/blob/develop/docs/admin_api/experimental_features.md#enablingdisabling-features

        Args:
            userid (str): the user ID to update
            features (dict): mapping of feature name to bool

        Returns:
            bool: True on HTTP 200, or (False, error_dict) when suppressed
        """
        if not isinstance(features, dict):
            raise TypeError(
                f"Argument 'features' must be a dict not a {type(features)}"
            )
        userid = self.validate_username(userid)
        encoded_user = self.quote_path(userid)
        resp = self.connection.request(
            "PUT",
            self.admin_patterns(f"/experimental_features/{encoded_user}", 1),
            json={"features": features},
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def background_updates_get(self) -> Tuple[bool, dict]:
        """Get the current status of background updates

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/background_updates.md#status

        Returns:
            Tuple[bool, dict]: whether background updates is enabled, details of current updates  # noqa: E501
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/background_updates/status", 1)
        )
        if resp.status_code == 200:
            data = resp.json()
            return data["enabled"], data["current_updates"]
        return self._handle_error(resp)

    def background_updates_enabled(self) -> bool:
        """Check whether background updates are currently enabled

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/background_updates.md#enabled

        Returns:
            bool: whether background updates are enabled
        """
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/background_updates/enabled", 1)
        )
        if resp.status_code == 200:
            return resp.json()["enabled"]
        return self._handle_error(resp)

    def background_updates_set(self, enabled: bool) -> bool:
        """Pause or resume background updates

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/background_updates.md#enabled

        Args:
            enabled (bool, optional): True to enable, False to disable background updates.  # noqa: E501

        Returns:
            bool: whether the background updates are now enabled or disabled. True means enabled, False means disabled.
        """
        if not isinstance(enabled, bool):
            raise TypeError(
                f"Argument 'enabled' must be a bool not a {type(enabled)}"
            )
        resp = self.connection.request(
            "POST",
            self.admin_patterns("/background_updates/enabled", 1),
            json={"enabled": enabled}
        )
        if resp.status_code == 200:
            return resp.json()["enabled"]
        return self._handle_error(resp)

    def background_updates_run(
        self,
        job_name: str,
        old_key: str = None,
        before_ts: int = None
    ) -> dict:
        """Run a background update job

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/background_updates.md#run

        Args:
            job_name (str): job name ("populate_stats_process_rooms", "regenerate_directory", or "event_resign").  # noqa: E501
            old_key (str, optional): for event_resign, only re-sign events verifying against this key. Defaults to None. # noqa: E501
            before_ts (int, optional): for event_resign, only re-sign events with received_ts < before_ts. Defaults to None. # noqa: E501

        Returns:
            dict: response JSON object
        """
        jobs = {
            "populate_stats_process_rooms",
            "regenerate_directory",
            "event_resign",
        }
        if job_name not in jobs:
            raise ValueError(
                "Value of job_name can only be one of: "
                "populate_stats_process_rooms, regenerate_directory, or event_resign"
            )
        body = {"job_name": job_name}
        if job_name == "event_resign":
            if old_key is not None:
                body["old_key"] = old_key
            if before_ts is not None:
                if isinstance(before_ts, bool) or not isinstance(before_ts, int):
                    raise TypeError(
                        f"Argument 'before_ts' must be an int not a {type(before_ts)}"
                    )
                body["before_ts"] = before_ts
        resp = self.connection.request(
            "POST",
            self.admin_patterns("/background_updates/start_job", 1),
            json=body
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def federation_list(
        self,
        _from: int = 0,
        limit: int = 100,
        orderby: str = None,
        _dir: str = "f",
        destination: str = None
    ) -> Contents:
        """List infomation of retrying timing for all remote servers

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/federation.md#federation-api
        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/federation.md#list-of-destinations
        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/federation.md#destination-details-api

        Args:
            _from (int, optional): equivalent to "from". Defaults to 0.
            limit (int, optional): equivalent to "limit". Defaults to 100.
            order_by (int, optional): equivalent to "order_by". Defaults to None. # noqa: E501
            _dir (str, optional): equivalent to "dir". Defaults to "f".
            destination (str, optional): show only the specified remote server. Defaults to None (no specification).

        Returns:
            Contents: list of timing information of current destination
        """
        if _dir not in ("f", "b"):
            raise ValueError("Argument '_dir' must be 'f' or 'b'")
        if orderby is not None:
            valid_orders = {
                "destination",
                "retry_last_ts",
                "retry_interval",
                "failure_ts",
                "last_successful_stream_ordering",
            }
            if not isinstance(orderby, str):
                raise TypeError(
                    f"Argument 'orderby' must be a str not a {type(orderby)}"
                )
            if orderby not in valid_orders:
                raise ValueError(
                    "Argument 'orderby' must be one of: "
                    + ", ".join(sorted(valid_orders))
                )
        if destination is not None:
            if not isinstance(destination, str):
                raise TypeError(
                    f"Argument 'destination' must be a str not a {type(destination)}"
                )
            if not destination:
                raise ValueError("Argument 'destination' must be a non-empty str")
            return self._federation_list(destination)

        params = {"from": _from, "limit": limit, "dir": _dir}
        if orderby is not None:
            params["order_by"] = orderby
        resp = self.connection.request(
            "GET",
            self.admin_patterns("/federation/destinations", 1),
            params=params
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(
                data["destinations"],
                data["total"],
                data.get("next_token", None)
            )
        return self._handle_error(resp)

    def _federation_list(self, destination: str) -> dict:
        """Query the retry timing details of a specific remote server

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/federation.md#destination-details-api

        Args:
            destination (str): show only the specified remote server.

        Returns:
            dict: details of retry timing
        """
        if not isinstance(destination, str):
            raise TypeError(
                f"Argument 'destination' must be a str not a {type(destination)}"
            )
        if not destination:
            raise ValueError("Argument 'destination' must be a non-empty str")
        encoded_dest = self.quote_path(destination)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(f"/federation/destinations/{encoded_dest}", 1)
        )
        if resp.status_code == 200:
            return resp.json()
        return self._handle_error(resp)

    def reset_connection(self, destination: str) -> bool:
        """Reset the connection timeout for a specific destination

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/federation.md#reset-connection-timeout

        Args:
            destination (str): the remote destination

        Returns:
            bool: whether or not the connection reset successfully
        """
        encoded_dest = self.quote_path(destination)
        resp = self.connection.request(
            "POST",
            self.admin_patterns(
                f"/federation/destinations/{encoded_dest}/reset_connection",
                1
            ),
            json={}
        )
        if resp.status_code == 200:
            return True
        return self._handle_error(resp)

    def federation_room(
        self,
        destination: str,
        _from: int = 0,
        limit: int = 100,
        _dir: str = "f"
    ) -> Contents:
        """Fetch roms federated with remote destination

        https://github.com/element-hq/synapse/blob/develop/docs/usage/administration/admin_api/federation.md#destination-rooms

        Args:
            destination (str): the remote destination
            _from (int, optional): equivalent to "from". Defaults to 0.
            limit (int, optional): equivalent to "limit". Defaults to 100.
            _dir (str, optional): equivalent to "dir". Defaults to "f".

        Returns:
            Contents: A list of federated room
        """
        if not isinstance(destination, str):
            raise TypeError(
                f"Argument 'destination' must be a str not a {type(destination)}"
            )
        if not destination:
            raise ValueError("Argument 'destination' must be a non-empty str")
        if _dir not in ("f", "b"):
            raise ValueError("Argument '_dir' must be 'f' or 'b'")
        encoded_dest = self.quote_path(destination)
        resp = self.connection.request(
            "GET",
            self.admin_patterns(
                f"/federation/destinations/{encoded_dest}/rooms",
                1
            ),
            params={"from": _from, "limit": limit, "dir": _dir}
        )
        if resp.status_code == 200:
            data = resp.json()
            return Contents(
                data["rooms"],
                data["total"],
                data.get("next_token", None)
            )
        return self._handle_error(resp)
