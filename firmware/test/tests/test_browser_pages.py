import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.env.config_model import ConfigModel
from tests.env.logger import Logger
from tests.env.one_wire_device_def import OneWireDeviceDefinition
from tests.env.web_client import WebClient
from tests.env.web_interface import (
    BACKGROUND_COLOR,
    CONFIG_PAGE,
    CONSOLE_PAGE,
    DASHBOARD,
    DEVICES_HEADING,
    DEVICES_TABLE_HEADER,
    HIGHLIGHT_COLOR,
    LOGIN_PAGE,
    MENU_ENTRIES,
    MENU_PAGES,
    OTA_PAGE,
    RESTART_BUTTON,
    TEXT_COLOR,
    css_rgb,
)

logger = Logger.get(__name__)

pytestmark = pytest.mark.browser

SCREENSHOT_NAMES = {
    LOGIN_PAGE: "login",
    DASHBOARD: "dashboard",
    CONFIG_PAGE: "configuration",
    CONSOLE_PAGE: "console",
    OTA_PAGE: "ota",
}

EMBLEM_LOADED = """() => {
  const img = document.querySelector('.menubar img.logo');
  return img !== null && img.complete && img.naturalWidth > 0;
}"""


def assert_emblem_loaded(page: Page) -> None:
    page.wait_for_function(EMBLEM_LOADED)


def assert_palette(page: Page) -> None:
    body = page.locator("body")
    expect(body).to_have_css("background-color", css_rgb(BACKGROUND_COLOR))
    expect(body).to_have_css("color", css_rgb(TEXT_COLOR))


def save_screenshot(page: Page, screenshot_dir: Path, route: str) -> None:
    path = screenshot_dir / f"{SCREENSHOT_NAMES[route]}.png"
    page.screenshot(path=path, full_page=True)
    logger.info(f"Screenshot: {path}")


@pytest.mark.parametrize("path", MENU_PAGES, ids=lambda path: SCREENSHOT_NAMES[path])
def test_menu_page(logged_in_page: Page, screenshot_dir: Path, path: str) -> None:
    page = logged_in_page
    page.goto(path)

    assert_emblem_loaded(page)

    links = page.locator(".menubar a")
    expect(links).to_have_text([label for _, label in MENU_ENTRIES])
    for index, (href, _) in enumerate(MENU_ENTRIES):
        link = links.nth(index)
        if href == path:
            expect(link).to_have_class(re.compile(r"\bactive\b"))
            expect(link).to_have_css("color", css_rgb(HIGHLIGHT_COLOR))
        else:
            expect(link).not_to_have_class(re.compile(r"\bactive\b"))
            expect(link).to_have_css("color", css_rgb(TEXT_COLOR))

    assert_palette(page)

    if path == CONSOLE_PAGE:
        expect(page.locator("#log span").first).to_be_visible()  # log history shown before the screenshot
    save_screenshot(page, screenshot_dir, path)


def test_login_page(page: Page, screenshot_dir: Path) -> None:
    page.goto(LOGIN_PAGE)
    assert_emblem_loaded(page)
    assert_palette(page)
    save_screenshot(page, screenshot_dir, LOGIN_PAGE)


def test_config_page_script(logged_in_page: Page, web_login: WebClient) -> None:
    stored_log_level = web_login.page(CONFIG_PAGE).log_level()
    page = logged_in_page
    page.goto(CONFIG_PAGE)

    logger.info(f"The page script selects the stored log level {stored_log_level}")
    expect(page.locator("#log_level-select")).to_have_value(stored_log_level)

    logger.info("The restart button calls a defined restartHardware()")
    expect(page.get_by_role("button", name=RESTART_BUTTON)).to_have_attribute("onclick", "restartHardware()")
    assert page.evaluate("typeof restartHardware") == "function"


def test_dashboard_devices_table(logged_in_page: Page, env_config: ConfigModel) -> None:
    page = logged_in_page
    page.goto(DASHBOARD)

    logger.info("The heading shows the number of available devices")
    expect(page.locator("#ow-devices-table-header")).to_have_text(f"{DEVICES_HEADING} ({len(env_config.devices)})")

    logger.info("The table shows one row per device of test_env_config.yaml")
    table = page.locator("#ow-devices-table table")
    expect(table.locator("thead th")).to_have_text(DEVICES_TABLE_HEADER)
    rows = table.locator("tbody tr")
    expect(rows).to_have_count(len(env_config.devices))
    shown = sorted(tuple(rows.nth(index).locator("td").all_inner_texts()) for index in range(rows.count()))
    expected = sorted(
        (
            str(device.device_id),
            str(device.channel),
            ", ".join(OneWireDeviceDefinition.get_attributes(device.device_id)),
        )
        for device in env_config.devices
    )
    assert shown == expected
