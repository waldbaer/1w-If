from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
import requests
from playwright.sync_api import Browser, BrowserContext, Page
from playwright.sync_api import Error as PlaywrightError

from tests.env.config_model import ConfigModel
from tests.env.config_restore import ConfigRestore
from tests.env.log_socket import LogSocket
from tests.env.logger import Logger
from tests.env.web_client import WebClient
from tests.env.web_interface import LOGIN_PAGE, SESSION_COOKIE_NAME

logger = Logger.get(__name__)

SCREENSHOT_DIR = Path(__file__).parent.parent / "screenshots"


# ---- Options and markers ---------------------------------------------------------------------------------------------


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--run-slow", action="store_true", default=False, help="also run tests marked 'slow'")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    # A default '-m "not slow"' in addopts would be replaced by any -m on the command line, so slow tests are skipped
    # here unless --run-slow is given.
    if config.getoption("--run-slow"):
        return
    skip_slow = pytest.mark.skip(reason="slow test: run with --run-slow")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)


# ---- Test environment ------------------------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def env_config() -> ConfigModel:
    try:
        config = ConfigModel.load_from_yaml()
    except (FileNotFoundError, ValueError) as e:
        pytest.exit(str(e), returncode=pytest.ExitCode.USAGE_ERROR)
    if not config.board.host:
        pytest.exit(
            "board.host is missing in test_env_config.yaml: enter the host of the board under test "
            "(see example_test_env_config.yaml)",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )
    return config


@pytest.fixture(scope="session", autouse=True)
def board_reachable(env_config: ConfigModel) -> None:
    """Stops the run before the first test if the board does not answer."""
    web = WebClient.from_config(env_config)
    try:
        response = web.get(LOGIN_PAGE, token=None, timeout=5)
        response.raise_for_status()
    except requests.RequestException as e:
        pytest.exit(
            f"Board '{web.host}' not reachable ({web.base_url}{LOGIN_PAGE}: {e}). "
            "Check board.host in test_env_config.yaml.",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )


# ---- HTTP / WebSocket ------------------------------------------------------------------------------------------------


@pytest.fixture
def web(env_config: ConfigModel) -> WebClient:
    # New HTTP client, not logged in.
    return WebClient.from_config(env_config)


@pytest.fixture
def web_login(web: WebClient) -> WebClient:
    # New HTTP client, logged in with the configured web credentials.
    web.ensure_login()
    return web


@pytest.fixture
def log_socket(env_config: ConfigModel) -> Generator[LogSocket]:
    # Log WebSocket connected, history received.
    socket = LogSocket.from_config(env_config).connect()
    yield socket
    socket.close()


@pytest.fixture
def config_restore(env_config: ConfigModel) -> Generator[ConfigRestore]:
    restore = ConfigRestore(env_config)
    yield restore
    restore.restore()


@pytest.fixture
def firmware_image(env_config: ConfigModel) -> bytes:
    path = env_config.ota.firmware_image
    if not path.is_file():
        pytest.skip(f"Firmware image {path} not found: build the firmware first (./build.sh in firmware/)")
    return path.read_bytes()


# ---- Browser (pytest-playwright) -------------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def base_url(env_config: ConfigModel) -> str:
    return WebClient.from_config(env_config).base_url


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args: dict, env_config: ConfigModel) -> dict:
    launch_args = dict(browser_type_launch_args)
    if env_config.browser.executable_path:
        launch_args["executable_path"] = env_config.browser.executable_path
    return launch_args


@pytest.fixture(scope="session")
def browser(launch_browser: Any) -> Generator[Browser]:  # noqa: ANN401
    try:
        browser = launch_browser()
    except PlaywrightError as e:
        if "Executable doesn't exist" in str(e):
            pytest.fail(
                "Chromium for Playwright is not installed: run 'pdm run install-browser' in firmware/test "
                "(or set browser.executable_path in test_env_config.yaml)",
                pytrace=False,
            )
        raise
    yield browser
    browser.close()


@pytest.fixture
def logged_in_page(context: BrowserContext, page: Page, web_login: WebClient, base_url: str) -> Page:
    # Browser page with the session cookie of an HTTP login, so the test does not depend on the login form.
    context.add_cookies(
        [{"name": SESSION_COOKIE_NAME, "value": web_login.token, "url": base_url, "httpOnly": True, "sameSite": "Lax"}]
    )
    return page


@pytest.fixture(scope="session")
def screenshot_dir() -> Path:
    SCREENSHOT_DIR.mkdir(exist_ok=True)
    return SCREENSHOT_DIR
