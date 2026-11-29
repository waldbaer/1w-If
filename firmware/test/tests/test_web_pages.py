import re
import socket

import pytest

from tests.env.config_model import ConfigModel
from tests.env.html_page import UPTIME_PATTERN
from tests.env.logger import Logger
from tests.env.one_wire_device_def import OneWireDeviceDefinition
from tests.env.time_util import TimeUtil
from tests.env.web_client import WebClient
from tests.env.web_interface import (
    ALL_PAGES,
    CONFIG_HEADINGS,
    CONFIG_PAGE,
    CONFIG_PASSWORD_FIELDS,
    CONFIG_UTIL_JS,
    DASHBOARD,
    DEVICES_HEADING,
    EMBLEM,
    LOGIN_PAGE,
    MENU_ENTRIES,
    MENU_JS,
    MENU_PAGES,
    ONE_WIRE_CHANNEL_CHECKBOXES,
    PRODUCT_NAME,
    RESTART_BUTTON,
    STATIC_FILES,
    page_title,
    relative,
)

logger = Logger.get(__name__)

ETH_INFO_PATTERN = re.compile(
    r"^IP: (?P<ip>\d+\.\d+\.\d+\.\d+) MAC: (?P<mac>[0-9A-F]{2}(?::[0-9A-F]{2}){5}) "
    r"Speed: (?P<speed>10|100) Mbit/s \((?P<duplex>FULL|HALF)_DUPLEX\)$"
)
BOARD_TEMP_PATTERN = re.compile(r"^-?\d{1,3}\.\d °C$")
RAM_USAGE_PATTERN = re.compile(
    r"^(?P<used>\d+) of (?P<total>\d+) KiB \((?P<percent>\d{1,3}) %\), min\. free (?P<min_free>\d+) KiB$"
)


def token_for(web: WebClient, path: str) -> str | None:
    # The login page and the static files are requested without session, everything else with it.
    return None if path == LOGIN_PAGE or path in STATIC_FILES else web.token


def test_dashboard(web_login: WebClient, env_config: ConfigModel) -> None:
    page = web_login.page(DASHBOARD)
    values = page.dashboard_values()
    logger.info(f"Dashboard: {values}")

    assert set(values) == {"Hostname", "Version", "Date/Time", "Uptime", "RAM", "Ethernet", "Board Temp"}
    assert values["Hostname"]
    assert page.title == page_title(values["Hostname"])
    assert values["Version"]
    TimeUtil.assert_timestamp(values["Date/Time"], env_config.timeouts.time_tolerance_s)
    assert UPTIME_PATTERN.match(values["Uptime"]), f"Uptime format: {values['Uptime']!r}"

    ram_usage = RAM_USAGE_PATTERN.match(values["RAM"])
    assert ram_usage, f"RAM usage format: {values['RAM']!r}"
    used, total, percent, min_free = (int(ram_usage.group(name)) for name in ("used", "total", "percent", "min_free"))
    assert 0 < total
    assert used <= total
    assert abs(percent - round(100 * used / total)) <= 1, f"RAM usage percent: {values['RAM']!r}"
    # The minimum is taken over time, so it cannot be above the current free heap (+1 for KiB rounding).
    assert min_free <= total - used + 1, f"RAM min. free above current free: {values['RAM']!r}"

    eth_info = ETH_INFO_PATTERN.match(values["Ethernet"])
    assert eth_info, f"Ethernet info format: {values['Ethernet']!r}"
    assert eth_info.group("ip") == socket.gethostbyname(env_config.board.host)

    assert BOARD_TEMP_PATTERN.match(values["Board Temp"]), f"Board temperature format: {values['Board Temp']!r}"

    assert page.button(RESTART_BUTTON).get("onclick") == "restartHardware()"
    assert relative(CONFIG_UTIL_JS) in page.script_sources  # defines restartHardware()


def test_dashboard_devices(web_login: WebClient, env_config: ConfigModel) -> None:
    # The dashboard embeds the available devices as JSON, the browser renders it as a table (test_browser_pages).
    page = web_login.page(DASHBOARD)
    assert DEVICES_HEADING in page.headings

    devices = page.ow_devices()
    logger.info(f"Available devices: {devices}")
    for device in devices:
        assert set(device) == {"channel", "device_id", "attributes"}, f"Unexpected device entry: {device}"

    shown = sorted((device["device_id"], device["channel"]) for device in devices)
    expected = sorted((str(device.device_id), device.channel) for device in env_config.devices)
    assert shown == expected, "Available devices differ from the devices in test_env_config.yaml"

    for device in env_config.devices:
        entry = next(entry for entry in devices if entry["device_id"] == str(device.device_id))
        assert entry["attributes"] == OneWireDeviceDefinition.get_attributes(device.device_id), f"{device.device_id}"


def test_config_page(web_login: WebClient, env_config: ConfigModel) -> None:
    page = web_login.page(CONFIG_PAGE)

    assert page.headings == CONFIG_HEADINGS

    log_level = page.input("log_level")
    assert log_level.tag == "select"
    assert log_level.options == [str(level) for level in range(7)]
    assert page.log_level() in log_level.options

    expected_types = {
        "serial_log": "checkbox",
        "web_log": "checkbox",
        **dict.fromkeys(ONE_WIRE_CHANNEL_CHECKBOXES, "checkbox"),
        "eth_hostname": "text",
        "ota_port": "number",
        "ota_pass": "password",
        "webserver_user": "text",
        "webserver_pass": "password",
        "mqtt_server": "text",
        "mqtt_port": "number",
        "mqtt_user": "text",
        "mqtt_pass": "password",
        "mqtt_topic": "text",
        "mqtt_client_id": "text",
        "mqtt_recon_timeout": "number",
        "ntp_server": "text",
        "ntp_timezone": "text",
    }
    for name, field_type in expected_types.items():
        assert page.input(name).type == field_type, f"Field {name}"

    assert page.input("eth_hostname").value
    assert (page.input("ota_port").value or "").isdigit()
    assert page.input("webserver_user").value == env_config.web.user
    assert page.input("mqtt_server").value
    assert (page.input("mqtt_port").value or "").isdigit()
    assert page.input("mqtt_topic").value
    assert (page.input("mqtt_recon_timeout").value or "").isdigit()
    assert page.input("ntp_server").value
    assert page.input("ntp_timezone").value
    for name in CONFIG_PASSWORD_FIELDS:
        assert page.input(name).value is None, f"The password field {name} must be empty"
    assert page.button(RESTART_BUTTON).get("onclick") == "restartHardware()"
    assert relative(CONFIG_UTIL_JS) in page.script_sources


@pytest.mark.parametrize("path", ALL_PAGES + STATIC_FILES)
def test_no_password_displayed(web_login: WebClient, env_config: ConfigModel, path: str) -> None:
    response = web_login.get(path, token=token_for(web_login, path))
    assert response.status_code == 200
    env_config.assert_no_password(response.text, path)


def test_titles(web_login: WebClient) -> None:
    hostname = web_login.dashboard()["Hostname"]
    for path in ALL_PAGES:
        assert web_login.page(path, token=token_for(web_login, path)).title == page_title(hostname), f"Title of {path}"


@pytest.mark.parametrize("path", MENU_PAGES)
def test_menu_loaded(web_login: WebClient, path: str) -> None:
    page = web_login.page(path)
    assert relative(MENU_JS) in page.script_sources
    assert any("LoadMenu('menu-container')" in script for script in page.inline_scripts)


def test_menu_entries(web: WebClient) -> None:
    response = web.get(MENU_JS, token=None)
    assert response.status_code == 200
    assert re.findall(r'<a href="([^"]+)">([^<]+)</a>', response.text) == MENU_ENTRIES
    assert f'src="{relative(EMBLEM)}"' in response.text


def test_login_page(web: WebClient) -> None:
    page = web.page(LOGIN_PAGE, token=None)
    assert f'src="{relative(EMBLEM)}"' in page.html
    assert f"<div>{PRODUCT_NAME}</div>" in page.html
    assert relative(MENU_JS) not in page.script_sources
    assert {form_input.name for form_input in page.inputs} >= {"user", "pass"}


def test_emblem_served(web: WebClient) -> None:
    response = web.get(EMBLEM, token=None)
    assert response.status_code == 200
    assert response.headers.get("Content-Type", "").startswith("image/svg+xml")
    assert "<svg" in response.text


@pytest.mark.parametrize("path", ALL_PAGES)
def test_no_unreplaced_template_variables(web_login: WebClient, path: str) -> None:
    page = web_login.page(path, token=token_for(web_login, path))
    assert page.unreplaced_template_variables() == [], f"{path} has unreplaced template variables"
