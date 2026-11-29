import re
import time

import pytest

from tests.env.config_model import ConfigModel
from tests.env.config_restore import ConfigRestore
from tests.env.log_line import LogLine
from tests.env.log_socket import LogSocket
from tests.env.logger import Logger
from tests.env.time_util import TimeUtil
from tests.env.web_client import WebClient, login_attempt_pattern, unique_user_name
from tests.env.web_interface import RESTART_RESPONSE

logger = Logger.get(__name__)

GOES_DOWN_WITHIN_S = 10.0  # restart delay 1 s + up to 4.5 s until the missing pong is noticed + margin
NTP_SYNC_TIMEOUT_S = 60.0

INITIAL_SCAN_PATTERN = re.compile(r"\[OneWireSystem\] Initial 1-wire bus scan: found (?P<count>\d+) devices in \d+ ms$")
SCANNED_DEVICE_PATTERN = re.compile(
    r"\[OneWireSystem\]\s+1-wire device: (?P<device_id>\S+) \| channel: (?P<channel>\d+)$"
)
INITIALIZATION_FINISHED = "[main] Initialization finished. All sub-subsystems are initialized."


def scanned_devices(lines: list[str]) -> list[re.Match[str]]:
    return [match for line in lines if (match := SCANNED_DEVICE_PATTERN.search(line))]


def connect_when_up(env_config: ConfigModel, requested_at: float) -> LogSocket:
    """Connects to the log WebSocket as soon as the board answers again, before anything else is logged.

    Returns:
        The connected log socket with the startup history.
    """
    web = WebClient.from_config(env_config)
    deadline = requested_at + env_config.timeouts.restart_s
    while not web.is_up(timeout_s=1.0):
        assert time.monotonic() < deadline, f"Board not back within {env_config.timeouts.restart_s}s"
        time.sleep(0.2)
    return LogSocket.from_config(env_config).connect()


def wait_for_current_time(web: WebClient, log_socket: LogSocket, tolerance_s: float) -> LogLine:
    """Triggers log lines until one carries the current time (NTP may sync a few seconds after the start).

    Returns:
        The first live line with a current timestamp.

    Raises:
        AssertionError: no current timestamp within NTP_SYNC_TIMEOUT_S.
    """
    deadline = time.monotonic() + NTP_SYNC_TIMEOUT_S
    while True:
        user = unique_user_name()
        web.login(user=user, password="wrong")
        line = LogLine.parse_or_fail(log_socket.wait_for(login_attempt_pattern(user)))
        try:
            TimeUtil.assert_timestamp(line.timestamp, tolerance_s)
            return line
        except AssertionError:
            if time.monotonic() > deadline:
                raise
        time.sleep(1.0)


@pytest.mark.restart
def test_restart(web_login: WebClient, log_socket: LogSocket, env_config: ConfigModel) -> None:
    logger.info("Request the restart")
    requested_at = time.monotonic()
    response = web_login.restart()
    assert response.status_code == 200
    assert response.text == RESTART_RESPONSE, "Confirmation received before the board goes down"

    assert log_socket.wait_closed(GOES_DOWN_WITHIN_S), f"Board did not go down within {GOES_DOWN_WITHIN_S}s"
    logger.info(f"Board went down {time.monotonic() - requested_at:.1f}s after the request")

    startup = connect_when_up(env_config, requested_at)
    try:
        web_login.wait_for_restart(requested_at, env_config.timeouts.restart_s)  # uptime restarted, logged in again
        history = startup.history
        logger.info(f"Startup history: {len(history)} lines")

        # The banner and the configuration printout are logged before the 1-Wire scan. When the web server starts,
        # they have already left the history (31 lines), so they are not checked here (the printout is checked after
        # saving in test_web_config_save).
        logger.info("The history shows the initial 1-Wire scan with the devices of test_env_config.yaml")
        scan = next((line for line in history if INITIAL_SCAN_PATTERN.search(line)), None)
        assert scan is not None, "Initial 1-Wire scan missing in the history"
        assert int(INITIAL_SCAN_PATTERN.search(scan).group("count")) == len(env_config.devices), scan
        found = sorted((match.group("device_id"), int(match.group("channel"))) for match in scanned_devices(history))
        expected = sorted((str(device.device_id), device.channel) for device in env_config.devices)
        assert found == expected, "Devices of the initial scan differ from the devices in test_env_config.yaml"

        logger.info("The history shows the end of the initialization, without passwords")
        assert any(line.endswith(INITIALIZATION_FINISHED) for line in history), "Initialization end missing"
        for line in history:
            env_config.assert_no_password(line, f"Log line {line!r}")

        logger.info("Live lines carry the current time")
        wait_for_current_time(web_login, startup, env_config.timeouts.time_tolerance_s)
    finally:
        startup.close()


@pytest.mark.config_change
@pytest.mark.restart
def test_saved_setting_survives_restart(
    web_login: WebClient, config_restore: ConfigRestore, env_config: ConfigModel
) -> None:
    # Serial logging has no effect on the network. The teardown stores the original value and restarts again.
    original = config_restore.original
    values = {**original, "serial_log": not original["serial_log"]}

    logger.info(f"Save serial logging {'on' if values['serial_log'] else 'off'} and restart")
    assert web_login.save_config(values).status_code == 200
    config_restore.restart_needed = True
    requested_at = time.monotonic()
    assert web_login.restart().status_code == 200
    web_login.wait_for_restart(requested_at, env_config.timeouts.restart_s)

    logger.info("The saved value is still shown after the restart")
    assert web_login.config_values() == values
