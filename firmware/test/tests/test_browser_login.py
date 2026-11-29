import pytest
from playwright.sync_api import Page, expect

from tests.env.config_model import ConfigModel
from tests.env.logger import Logger
from tests.env.web_interface import DASHBOARD, LOGIN_FAILED, LOGIN_PAGE, SESSION_COOKIE_NAME

logger = Logger.get(__name__)

pytestmark = pytest.mark.browser


def submit_login_form(page: Page, user: str, password: str) -> None:
    page.goto(LOGIN_PAGE)
    page.fill("#user", user)
    page.fill("#pass", password)
    page.click("#loginForm input[type=submit]")


def session_cookies(page: Page) -> list:
    return [cookie for cookie in page.context.cookies() if cookie["name"] == SESSION_COOKIE_NAME]


def test_login_form_correct_credentials(page: Page, base_url: str, env_config: ConfigModel) -> None:
    submit_login_form(page, env_config.web.user, env_config.web.password)
    expect(page).to_have_url(base_url + DASHBOARD)
    assert session_cookies(page), "No session cookie after login"


def test_login_form_wrong_password(page: Page, base_url: str, env_config: ConfigModel) -> None:
    submit_login_form(page, env_config.web.user, f"wrong-{env_config.web.password}")
    expect(page.locator("#loginResult")).to_have_text(f"Error: {LOGIN_FAILED}")
    expect(page).to_have_url(base_url + LOGIN_PAGE)
    assert not session_cookies(page), "Session cookie set for a wrong password"


def test_logout_from_menu(logged_in_page: Page, base_url: str) -> None:
    page = logged_in_page
    page.goto(DASHBOARD)
    expect(page).to_have_url(base_url + DASHBOARD)

    logger.info("Logout in the menu leads to the login page")
    page.locator(".menubar a", has_text="Logout").click()
    expect(page).to_have_url(base_url + LOGIN_PAGE)

    logger.info("The dashboard then shows the login page")
    page.goto(DASHBOARD)
    expect(page).to_have_url(base_url + LOGIN_PAGE)
