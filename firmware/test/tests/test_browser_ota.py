import time

import pytest
from playwright.sync_api import Page, expect

from tests.env.logger import Logger
from tests.env.web_client import WebClient, invalid_firmware_image
from tests.env.web_interface import DASHBOARD, OTA_FAILED, OTA_PAGE, PAGE_RELOAD_DELAY_S

logger = Logger.get(__name__)

UPLOADING_TEXT = "Uploading firmware..."
# Records every text the status element shows; the upload of a small file ends too fast to catch the first one.
OBSERVE_STATUS = """() => {
  const status = document.getElementById('otaStatus');
  window.otaStatusTexts = [];
  new MutationObserver(() => window.otaStatusTexts.push(status.textContent))
    .observe(status, {childList: true, characterData: true, subtree: true});
}"""


@pytest.mark.browser
@pytest.mark.ota
def test_ota_form_invalid_image(logged_in_page: Page, web_login: WebClient, base_url: str) -> None:
    # The valid upload is tested over HTTP only (test_web_ota), so a run flashes once.
    uptime_before_s = web_login.uptime_s()
    measured_at = time.monotonic()
    page = logged_in_page
    page.goto(OTA_PAGE)
    page.evaluate(OBSERVE_STATUS)

    logger.info("Choose an invalid image and upload it")
    page.set_input_files(
        "#firmwareFile",
        files=[{"name": "invalid.bin", "mimeType": "application/octet-stream", "buffer": invalid_firmware_image()}],
    )
    clicked_at = time.monotonic()
    page.locator("#otaForm input[type=submit]").click()

    status = page.locator("#otaStatus")
    expect(status).to_have_text(OTA_FAILED)
    assert page.evaluate("window.otaStatusTexts")[0] == UPLOADING_TEXT

    logger.info("The page navigates to the dashboard about 5 s later")
    expect(page).to_have_url(base_url + DASHBOARD, timeout=(PAGE_RELOAD_DELAY_S + 8) * 1000)
    navigated_after_s = time.monotonic() - clicked_at
    logger.info(f"Dashboard shown {navigated_after_s:.1f}s after the click")
    assert PAGE_RELOAD_DELAY_S - 2 <= navigated_after_s <= PAGE_RELOAD_DELAY_S + 5

    logger.info("The board did not restart")
    web_login.assert_no_restart(uptime_before_s, measured_at)
