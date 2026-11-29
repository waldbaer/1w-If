import re
import secrets
import time
from dataclasses import dataclass
from typing import Any

import requests

from tests.env.config_model import ConfigModel
from tests.env.html_page import HtmlPage, parse_uptime_s
from tests.env.log_socket import LogSocket
from tests.env.logger import Logger
from tests.env.web_interface import (
    CONFIG_CHECKBOXES,
    CONFIG_PAGE,
    DASHBOARD,
    LOGIN_PAGE,
    LOGIN_SUCCESS,
    LOGOUT,
    OTA_UPDATE,
    RESTART,
    SAVE,
    SESSION_COOKIE_NAME,
    SESSION_TOKEN_BYTES,
)

logger = Logger.get(__name__)

# Sentinel: send the token of this client's login (default of every request).
USE_SESSION: Any = object()


def forged_token() -> str:
    """Random token in the format of a real session token.

    Returns:
        The token.
    """
    return secrets.token_hex(SESSION_TOKEN_BYTES)


def invalid_firmware_image(size: int = 64 * 1024) -> bytes:
    """Random bytes that are not a firmware image: an ESP32 image starts with the magic byte 0xE9.

    Returns:
        The invalid image.
    """
    return b"\x00" + secrets.token_bytes(size - 1)


def assert_redirect_to_login(response: requests.Response) -> None:
    assert response.status_code == 302, f"Expected 302, got {response.status_code}: {response.text[:100]!r}"
    assert response.headers.get("Location") == LOGIN_PAGE


def unique_user_name() -> str:
    """User name for a login attempt that marks a log line: 'pytest-' + 16 hex digits (longer than 15 characters).

    Returns:
        A new unique user name.
    """
    return f"pytest-{secrets.token_hex(8)}"


def login_attempt_pattern(user: str) -> re.Pattern[str]:
    """Log line of a login attempt: '[WebServer] Checking login from user '<user>''.

    Returns:
        The compiled pattern.
    """
    return re.compile(rf"\[WebServer\] Checking login from user '{re.escape(user)}'$")


@dataclass(frozen=True)
class SetCookie:
    name: str
    value: str
    attributes: dict[str, str]  # lower-case attribute name -> value ("" for flags)

    @staticmethod
    def parse(header: str) -> "SetCookie":
        parts = [part.strip() for part in header.split(";")]
        name, _, value = parts[0].partition("=")
        attributes = {}
        for part in parts[1:]:
            key, _, attribute_value = part.partition("=")
            attributes[key.strip().lower()] = attribute_value.strip()
        return SetCookie(name=name, value=value, attributes=attributes)


class WebClient:
    """HTTP client for the board's web interface.

    - Redirects are never followed, so tests see 302 and Location.
    - The session cookie is sent as an explicit Cookie header instead of a cookie jar. A jar would drop the cookie
      after its Max-Age and hide whether the board itself ends the session; the header also allows forged tokens.
    """

    REQUEST_TIMEOUT_S = 20.0
    UPLOAD_TIMEOUT_S = 300.0

    def __init__(self, host: str, user: str, password: str) -> None:
        self.host = host
        self.base_url = f"http://{host}"
        self.user = user
        self.password = password
        self.token: str | None = None

    @staticmethod
    def from_config(env_config: ConfigModel) -> "WebClient":
        return WebClient(env_config.board.host, env_config.web.user, env_config.web.password)

    # ---- Requests ----

    def request(self, method: str, path: str, *, token: str | None = USE_SESSION, **kwargs: Any) -> requests.Response:  # noqa: ANN401
        headers = dict(kwargs.pop("headers", {}) or {})
        token = self.token if token is USE_SESSION else token
        if token is not None:
            headers["Cookie"] = f"{SESSION_COOKIE_NAME}={token}"
        kwargs.setdefault("timeout", self.REQUEST_TIMEOUT_S)
        response = requests.request(method, self.base_url + path, headers=headers, allow_redirects=False, **kwargs)
        # The board sends text/html and text/plain without charset; its pages are UTF-8 (<meta charset="UTF-8">).
        response.encoding = "utf-8"
        logger.debug(f"[HTTP] {method} {path} -> {response.status_code}")
        return response

    def get(self, path: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> requests.Response:  # noqa: ANN401
        return self.request("POST", path, **kwargs)

    # ---- Login / Logout ----

    def login(self, user: str | None = None, password: str | None = None) -> requests.Response:
        """Posts the login form; on success the session token is used for the following requests.

        Returns:
            The login response.
        """
        data = {"user": self.user if user is None else user, "pass": self.password if password is None else password}
        return self.post_login(data)

    def post_login(self, data: dict[str, str]) -> requests.Response:
        response = self.post(LOGIN_PAGE, data=data, token=None)
        if response.status_code == 200 and response.text == LOGIN_SUCCESS:
            self.token = self.session_cookie(response).value
        return response

    def ensure_login(self) -> str:
        response = self.login()
        assert response.status_code == 200, f"Login failed: {response.status_code} {response.text!r}"
        assert response.text == LOGIN_SUCCESS
        assert self.token
        return self.token

    def logout(self) -> requests.Response:
        return self.get(LOGOUT)

    @staticmethod
    def session_cookie(response: requests.Response) -> SetCookie:
        header = response.headers.get("Set-Cookie")
        assert header is not None, "Response sets no cookie"
        cookie = SetCookie.parse(header)
        assert cookie.name == SESSION_COOKIE_NAME, f"Unexpected cookie: {header!r}"
        return cookie

    # ---- Pages ----

    def page(self, path: str, token: str | None = USE_SESSION) -> HtmlPage:
        response = self.get(path, token=token)
        assert response.status_code == 200, f"GET {path}: {response.status_code} {response.headers.get('Location')}"
        return HtmlPage(response.text)

    def dashboard(self) -> dict[str, str]:
        return self.page(DASHBOARD).dashboard_values()

    def uptime_s(self) -> float:
        return parse_uptime_s(self.dashboard()["Uptime"])

    def config_values(self) -> dict[str, str | bool]:
        return self.page(CONFIG_PAGE).config_values()

    def save_config(self, values: dict[str, str | bool], **kwargs: Any) -> requests.Response:  # noqa: ANN401
        """Posts the configuration form like a browser: checkboxes are sent only when checked.

        Returns:
            The save response.
        """
        data = {}
        for name, value in values.items():
            if name in CONFIG_CHECKBOXES:
                if value:
                    data[name] = "on"
            else:
                data[name] = str(value)
        return self.post(SAVE, data=data, **kwargs)

    # ---- Actions ----

    def restart(self, **kwargs: Any) -> requests.Response:  # noqa: ANN401
        return self.get(RESTART, **kwargs)

    def upload_firmware(self, content: bytes, filename: str = "firmware.bin", **kwargs: Any) -> requests.Response:  # noqa: ANN401
        kwargs.setdefault("timeout", self.UPLOAD_TIMEOUT_S)
        files = {"firmware": (filename, content, "application/octet-stream")}
        return self.post(OTA_UPDATE, files=files, **kwargs)

    # ---- Board state ----

    def is_up(self, timeout_s: float = 3.0) -> bool:
        try:
            return self.get(LOGIN_PAGE, token=None, timeout=timeout_s).status_code == 200
        except requests.RequestException:
            return False

    def wait_until_up(self, timeout_s: float) -> None:
        deadline = time.monotonic() + timeout_s
        while not self.is_up():
            assert time.monotonic() < deadline, f"Board {self.host} does not answer within {timeout_s}s"
            time.sleep(0.5)

    def wait_for_restart(self, requested_at: float, timeout_s: float, log_socket: LogSocket | None = None) -> float:
        """Waits until the board has restarted after a request sent at `requested_at` (time.monotonic()).

        A restart is detected when the log WebSocket closes (if given), the board answers GET /login again, and the
        dashboard uptime is shorter than the time since the request. Logs in again, because a restart ends all sessions.

        Returns:
            Seconds from the request until the board answered again.

        Raises:
            AssertionError: the board did not restart and come back within the timeout.
        """
        if log_socket is not None:
            assert log_socket.wait_closed(timeout_s), f"Log WebSocket still open {timeout_s}s after the request"
            logger.info(f"Log WebSocket closed {time.monotonic() - requested_at:.1f}s after the request")
        deadline = requested_at + timeout_s
        while time.monotonic() < deadline:
            if self.is_up():
                up_after_s = time.monotonic() - requested_at
                self.ensure_login()
                uptime_s = self.uptime_s()
                since_request_s = time.monotonic() - requested_at
                if uptime_s < since_request_s:
                    logger.info(f"Board answers again {up_after_s:.1f}s after the request (uptime {uptime_s:.1f}s)")
                    return up_after_s
                logger.debug(f"Not restarted yet: uptime {uptime_s:.1f}s >= {since_request_s:.1f}s since request")
            time.sleep(0.5)
        raise AssertionError(f"Board {self.host} did not come back from a restart within {timeout_s}s")

    def assert_no_restart(
        self, uptime_before_s: float, measured_at: float, log_socket: LogSocket | None = None, observe_s: float = 3.0
    ) -> None:
        """Observes the board for `observe_s` (restart delay 1 s plus margin) and asserts that it did not restart.

        `uptime_before_s` is the dashboard uptime read at `measured_at` (time.monotonic()).
        """
        time.sleep(observe_s)
        if log_socket is not None:
            assert not log_socket.closed, "Log WebSocket closed: the board restarted"
        uptime_s = self.uptime_s()
        elapsed_s = time.monotonic() - measured_at
        assert uptime_s >= uptime_before_s + elapsed_s - 2.0, (
            f"Board restarted: uptime {uptime_s:.1f}s, expected at least {uptime_before_s + elapsed_s - 2.0:.1f}s"
        )
