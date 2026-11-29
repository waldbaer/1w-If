import pytest

from tests.env.config_model import ConfigModel
from tests.env.logger import Logger
from tests.env.web_client import WebClient, assert_redirect_to_login, forged_token
from tests.env.web_interface import (
    DASHBOARD,
    LOGIN_FAILED,
    LOGIN_SUCCESS,
    SESSION_COOKIE_NAME,
    SESSION_TIMEOUT_S,
    SESSION_TOKEN_PATTERN,
)

logger = Logger.get(__name__)


def test_login_correct_credentials(web: WebClient) -> None:
    logger.info("Login with the configured web credentials")
    response = web.login()
    assert response.status_code == 200
    assert response.text == LOGIN_SUCCESS

    cookie = web.session_cookie(response)
    assert cookie.name == SESSION_COOKIE_NAME
    assert SESSION_TOKEN_PATTERN.fullmatch(cookie.value), f"Unexpected session token: {cookie.value!r}"
    assert "httponly" in cookie.attributes
    assert cookie.attributes.get("samesite") == "Lax"
    assert cookie.attributes.get("path") == "/"
    assert cookie.attributes.get("max-age") == str(SESSION_TIMEOUT_S)

    logger.info("The session gives access to the dashboard")
    response = web.get(DASHBOARD)
    assert response.status_code == 200


def test_login_tokens_differ(web: WebClient) -> None:
    first = web.ensure_login()
    second = web.ensure_login()
    assert first != second


@pytest.mark.parametrize("wrong", ["password", "user", "both_empty"])
def test_login_wrong_credentials(web: WebClient, env_config: ConfigModel, wrong: str) -> None:
    # The correct part comes from the test environment file, the wrong part is derived from it.
    user, password = env_config.web.user, env_config.web.password
    if wrong == "password":
        password = f"wrong-{password}"
    elif wrong == "user":
        user = f"wrong-{user}"
    else:
        user, password = "", ""

    response = web.login(user=user, password=password)
    assert response.status_code == 401
    assert response.text == LOGIN_FAILED
    assert "Set-Cookie" not in response.headers
    assert web.token is None


@pytest.mark.parametrize(
    "sent_fields", [["user"], ["pass"], []], ids=["missing_password", "missing_user", "missing_both"]
)
def test_login_missing_fields(web: WebClient, env_config: ConfigModel, sent_fields: list[str]) -> None:
    credentials = {"user": env_config.web.user, "pass": env_config.web.password}
    response = web.post_login({field: credentials[field] for field in sent_fields})
    assert response.status_code == 400
    assert "Set-Cookie" not in response.headers
    assert web.token is None


def test_logout(web_login: WebClient) -> None:
    old_token = web_login.token

    logger.info("Logout ends the session and redirects to the login page")
    response = web_login.logout()
    assert_redirect_to_login(response)
    assert web_login.session_cookie(response).attributes.get("max-age") == "0"

    logger.info("The old token is rejected afterwards")
    assert_redirect_to_login(web_login.get(DASHBOARD, token=old_token))


def test_forged_token_rejected(web: WebClient) -> None:
    assert_redirect_to_login(web.get(DASHBOARD, token=forged_token()))
