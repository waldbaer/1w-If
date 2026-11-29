import json
import re
import secrets

from tests.env.config_model import ConfigModel
from tests.env.log_line import LogLine
from tests.env.log_socket import LogSocket
from tests.env.logger import Logger
from tests.env.time_util import TimeUtil
from tests.env.web_client import WebClient, login_attempt_pattern, unique_user_name

logger = Logger.get(__name__)

MAX_HISTORY_LINES = 31
MAX_HISTORY_LINE_LENGTH = 256


def test_log_message_format(web: WebClient, log_socket: LogSocket) -> None:
    web.login(user=unique_user_name(), password="wrong")  # at least one live message
    log_socket.wait_for(r"Checking login from user")

    assert log_socket.messages
    for message in log_socket.messages:
        payload = json.loads(message)
        assert isinstance(payload, dict) and list(payload) == ["LOG"], f"Unexpected message: {message!r}"
        assert isinstance(payload["LOG"], str)


def test_log_history_limit_and_order(web: WebClient, log_socket: LogSocket, env_config: ConfigModel) -> None:
    run_id = secrets.token_hex(4)
    attempts = 35  # more than the history holds
    logger.info(f"Log {attempts} known lines (login attempts)")
    for number in range(attempts):
        web.login(user=f"pytest-hist-{run_id}-{number:02d}", password="wrong")
    log_socket.wait_for(login_attempt_pattern(f"pytest-hist-{run_id}-{attempts - 1:02d}"))

    second = LogSocket.from_config(env_config).connect()
    try:
        history = second.history
    finally:
        second.close()

    logger.info(f"History of a new client: {len(history)} lines")
    assert len(history) == MAX_HISTORY_LINES

    numbers = [int(match.group(1)) for line in history if (match := re.search(rf"pytest-hist-{run_id}-(\d+)'", line))]
    assert numbers, "History contains none of the known lines"
    assert numbers == list(range(attempts - len(numbers), attempts)), f"History not oldest first: {numbers}"

    timestamps = [LogLine.parse_or_fail(line).timestamp for line in history]
    assert timestamps == sorted(timestamps), "History timestamps not in ascending order"


def test_log_history_truncates_long_lines(web: WebClient, log_socket: LogSocket, env_config: ConfigModel) -> None:
    user = unique_user_name() + "-" + "x" * 300
    web.login(user=user, password="wrong")
    live_line = log_socket.wait_for(login_attempt_pattern(user))
    assert len(live_line) > MAX_HISTORY_LINE_LENGTH, "The live line is sent complete"

    second = LogSocket.from_config(env_config).connect()
    try:
        history = second.history
    finally:
        second.close()

    assert all(len(line) <= MAX_HISTORY_LINE_LENGTH for line in history)
    assert live_line[:MAX_HISTORY_LINE_LENGTH] in history, "Long line not truncated to 256 characters in the history"


def test_log_line_format(web: WebClient, log_socket: LogSocket) -> None:
    web.login(user=unique_user_name(), password="wrong")
    log_socket.wait_for(r"Checking login from user")

    for line in log_socket.history + [log_socket.connected_line] + log_socket.live:
        log_line = LogLine.parse_or_fail(line)
        assert log_line.component.strip(), f"Empty component: {line!r}"


def test_log_live_line_long_user_name(web: WebClient, log_socket: LogSocket) -> None:
    # A String argument printed correctly only while it fit its 15-character inline buffer.
    user = unique_user_name()
    assert len(user) > 15
    web.login(user=user, password="wrong")
    line = log_socket.wait_for(login_attempt_pattern(user))
    log_line = LogLine.parse_or_fail(line)
    assert log_line.level == "D"
    assert log_line.component == "WebServer"
    assert log_line.message == f"Checking login from user '{user}'"


def test_log_timestamps_current(web: WebClient, log_socket: LogSocket, env_config: ConfigModel) -> None:
    user = unique_user_name()
    web.login(user=user, password="wrong")
    line = log_socket.wait_for(login_attempt_pattern(user))
    TimeUtil.assert_timestamp(LogLine.parse_or_fail(line).timestamp, env_config.timeouts.time_tolerance_s)
    TimeUtil.assert_timestamp(
        LogLine.parse_or_fail(log_socket.connected_line).timestamp, env_config.timeouts.time_tolerance_s
    )
