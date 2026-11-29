import re
import secrets

import pytest
from playwright.sync_api import Page, expect

from tests.env.logger import Logger
from tests.env.web_client import WebClient, unique_user_name
from tests.env.web_interface import CONSOLE_PAGE, LOG_LEVEL_COLORS, css_rgb

logger = Logger.get(__name__)

pytestmark = pytest.mark.browser

# The console reformats each line: "<timestamp> [L] [Component]<padding> message"
CONSOLE_LINE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} \[(?P<level>\w)\] \[[^\]]*\]\s+")
CONSOLE_SPANS = """() => Array.from(document.querySelectorAll('#log span')).map(span => ({
  className: span.className, text: span.textContent, color: getComputedStyle(span).color
}))"""
LOG_SCROLL = """() => {
  const log = document.getElementById('log');
  return {scrollTop: log.scrollTop, clientHeight: log.clientHeight, scrollHeight: log.scrollHeight};
}"""
OVERFLOW_LINES = 40


def log_login_attempt(web: WebClient) -> str:
    user = unique_user_name()
    web.login(user=user, password="wrong")
    return user


def test_console(logged_in_page: Page, web_login: WebClient) -> None:
    page = logged_in_page
    log = page.locator("#log")

    logger.info("A line logged before the console opens is shown from the history")
    history_user = log_login_attempt(web_login)
    page.goto(CONSOLE_PAGE)
    expect(log).to_contain_text(f"Checking login from user '{history_user}'")

    logger.info("A new line appears")
    live_user = log_login_attempt(web_login)
    expect(log).to_contain_text(f"Checking login from user '{live_user}'")

    logger.info("A warning line: firmware upload without session")
    web_login.upload_firmware(secrets.token_bytes(1024), token=None)
    expect(log).to_contain_text("OTA update rejected: no valid session")

    logger.info("Every line has the class and color of its level")
    spans = page.evaluate(CONSOLE_SPANS)
    levels = set()
    for span in spans:
        match = CONSOLE_LINE_PATTERN.match(span["text"])
        assert match, f"Console line not in the log line format: {span['text']!r}"
        level = match.group("level")
        levels.add(level)
        assert span["className"] == f"log-{level}", f"Class of {span['text']!r}"
        assert span["color"] == css_rgb(LOG_LEVEL_COLORS[level]), f"Color of {span['text']!r}"
    logger.info(f"Checked {len(spans)} lines with the levels {sorted(levels)}")
    assert {"D", "W"} <= levels

    logger.info("After new lines the log box is scrolled to the bottom")
    for _ in range(OVERFLOW_LINES):
        last_user = log_login_attempt(web_login)
    expect(log).to_contain_text(f"Checking login from user '{last_user}'")
    scroll = page.evaluate(LOG_SCROLL)
    assert scroll["scrollHeight"] > scroll["clientHeight"], f"Log box does not overflow: {scroll}"
    assert scroll["scrollTop"] + scroll["clientHeight"] >= scroll["scrollHeight"] - 2, f"Not at the bottom: {scroll}"
