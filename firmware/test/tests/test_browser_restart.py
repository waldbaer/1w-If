import time

import pytest
from playwright.sync_api import Page, Request, expect

from tests.env.config_model import ConfigModel
from tests.env.logger import Logger
from tests.env.web_client import WebClient
from tests.env.web_interface import DASHBOARD, LOGIN_PAGE, PAGE_RELOAD_DELAY_S, RESTART_BUTTON, RESTART_RESPONSE

logger = Logger.get(__name__)

RELOAD_TOLERANCE_S = 2.0


@pytest.mark.browser
@pytest.mark.restart
def test_restart_button(logged_in_page: Page, web_login: WebClient, env_config: ConfigModel, base_url: str) -> None:
    page = logged_in_page
    page.goto(DASHBOARD)

    reloads: list[float] = []
    failed_reloads: list[str] = []

    def on_request(request: Request) -> None:
        if request.is_navigation_request() and request.frame == page.main_frame:
            reloads.append(time.monotonic())

    def on_request_failed(request: Request) -> None:
        if request.is_navigation_request() and request.frame == page.main_frame:
            failed_reloads.append(request.failure or "failed")

    page.on("request", on_request)
    page.on("requestfailed", on_request_failed)

    logger.info("Click 'Restart Hardware' on the dashboard")
    clicked_at = time.monotonic()
    page.get_by_role("button", name=RESTART_BUTTON).click()
    expect(page.locator("#restartHardwareStatus")).to_have_text(RESTART_RESPONSE)

    deadline = clicked_at + PAGE_RELOAD_DELAY_S + 5
    while not reloads and time.monotonic() < deadline:
        page.wait_for_timeout(50)  # lets Playwright dispatch the request events
    assert reloads, "The page did not reload"
    reload_after_s = reloads[0] - clicked_at
    logger.info(f"Page reload started {reload_after_s:.1f}s after the click")
    assert abs(reload_after_s - PAGE_RELOAD_DELAY_S) <= RELOAD_TOLERANCE_S

    up_after_s = web_login.wait_for_restart(clicked_at, env_config.timeouts.restart_s)
    if failed_reloads:
        logger.warning(
            f"The reload {reload_after_s:.1f}s after the click came before the board was back "
            f"({up_after_s:.1f}s after the click): browser error page ({failed_reloads[0]})"
        )

    logger.info("Once the board answers again, a reload shows the login page: the restart ended the session")
    page.reload()
    expect(page).to_have_url(base_url + LOGIN_PAGE)
