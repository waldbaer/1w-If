import time

import pytest

from tests.env.config_model import ConfigModel
from tests.env.logger import Logger
from tests.env.web_client import WebClient, assert_redirect_to_login
from tests.env.web_interface import DASHBOARD, SESSION_TIMEOUT_S

logger = Logger.get(__name__)

IDLE_S = SESSION_TIMEOUT_S + 60  # 31 min
KEEPALIVE_INTERVAL_S = 10 * 60


@pytest.mark.slow
def test_session_timeout(env_config: ConfigModel) -> None:
    # Session A stays idle, session B makes a request every 10 minutes.
    idle = WebClient.from_config(env_config)
    idle.ensure_login()
    active = WebClient.from_config(env_config)
    active.ensure_login()

    start = time.monotonic()
    end = start + IDLE_S
    next_request = start + KEEPALIVE_INTERVAL_S
    logger.info(f"Session A idle for {IDLE_S / 60:.0f} min, session B active every {KEEPALIVE_INTERVAL_S / 60:.0f} min")
    while (now := time.monotonic()) < end:
        if now >= next_request:
            logger.info(f"{(now - start) / 60:.1f} min: request with session B")
            assert active.get(DASHBOARD).status_code == 200, "Active session B expired"
            next_request += KEEPALIVE_INTERVAL_S
        time.sleep(max(0.0, min(next_request, end) - time.monotonic()))

    logger.info("Idle session A has expired")
    assert_redirect_to_login(idle.get(DASHBOARD))

    logger.info("Active session B is still valid")
    assert active.get(DASHBOARD).status_code == 200
