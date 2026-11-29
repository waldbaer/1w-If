import secrets

import pytest

from tests.env.config_model import ConfigModel
from tests.env.config_restore import ConfigRestore
from tests.env.log_line import PRINTOUT_END_PATTERN, PRINTOUT_LOG_LEVELS, ConfigPrintout
from tests.env.log_socket import LogSocket
from tests.env.logger import Logger
from tests.env.web_client import WebClient
from tests.env.web_interface import DASHBOARD, LOGIN_FAILED, ONE_WIRE_CHANNELS, SAVE_RESPONSE

logger = Logger.get(__name__)


def other(value: str | bool, first: str, second: str) -> str:
    return first if value != first else second


def make_test_values(original: dict[str, str | bool]) -> dict[str, str | bool]:
    """Harmless test values: all take effect only at the next restart, and the teardown restores them before that.

    The WebServer login is left out: it applies at once (test_save_web_credentials).

    Returns:
        The configuration page values to save.
    """
    return {
        **original,
        "log_level": other(original["log_level"], "5", "6"),  # Debug / Verbose
        "serial_log": not original["serial_log"],
        "web_log": not original["web_log"],
        "ow_ch1_enabled": not original["ow_ch1_enabled"],
        "ow_ch3_enabled": not original["ow_ch3_enabled"],
        "eth_hostname": "pytest-host",
        "ota_pass": "",  # empty: the stored OTA password is kept
        "webserver_pass": "",  # empty: the stored web password is kept
        "mqtt_server": "pytest-mqtt.invalid",
        "mqtt_port": other(original["mqtt_port"], "1884", "1885"),
        "mqtt_user": "pytest-mqtt-user",
        "mqtt_pass": "",  # empty: the stored MQTT password is kept
        "mqtt_topic": "pytest-topic",
        "mqtt_client_id": "pytest-client",
        "mqtt_recon_timeout": other(original["mqtt_recon_timeout"], "12345", "23456"),
        "ntp_server": "pytest-ntp.invalid",
        "ntp_timezone": "pytest-UTC0",
    }


def on_off(enabled: str | bool) -> str:
    return "on" if enabled else "off"


def channels(values: dict[str, str | bool]) -> str:
    # Printout of the enabled 1-Wire channels: "[1] [ ] [3] [4]"
    return " ".join(f"[{channel}]" if values[f"ow_ch{channel}_enabled"] else "[ ]" for channel in ONE_WIRE_CHANNELS)


@pytest.mark.config_change
def test_save_configuration(
    web_login: WebClient, log_socket: LogSocket, config_restore: ConfigRestore, env_config: ConfigModel
) -> None:
    values = make_test_values(config_restore.original)
    mark = log_socket.mark()

    logger.info(f"Save test values: {values}")
    response = web_login.save_config(values)
    assert response.status_code == 200
    assert response.text == SAVE_RESPONSE

    logger.info("The configuration page shows the saved values")
    assert web_login.config_values() == values

    logger.info("The updated configuration is logged, without passwords")
    log_socket.wait_for(PRINTOUT_END_PATTERN, since=mark)
    assert any("[WebServer] Updated configuration:" in line for line in log_socket.lines_since(mark))
    printout = ConfigPrintout.find_last(log_socket.lines_since(mark))
    assert printout is not None
    assert printout.values == {
        "Logging": {
            "Log-Level": PRINTOUT_LOG_LEVELS[str(values["log_level"])],
            "Serial": on_off(values["serial_log"]),
            "Web": on_off(values["web_log"]),
        },
        "1-Wire": {"Channels": channels(values)},
        "Ethernet": {"Hostname": values["eth_hostname"]},
        "OTA": {"Port": values["ota_port"]},
        "MQTT": {
            "Server": f"{values['mqtt_server']}:{values['mqtt_port']}",
            "User": values["mqtt_user"],
            "Reconnect": f"{values['mqtt_recon_timeout']} ms",
            "Topic": values["mqtt_topic"],
        },
        "NTP": {"Server": values["ntp_server"], "Timezone": values["ntp_timezone"]},
    }
    for line in log_socket.lines_since(mark):
        env_config.assert_no_password(line, f"Log line {line!r}")

    logger.info("Login with the configured web credentials still works")
    WebClient.from_config(env_config).ensure_login()


@pytest.mark.config_change
def test_save_web_credentials(
    web_login: WebClient, log_socket: LogSocket, config_restore: ConfigRestore, env_config: ConfigModel
) -> None:
    # The login is checked against the stored credentials, so a change applies without restart. An empty password field
    # keeps the stored password, so the teardown of config_restore cannot restore it: the test does that itself.
    original = config_restore.original
    new_user = "pytest-user"
    new_password = f"pytest-{secrets.token_hex(8)}"
    mark = log_socket.mark()

    logger.info(f"Save the web credentials {new_user!r} / {new_password!r}")
    response = web_login.save_config({**original, "webserver_user": new_user, "webserver_pass": new_password})
    try:
        assert response.status_code == 200
        assert response.text == SAVE_RESPONSE
        assert web_login.config_values()["webserver_user"] == new_user

        logger.info("Login with the new credentials works at once")
        WebClient(env_config.board.host, new_user, new_password).ensure_login()

        logger.info("Login with the previous credentials fails")
        response = WebClient.from_config(env_config).login()
        assert response.status_code == 401
        assert response.text == LOGIN_FAILED

        logger.info("The session of the previous login stays valid")
        assert web_login.get(DASHBOARD).status_code == 200

        logger.info("The new password is not logged")
        log_socket.wait_for(PRINTOUT_END_PATTERN, since=mark)
        for line in log_socket.lines_since(mark):
            assert new_password not in line, f"Log line {line!r} contains the new web password"
    finally:
        # The session of the previous login is still valid after the change (checked above).
        logger.info("Store the original web credentials again")
        restored = web_login.save_config({**original, "webserver_pass": env_config.web.password})
        if restored.status_code != 200:
            logger.error(
                f"Restoring the web credentials failed ({restored.status_code}): "
                f"the board's web login is now {new_user!r} / {new_password!r}"
            )

    assert restored.status_code == 200
    logger.info("Login with the original credentials works again")
    WebClient.from_config(env_config).ensure_login()
