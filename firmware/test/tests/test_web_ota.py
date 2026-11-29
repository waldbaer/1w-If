import re
import time

import pytest

from tests.env.config_model import ConfigModel
from tests.env.log_socket import LogSocket
from tests.env.logger import Logger
from tests.env.web_client import WebClient, assert_redirect_to_login, invalid_firmware_image
from tests.env.web_interface import OTA_FAILED, OTA_SUCCESS

logger = Logger.get(__name__)

# Test order matters: the valid upload restarts the board and runs last.


@pytest.mark.ota
def test_ota_upload_invalid_image(web_login: WebClient, log_socket: LogSocket) -> None:
    uptime_before_s = web_login.uptime_s()
    measured_at = time.monotonic()
    mark = log_socket.mark()

    logger.info("Upload an invalid image")
    response = web_login.upload_firmware(invalid_firmware_image(), filename="invalid.bin")
    assert response.status_code == 200
    assert response.text == OTA_FAILED

    log_socket.wait_for(r"\[E\] \[WebServer\] OTA update error: ", since=mark)
    web_login.assert_no_restart(uptime_before_s, measured_at, log_socket)


@pytest.mark.ota
def test_ota_upload_without_login(web_login: WebClient, log_socket: LogSocket, firmware_image: bytes) -> None:
    uptime_before_s = web_login.uptime_s()
    measured_at = time.monotonic()
    mark = log_socket.mark()

    logger.info("Upload the firmware image without session")
    assert_redirect_to_login(web_login.upload_firmware(firmware_image, token=None))

    log_socket.wait_for(r"\[WebServer\] OTA update rejected: no valid session", since=mark)
    web_login.assert_no_restart(uptime_before_s, measured_at, log_socket)
    started = [line for line in log_socket.lines_since(mark) if "OTA update start" in line]
    assert not started, f"Upload without session started an update: {started}"


@pytest.mark.ota
def test_ota_upload_valid_image(
    web_login: WebClient, log_socket: LogSocket, firmware_image: bytes, env_config: ConfigModel
) -> None:
    version_before = web_login.dashboard()["Version"]
    mark = log_socket.mark()

    logger.info(
        f"Upload {env_config.ota.firmware_image} ({len(firmware_image)} bytes), running version {version_before}"
    )
    requested_at = time.monotonic()
    response = web_login.upload_firmware(firmware_image)
    logger.info(f"Upload took {time.monotonic() - requested_at:.1f}s")
    assert response.status_code == 200
    assert response.text == OTA_SUCCESS

    log_socket.wait_for(rf"\[WebServer\] OTA update completed: {len(firmware_image)} bytes$", since=mark)
    web_login.wait_for_restart(requested_at, env_config.timeouts.restart_s, log_socket)

    version_after = web_login.dashboard()["Version"]
    logger.info(f"Running version after the upload: {version_after}")
    assert re.fullmatch(r"\S+", version_after)
    assert version_after.encode() in firmware_image, f"Version {version_after} is not the uploaded image's version"
