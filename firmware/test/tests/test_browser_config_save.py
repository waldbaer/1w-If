import pytest
from playwright.sync_api import Page, expect

from tests.env.config_restore import ConfigRestore
from tests.env.logger import Logger
from tests.env.web_client import WebClient
from tests.env.web_interface import CONFIG_PAGE, SAVE_RESPONSE

logger = Logger.get(__name__)


@pytest.mark.browser
@pytest.mark.config_change
def test_config_form_saves_what_it_shows(
    logged_in_page: Page, web_login: WebClient, config_restore: ConfigRestore
) -> None:
    stored = config_restore.original  # read over HTTP
    page = logged_in_page
    page.goto(CONFIG_PAGE)
    expect(page.locator("#log_level-select")).to_have_value(str(stored["log_level"]))  # set by the page script

    logger.info("Submit the configuration form unchanged")
    page.locator("#configForm input[type=submit]").click()
    expect(page.locator("#configSaveStatus")).to_have_text(SAVE_RESPONSE)

    logger.info("Every stored value is unchanged")
    assert web_login.config_values() == stored
