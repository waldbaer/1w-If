import json
import re
import threading
import time

import websocket

from tests.env.config_model import ConfigModel
from tests.env.log_line import LogLine
from tests.env.logger import Logger

logger = Logger.get(__name__)

CONNECTED_PATTERN = re.compile(r"\[WebServer\] client (\d+) connected to WebSocket$")


class LogSocket:
    """Captures the log WebSocket (ws://<host>/) in a background thread.

    The board sends the log history to a new client first and only then logs 'client <id> connected to WebSocket'.
    Client ids only increase, so the connected line with the highest id belongs to this client: lines before it are
    the history, lines after it are live.

    A restart resets the board without closing its TCP connections, so the socket pings the board and counts as
    closed when no pong arrives within PONG_TIMEOUT_S.
    """

    CONNECT_TIMEOUT_S = 10.0
    HISTORY_TIMEOUT_S = 10.0
    SETTLE_S = 0.5  # no connected line with a higher id within this time: the highest one is ours
    PING_INTERVAL_S = 0.5
    PONG_TIMEOUT_S = 4.0

    def __init__(self, host: str) -> None:
        self.url = f"ws://{host}/"
        self.messages: list[str] = []  # raw text messages
        self.lines: list[str] = []  # log lines in order of arrival
        self.client_id: int | None = None
        self._connected_index: int | None = None
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._ws: websocket.WebSocket | None = None
        self._thread: threading.Thread | None = None
        self._keepalive_thread: threading.Thread | None = None
        self._last_pong = 0.0

    @staticmethod
    def from_config(env_config: ConfigModel) -> "LogSocket":
        return LogSocket(env_config.board.host)

    # ---- Connection ----

    def connect(self) -> "LogSocket":
        logger.debug(f"[LogSocket] Connecting to {self.url}")
        self._ws = websocket.create_connection(self.url, timeout=self.CONNECT_TIMEOUT_S)
        self._ws.settimeout(None)
        self._last_pong = time.monotonic()
        self._thread = threading.Thread(target=self._receive, name="LogSocket", daemon=True)
        self._thread.start()
        self._keepalive_thread = threading.Thread(target=self._keepalive, name="LogSocketPing", daemon=True)
        self._keepalive_thread.start()
        self._split_history()
        return self

    def close(self) -> None:
        if self._ws is not None:
            try:
                if self.closed:
                    self._ws.shutdown()
                else:
                    self._ws.close(timeout=1)
            except (OSError, websocket.WebSocketException):
                pass
        self._closed.set()
        for thread in (self._thread, self._keepalive_thread):
            if thread is not None:
                thread.join(timeout=2)

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def wait_closed(self, timeout_s: float) -> bool:
        return self._closed.wait(timeout_s)

    def _receive(self) -> None:
        assert self._ws is not None
        try:
            while not self.closed:
                opcode, frame = self._ws.recv_data_frame(control_frame=True)
                if opcode == websocket.ABNF.OPCODE_CLOSE:
                    break
                if opcode == websocket.ABNF.OPCODE_PONG:
                    self._last_pong = time.monotonic()
                    continue
                if opcode not in {websocket.ABNF.OPCODE_TEXT, websocket.ABNF.OPCODE_BINARY}:
                    continue
                message = frame.data.decode("utf-8", errors="replace")
                with self._lock:
                    self.messages.append(message)
                    try:
                        line = json.loads(message).get("LOG")
                    except (ValueError, AttributeError):
                        line = None
                    if isinstance(line, str):
                        self.lines.append(line)
        except (OSError, websocket.WebSocketException):
            pass
        finally:
            if not self.closed:
                logger.debug("[LogSocket] Connection closed")
            self._closed.set()

    def _keepalive(self) -> None:
        assert self._ws is not None
        while not self._closed.wait(self.PING_INTERVAL_S):
            if time.monotonic() - self._last_pong > self.PONG_TIMEOUT_S:
                logger.debug(f"[LogSocket] No pong within {self.PONG_TIMEOUT_S}s: connection lost")
                self._closed.set()
                try:
                    self._ws.shutdown()  # unblocks the receiving thread
                except (OSError, websocket.WebSocketException):
                    pass
                return
            try:
                self._ws.ping()
            except (OSError, websocket.WebSocketException):
                self._closed.set()
                return

    def _split_history(self) -> None:
        deadline = time.monotonic() + self.HISTORY_TIMEOUT_S
        highest: tuple[int, int] | None = None  # (client id, line index)
        highest_seen_at = 0.0
        while True:
            with self._lock:
                for index, line in enumerate(self.lines):
                    match = CONNECTED_PATTERN.search(line)
                    if match and (highest is None or int(match.group(1)) > highest[0]):
                        highest = (int(match.group(1)), index)
                        highest_seen_at = time.monotonic()
            now = time.monotonic()
            if highest is not None and now - highest_seen_at >= self.SETTLE_S:
                break
            if highest is None and now > deadline:
                raise AssertionError(
                    f"No 'client <id> connected to WebSocket' line from {self.url} within {self.HISTORY_TIMEOUT_S}s. "
                    "The tests need web logging on (off by default: enable it on the configuration page and restart) "
                    "and log level Debug or Verbose (the default)."
                )
            if self.closed:
                raise AssertionError(f"Log WebSocket {self.url} closed while receiving the history")
            time.sleep(0.05)
        self.client_id, self._connected_index = highest
        logger.debug(f"[LogSocket] Client id {self.client_id}, {len(self.history)} history lines")

    # ---- Lines ----

    @property
    def history(self) -> list[str]:
        assert self._connected_index is not None
        with self._lock:
            return self.lines[: self._connected_index]

    @property
    def connected_line(self) -> str:
        assert self._connected_index is not None
        with self._lock:
            return self.lines[self._connected_index]

    @property
    def live(self) -> list[str]:
        assert self._connected_index is not None
        with self._lock:
            return self.lines[self._connected_index + 1 :]

    def mark(self) -> int:
        """Position after the last received line; pass it to wait_for() to search only newer lines.

        Returns:
            The number of lines received so far.
        """
        with self._lock:
            return len(self.lines)

    def lines_since(self, mark: int) -> list[str]:
        with self._lock:
            return self.lines[mark:]

    def wait_for(self, pattern: str | re.Pattern[str], timeout_s: float = 10.0, since: int | None = None) -> str:
        """Waits for a line matching the regex (re.search), received after `since` (default: live lines only).

        Returns:
            The first matching line.

        Raises:
            AssertionError: no matching line within the timeout.
        """
        regex = re.compile(pattern) if isinstance(pattern, str) else pattern
        start = (self._connected_index or 0) + 1 if since is None else since
        deadline = time.monotonic() + timeout_s
        while True:
            with self._lock:
                for line in self.lines[start:]:
                    if regex.search(line):
                        return line
            if time.monotonic() > deadline:
                raise AssertionError(f"Timeout: no log line matching {regex.pattern!r} within {timeout_s}s")
            time.sleep(0.05)

    def parsed(self, lines: list[str]) -> list[LogLine]:
        return [LogLine.parse_or_fail(line) for line in lines]
