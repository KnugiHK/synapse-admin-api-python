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

import httpx
import os
import re
from configparser import ConfigParser
from datetime import datetime
from getpass import getpass
from pathlib import Path
from stat import S_IREAD, S_IWRITE
from typing import Tuple, Any, Union
from urllib.parse import quote

USER_MEDIA_ORDER = {
    "media_id", "upload_name", "created_ts", "last_access_ts",
    "media_length", "media_type", "quarantined_by", "safe_from_quarantine"
}

# Room IDs in newer room versions (MSC4291) are domainless opaque IDs.
DOMAINLESS_ROOM_ID = re.compile(r"^![A-Za-z0-9_-]{43}$")


class SynapseException(Exception):
    """Error returned from the Admin API"""

    def __init__(self, code, msg):
        self.code = code
        self.msg = msg
        super().__init__(self.msg)

    def __str__(self):
        return f"SynapseException: [{self.code}] {self.msg}"


class Utility():
    """Some utilities"""

    port_re = re.compile(r":[0-9]{1,5}/?$")
    http_re = re.compile(r"^https?://")
    mime_map = {
        b"\xff\xd8": "image/jpeg", b"\x42\x4D": "image/bmp",
        b"\x89\x50\x4E\x47\x0D\x0A\x1A\x0A": "image/png",
        b"\x49\x49\x2A\x00": "image/tiff", b"\x4D\x4D\x00\x2A": "image/tiff",
        b"\x47\x49\x46\x38\x37\x61": "image/gif",
        b"\x47\x49\x46\x38\x39\x61": "image/gif",
        b"\xFF\xFB": "audio/mpeg", b"\xFF\xF3": "audio/mpeg",
        b"\xFF\xF2": "audio/mpeg", b"\x4F\x67\x67\x53": "audio/ogg",
        b"\x4F\x70\x75\x73\x48\x65\x61\x64": "audio/opus",
        b"\x1A\x45\xDF\xA3": "video/webm",
        b"\x66\x74\x79\x70\x69\x73\x6F\x6D": "video/mp4",
    }

    @staticmethod
    def get_bool(boolean: bool) -> str:
        """Covert Python bool to str

        Returns:
            str: string "true" or "false"
        """
        if not isinstance(boolean, bool):
            raise TypeError("Argument 'boolean' must be a "
                            f"bool not a {type(boolean)}")
        if boolean:
            return "true"
        else:
            return "false"

    @staticmethod
    def get_current_time(offset: int = 0) -> int:
        """Get the current timestamp in millisecond

        Args:
            offset (int, optional): offset to the current time. Defaults to 0.

        Returns:
            int: current timestamp in millisecond
        """
        return int((datetime.now().timestamp()) * 1000) + offset

    @staticmethod
    def get_password(
        prompt: str = "Enter a password: ",
        validate: bool = True
    ) -> str:
        """Get a password interactively

        Args:
            prompt (str, optional): String to ask for input. Defaults to "Enter a password: ". # noqa: E501

        Returns:
            str: the password user entered
        """
        password = getpass(prompt)
        if validate:
            again = getpass("Enter the password again: ")
            if password == again:
                return password
            else:
                print("The passwords you entered are not the same, try again.")
                return Utility.get_password(prompt)
        else:
            return password

    @staticmethod
    def guess_type(stream: bytes) -> str:
        """Provide very limited guesses on the mime type base on the magic of the stream  # noqa: E501

        Args:
            stream (bytes): the stream

        Returns:
            str: mime type
        """
        for magic, mime in Utility.mime_map.items():
            num = len(magic)
            if stream[:num] == magic:
                return mime
        return None


class _BaseContents():
    """Base class for Contents"""

    @property
    def total(self):
        return self._total

    @property
    def next(self):
        return self._next

    @property
    def prev(self):
        return self._prev

    @property
    def offset(self):
        return self._offset


class Contents(list, _BaseContents):
    """Custom list class to handle data with next token and the total number of wanted data  # noqa: E501

    This is basically the same as list plus pagination properties (total, next, prev, offset). """

    def __init__(
        self,
        data: list,
        total: int,
        next_token: Union[str, int] = None,
        prev_token: Union[str, int] = None,
        offset: int = None
    ):
        if not isinstance(total, int):
            raise TypeError("Argument total must be int")
        if (next_token is not None and not isinstance(next_token, str)
                and not isinstance(next_token, int)):
            raise TypeError("Argument next_token must be str or int")
        if (prev_token is not None and not isinstance(prev_token, str)
                and not isinstance(prev_token, int)):
            raise TypeError("Argument prev_token must be str or int")
        if (offset is not None and (isinstance(offset, bool) or not isinstance(offset, int))):
            raise TypeError("Argument offset must be int")

        self._total, self._next = total, next_token
        self._prev, self._offset = prev_token, offset
        super(Contents, self).__init__(data)


class Admin():
    """Base class for storing common variable read configuration"""

    def __init__(
        self,
        server_addr: str = None,
        server_port: int = 443,
        access_token: str = None,
        server_protocol: str = None,
        suppress_exception: bool = False
    ) -> None:
        """
        Args:
            server_addr (str, optional): homeserver address. Defaults to None.
            server_port (int, optional): homeserver listening port. Defaults to 443.
            access_token (str, optional): access token that has admin power. Defaults to None.
            server_protocol (str, optional): "http://" or "https://". Defaults to None.
            suppress_exception (bool, optional): suppress exception or not, if not return False and the error in dict. Defaults to False. # noqa: E501
        """
        if server_addr is not None and access_token is not None:
            self.access_token = access_token
            self.server_addr = server_addr
            self.server_port = server_port
            if server_protocol is None:
                self.server_protocol = \
                    self._parse_protocol_by_port(server_port)
            else:
                if "://" not in server_protocol:
                    self.server_protocol = server_protocol + "://"
                else:
                    self.server_protocol = server_protocol
        else:
            # If homeserver address or/and access token are
            # not provided, read from configuration file
            if os.name == "nt":
                path = os.path.join(
                    f"{os.environ['APPDATA']}\\Synapse-Admin-API\\")
                if not os.path.isdir(path):
                    os.makedirs(path)
            else:
                path = str(Path.home())

            self.config_path = os.path.join(path, "api.cfg")
            if os.path.isfile(self.config_path):
                self.read_config(self.config_path)
            else:
                # If configuration file not found, create one
                self.create_config()
        self._create_header()
        self._create_conn()
        self.suppress_exception = suppress_exception

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        ...

    def _create_conn(self) -> bool:
        """Create connection to the homeserver"""
        self.connection = HTTPConnection(
            self.server_protocol,
            self.server_addr,
            self.server_port,
            self.header
        )
        return True

    def _create_header(self) -> None:
        """Create header for connection"""
        from .__init__ import __version__
        self.header = {
            "Authorization": f"Bearer {self.access_token}",
            "User-Agent": f"matrix-synpase-admin-python/{__version__}"
        }

    def create_config(
        self,
        protocol: str = None,
        host: str = None,
        port: int = None,
        access_token: str = None,
        save_to_file: int = False
    ) -> bool:
        """Create configuration (interactively)

        Args:
            protocol (str, optional): "http://" or "https://". Defaults to None. # noqa: E501
            host (str, optional): homeserver address. Defaults to None.
            port (int, optional): homeserver listening port. Defaults to None.
            access_token (str, optional): access token that has admin privilege. Defaults to None. # noqa: E501
            save_to_file (int, optional): whether or not save the configuration to a file. Defaults to False. # noqa: E501

        Returns:
            bool: configuration saved
        """
        if (protocol is None or host is None
                or port is None or access_token is None):
            while True:
                url = input(
                    "Enter the homeserver URL with port "
                    "(e.g. https://example.com:443): "
                )
                try:
                    protocol, host, port = self._parse_homeserver_url(url)
                except ValueError as e:
                    print(e)
                    continue
                else:
                    break
            while True:
                access_token = input(
                    "Enter the access token (leave blank to"
                    "get the access token by logging in): "
                )
                if access_token == "":
                    from synapse_admin.client import ClientAPI
                    access_token = ClientAPI.admin_login(
                        protocol,
                        host,
                        port,
                        suppress_exception=True
                    )
                    if not access_token:
                        print(
                            "The account you logged in is not a server admin "
                            "or you entered an invalid username/password."
                        )
                        continue
                    else:
                        print("Token retrieved successfully")
                break
            while save_to_file not in {"y", "n", ""}:
                save_to_file = input("Save to a config file? (Y/n) ").lower()

        self.server_protocol = protocol
        self.server_addr = host
        self.server_port = int(port)
        self.access_token = access_token
        if (save_to_file == "n" or isinstance(save_to_file, bool)
                and not save_to_file):
            return True
        return self._save_config(protocol, host, port, access_token)

    def _parse_homeserver_url(self, url: str) -> Tuple[str, str, int]:
        """Parse a given URL to three parts.

        Args:
            url (str): URL that is needed to be parsed

        Raises:
            ValueError: Raised if neither port or protocol is specified

        Returns:
            Tuple[str, str, int]: protocol, host, port
        """
        port = Utility.port_re.search(url)
        protocol = Utility.http_re.search(url)
        if port is None:
            if protocol is None:
                raise ValueError(
                    "You must specify at least "
                    "a port or a HTTP protocol"
                )
            elif protocol[0] == "https://":
                port = 443
            elif protocol[0] == "http://":
                port = 80
        else:
            port = int(port[0][1:].replace("/", ""))
            if protocol is None:
                protocol = self._parse_protocol_by_port(port)
        if protocol is not None and isinstance(protocol, re.Match):
            protocol = protocol[0]

        host = url
        if protocol is not None:
            host = host.replace(protocol, "")
        if port is not None:
            host = host.replace(f":{port}", "")
        if host[-1] == "/":
            host = host[:-1]

        return protocol, host, port

    def _parse_protocol_by_port(self, port: int) -> str:
        """Parse the given port to protocol automatically

        Args:
            port (int): port that is needed to be parsed

        Raises:
            ValueError: raised if the port is not 80 or 8008 or 443 or 8443

        Returns:
            str: either "http://" or "https://"
        """
        if port == 80 or port == 8008:
            return "http://"
        elif port == 443 or port == 8443:
            return "https://"
        else:
            raise ValueError(
                "Cannot determine the protocol "
                f"automatically by the port {port}."
            )

    def _save_config(
        self,
        protocol: str,
        host: str,
        port: int,
        token: str
    ) -> bool:
        """Write the configuration to a file

        Args:
            protocol (str): "http://" or "https://". Defaults to None.
            host (str): homeserver address. Defaults to None.
            port (int): homeserver listening port. Defaults to None.
            token (str): access token that has admin privilege. Defaults to None. # noqa: E501

        Returns:
            bool: Success or not
        """
        config = ConfigParser()
        config['DEFAULT'] = {
            'protocol': protocol,
            'homeserver': host,
            'port': port,
            'token': token
        }
        with open(self.config_path, 'w') as configfile:
            config.write(configfile)

        if os.name == "nt":
            import subprocess
            command = (
                "icacls <file> /reset && "
                "icacls <file> /grant <user:permission> && "
                "icacls <file> /inheritance:d && "
                "icacls <file> /remove *S-1-1-0 *S-1-5-11 "
                "*S-1-5-32-544 *S-1-5-32-545 *S-1-5-18"
            ).split(" ")
            # Handle space
            command[7] = f"{os.getlogin()}:rw"
            command[1] = command[5] = self.config_path
            command[10] = command[14] = command[1]
            result = subprocess.run(command, shell=True)
            if result.returncode != 0:
                print(
                    "[WARN] Error occur while setting "
                    "configurion file's permission."
                )
        else:
            try:
                os.chmod(self.config_path, S_IREAD ^ S_IWRITE)
            except PermissionError:
                print(
                    "[WARN] Got permission denied while "
                    "setting configurion file's permission."
                )

        return True

    def modify_config(
        self,
        server_addr: str = None,
        server_port: int = None,
        access_token: str = None,
        server_protocol: str = None,
        save_to_file: bool = True
    ) -> bool:
        """Modifying the current configuration

        Args:
            server_addr (str, optional): homeserver address. Defaults to None.
            server_port (int, optional): homeserver listening port. Defaults to None. # noqa: E501
            access_token (str, optional): access token that has admin privilege. Defaults to None. # noqa: E501
            server_protocol (str, optional): "http://" or "https://". Defaults to None. # noqa: E501
            save_to_file (bool, optional): whether or not save the configuration to a file. Defaults to True. # noqa: E501

        Returns:
            bool: success or not
        """
        if (server_addr is None and server_port is None
                and access_token is None and server_protocol is None):
            self.create_config()
            self._create_header()
            return self._create_conn()

        if server_addr is not None:
            self.server_addr = server_addr
        if access_token is not None:
            self.access_token = access_token
            self._create_header()
        if server_port is not None:
            self.server_port = server_port
        if server_protocol is not None:
            self.server_protocol = server_protocol

        self._create_conn()

        if save_to_file:
            return self._save_config(
                self.server_protocol,
                self.server_addr,
                self.server_port,
                self.access_token
            )
        return True

    def read_config(self, config_path: str) -> bool:
        """Read configuration from given path

        Args:
            config_path (str): Path to configuration file

        Returns:
            bool: success or not
        """
        config = ConfigParser()
        config.sections()
        config.read(config_path)
        self.server_protocol = config.get("DEFAULT", "protocol")
        self.server_addr = config.get("DEFAULT", "homeserver")
        self.access_token = config.get("DEFAULT", "token")
        self.server_port = int(config.get("DEFAULT", "port"))
        return True

    def validate_server(self, string: str) -> str:
        """Validate the homeserver part of a given ID. If necessary add the homeserver address. # noqa: E501

        Args:
            string (str): User/Room/Media ID

        Returns:
            str: ID with validated homeserver address part
        """
        if ":" not in string:
            string = string + f":{self.server_addr}"
        return string

    def quote_path(self, value: Any) -> str:
        """URL-encode a path component including reserved characters.

        Args:
            value (Any): path segment value

        Returns:
            str: percent-encoded path segment
        """
        return quote(str(value), safe="")

    def validate_username(self, user: str) -> str:
        """Validate a user ID. If necessary add the user id identifier (@).

        Args:
            user (str): User ID (without @ and homeserver address part are also accepted) # noqa: E501

        Raises:
            ValueError: if user is empty.

        Returns:
            str: validated user ID
        """
        if not user:
            raise ValueError("user must be a non-empty string")
        user = self.validate_server(user)
        if user[0] != "@":
            user = "@" + user
        return user

    def validate_room(self, roomid: str) -> str:
        """Validate a room ID. If necessary add the room id identifier (!).

        Args:
            roomid (str): room ID (without ! and homeserver address part are also accepted) # noqa: E501

        Raises:
            ValueError: if roomid is empty.

        Returns:
            str: validated room ID
        """
        if not roomid:
            raise ValueError("roomid must be a non-empty string")
        if DOMAINLESS_ROOM_ID.match(roomid):
            return roomid
        if DOMAINLESS_ROOM_ID.match("!" + roomid):
            return "!" + roomid
        roomid = self.validate_server(roomid)
        if roomid[0] != "!":
            roomid = "!" + roomid
        return roomid

    def validate_room_or_alias(self, room_id_or_alias: str) -> str:
        """Validate a room ID or room alias.

        Args:
            room_id_or_alias (str): room ID (`!room:server`), alias (`#alias:server`),
                or local room shorthand without `!` / server part.

        Raises:
            ValueError: if room_id_or_alias is empty.

        Returns:
            str: validated room ID or room alias
        """
        if not room_id_or_alias:
            raise ValueError("room_id_or_alias must be a non-empty string")
        if DOMAINLESS_ROOM_ID.match(room_id_or_alias):
            return room_id_or_alias
        if DOMAINLESS_ROOM_ID.match("!" + room_id_or_alias):
            return "!" + room_id_or_alias
        if room_id_or_alias.startswith(("!", "#")):
            return self.validate_server(room_id_or_alias)
        return "!" + self.validate_server(room_id_or_alias)

    def validate_alias(self, alias: str) -> str:
        """Validate an alias. If necessary add the alias identifier (#).

        Args:
            alias (str): alias (without # and homeserver address part are also accepted) # noqa: E501

        Returns:
            str: validated alias
        """
        alias = self.validate_server(alias)
        if alias[0] != "#":
            alias = "#" + alias
        return alias

    def _handle_error(self, resp: httpx.Response) -> Tuple[bool, dict]:
        """Handle a non-200 HTTP response respecting suppress_exception.

        Args:
            resp (httpx.Response): error response from Synapse

        Raises:
            SynapseException: when suppress_exception is False

        Returns:
            Tuple[bool, dict]: (False, response JSON) when suppress_exception is True
        """
        try:
            data = resp.json()
        except ValueError:
            data = {"errcode": f"HTTP_{resp.status_code}", "error": resp.text}
        if self.suppress_exception:
            return False, data
        raise SynapseException(
            data.get("errcode", f"HTTP_{resp.status_code}"),
            data.get("error", resp.text),
        )

    def admin_patterns(self, path: str, version: int = 1) -> str:
        """Constructing an admin API endpoint url

        Args:
            path (str): the path after r'/_synapse/admin/v[1-3]/?'. The first slash in path is optional. # noqa: E501
            version (int, optional): the version of the API endpoint. Defaults to 1.

        Returns:
            str: admin API endpoint url
        """
        base = "/_synapse/admin/"
        if path[0] != "/":
            path = "/" + path
        return f"{base}v{version}{path}"

    def extract_media_id(self, uri: str) -> str:
        """Extract media id from mxc media URI

        Args:
            uri (str): the URI needed to be cleaned

        Returns:
            str: clean media id
        """
        if uri[:6] == "mxc://":
            uri = uri.split("/")[-1]
        return uri


class Client(httpx.Client):
    """Some custom behavior based on httpx.Client"""

    def delete(self, url: str, json: dict = None, **kwargs: Any) -> httpx.Response:
        """Allow a DELETE request to include a JSON body and extra httpx kwargs

        Args:
            url (str): URL of the API endpoint.
            json (dict, optional): the JSON body in dict. Defaults to None.

        Returns:
            httpx.Response
        """
        if json is not None:
            return self.request("DELETE", url, json=json, **kwargs)
        return self.request("DELETE", url, **kwargs)


class HTTPConnection():
    """A helper class for the compatibility of old version of synapse_admin"""

    def __init__(
        self,
        protocol: str,
        host: str,
        port: int,
        headers: str
    ):
        self.headers = headers
        self.protocol = protocol
        self.host = host
        self.port = port
        self.conn = Client(headers=self.headers)
        self.method_map = {
            "GET": self.conn.get,
            "POST": self.conn.post,
            "PUT": self.conn.put,
            "DELETE": self.conn.delete,
        }
        self.base_url = f"{self.protocol}{self.host}:{self.port}"

    def request(
        self,
        method: str,
        path: str,
        json: Any = None,
        **kwargs: Any
    ) -> httpx.Response:
        """Determine the correct HTTP method to be used and fire the request

        Args:
            method (str): the HTTP method: (GET|POST|PUT|DELETE)
            path (str): the path of the API endpoint (without the protocol and host part) # noqa: E501
            json (Any, optional): a JSON body if any. Defaults to None.

        Returns:
            httpx.Response
        """
        url = self.base_url + path
        request = self.method_map[method]
        if json is not None:
            return request(url, json=json, **kwargs)
        return request(url, **kwargs)
