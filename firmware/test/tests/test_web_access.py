import secrets
import time

import pytest

from tests.env.log_socket import LogSocket
from tests.env.logger import Logger
from tests.env.web_client import WebClient, assert_redirect_to_login, forged_token
from tests.env.web_interface import DATA_DIR, LOGIN_PAGE, MENU_PAGES, STATIC_FILES

logger = Logger.get(__name__)

# The protected pages are tested here generically. /restart, /save and /ota_update have their own tests, which also
# check that nothing happens.
NO_COOKIE = "no_cookie"
FORGED_COOKIE = "forged_cookie"
COOKIE_VARIANTS = [NO_COOKIE, FORGED_COOKIE]


def token_for(variant: str) -> str | None:
    return None if variant == NO_COOKIE else forged_token()


@pytest.mark.parametrize("variant", COOKIE_VARIANTS)
@pytest.mark.parametrize("path", MENU_PAGES)
def test_protected_page_requires_session(web: WebClient, path: str, variant: str) -> None:
    assert_redirect_to_login(web.get(path, token=token_for(variant)))


def test_restart_requires_session(web_login: WebClient, log_socket: LogSocket) -> None:
    uptime_before_s = web_login.uptime_s()
    measured_at = time.monotonic()

    for variant in COOKIE_VARIANTS:
        logger.info(f"Restart request ({variant})")
        assert_redirect_to_login(web_login.restart(token=token_for(variant)))

    logger.info("The board must not restart")
    web_login.assert_no_restart(uptime_before_s, measured_at, log_socket)


def test_save_requires_session(web_login: WebClient) -> None:
    original = web_login.config_values()
    test_values = {
        **original,
        "eth_hostname": "pytest-access",
        "ntp_server": "pytest-access.invalid",
        "serial_log": not original["serial_log"],
        "ow_ch1_enabled": not original["ow_ch1_enabled"],
        "webserver_user": "pytest-access",
        "mqtt_topic": "pytest-access",
    }

    try:
        for variant in COOKIE_VARIANTS:
            logger.info(f"Save request ({variant})")
            assert_redirect_to_login(web_login.save_config(test_values, token=token_for(variant)))

        logger.info("The configuration must be unchanged")
        assert web_login.config_values() == original
    finally:
        if web_login.config_values() != original:
            logger.warning("Configuration was changed without a session: storing the original values again")
            web_login.save_config(original)


def test_ota_update_requires_session(web_login: WebClient, log_socket: LogSocket) -> None:
    uptime_before_s = web_login.uptime_s()
    measured_at = time.monotonic()
    mark = log_socket.mark()

    for variant in COOKIE_VARIANTS:
        logger.info(f"Firmware upload ({variant})")
        assert_redirect_to_login(web_login.upload_firmware(secrets.token_bytes(8192), token=token_for(variant)))

    log_socket.wait_for(r"\[WebServer\] OTA update rejected: no valid session", since=mark)
    web_login.assert_no_restart(uptime_before_s, measured_at, log_socket)
    started = [line for line in log_socket.lines_since(mark) if "OTA update start" in line]
    assert not started, f"Upload without session started an update: {started}"


@pytest.mark.parametrize("path", STATIC_FILES)
def test_static_file_without_session(web: WebClient, path: str) -> None:
    response = web.get(path, token=None)
    assert response.status_code == 200
    expected = (DATA_DIR / path.lstrip("/")).read_bytes()
    assert response.content == expected, f"{path} differs from firmware/data: run ./flash-fs.sh"


def test_login_page_without_session(web_login: WebClient) -> None:
    hostname = web_login.dashboard()["Hostname"]

    response = web_login.get(LOGIN_PAGE, token=None)
    assert response.status_code == 200
    expected = (DATA_DIR / "login.html").read_text(encoding="utf-8").replace("%HOSTNAME%", hostname)
    assert response.text == expected, f"{LOGIN_PAGE} differs from firmware/data/login.html: run ./flash-fs.sh"
