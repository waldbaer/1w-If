import time

from tests.env.config_model import ConfigModel
from tests.env.logger import Logger
from tests.env.web_client import WebClient

logger = Logger.get(__name__)


class ConfigRestore:
    """Remembers the configuration page values and stores them again in the teardown."""

    def __init__(self, env_config: ConfigModel) -> None:
        self._env_config = env_config
        web = WebClient.from_config(self._env_config)
        web.ensure_login()
        self.original = web.config_values()
        # Set by a test while the board runs with test values (it restarted after saving them): the teardown then
        # restarts again after storing the original values.
        self.restart_needed = False
        logger.info(f"Original configuration: {self.original}")

    def restore(self) -> None:
        web = WebClient.from_config(self._env_config)
        web.wait_until_up(self._env_config.timeouts.restart_s)
        web.ensure_login()  # new login: a restart ends all sessions
        response = web.save_config(self.original)
        assert response.status_code == 200, f"Restoring the configuration failed: {response.status_code}"
        if self.restart_needed:
            logger.info("Restart to apply the restored configuration")
            requested_at = time.monotonic()
            assert web.restart().status_code == 200
            web.wait_for_restart(requested_at, self._env_config.timeouts.restart_s)
            self.restart_needed = False
        restored = web.config_values()
        assert restored == self.original, f"Configuration not restored: {restored} != {self.original}"
        logger.info("Original configuration restored")
