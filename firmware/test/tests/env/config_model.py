from dataclasses import dataclass, field
from pathlib import Path
from typing import List

import yaml

from tests.env.one_wire_address import OneWireAddress
from tests.env.one_wire_device_def import OneWireDeviceDefinition

TEST_ROOT_DIR = Path(__file__).parent.parent.parent
CONFIG_FILE_NAME = "test_env_config.yaml"
EXAMPLE_CONFIG_FILE_NAME = "example_test_env_config.yaml"


# ---- MQTT / 1-Wire devices (top-level keys of the environment file) --------------------------------------------------


@dataclass(frozen=True)
class MqttConfig:
    broker: str = "localhost"
    port: int = 1883
    username: str | None = None
    password: str | None = field(default=None, repr=False)  # not shown in test reports
    cmd_topic: str = "1wIf/cmd"
    status_topic: str = "1wIf/stat"


@dataclass(frozen=True)
class DeviceConfig:
    device_id: OneWireAddress
    channel: int


# ---- Web interface (sections of the environment file) ----------------------------------------------------------------


@dataclass(frozen=True)
class BoardConfig:
    host: str = ""  # no default: a wrong board (e.g. a productive one) must never be tested by accident


@dataclass(frozen=True)
class WebConfig:
    user: str = "admin"
    password: str = field(default="1w-If", repr=False)


@dataclass(frozen=True)
class OtaConfig:
    password: str = field(default="1w-If", repr=False)
    firmware_image: Path = TEST_ROOT_DIR / "../.pio/build/wt32-eth01_espota/firmware.bin"


@dataclass(frozen=True)
class TimeoutsConfig:
    restart_s: float = 60.0
    time_tolerance_s: float = 30.0


@dataclass(frozen=True)
class BrowserConfig:
    executable_path: str = ""


@dataclass(frozen=True)
class ConfigModel:
    mqtt: MqttConfig
    devices: List[DeviceConfig] = field(default_factory=list)
    board: BoardConfig = field(default_factory=BoardConfig)
    web: WebConfig = field(default_factory=WebConfig)
    ota: OtaConfig = field(default_factory=OtaConfig)
    timeouts: TimeoutsConfig = field(default_factory=TimeoutsConfig)
    browser: BrowserConfig = field(default_factory=BrowserConfig)

    @staticmethod
    def load_from_yaml(file_path: Path = TEST_ROOT_DIR / CONFIG_FILE_NAME) -> "ConfigModel":
        """Loads the test environment file.

        A missing board.host is no error here, so the MQTT test modules (which load the file at import) are still
        collected; the session fixture env_config stops the run with a hint instead.

        Returns:
            The test environment.

        Raises:
            FileNotFoundError: the environment file does not exist.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(
                f"Test environment file not found: {path}. "
                f"Copy {EXAMPLE_CONFIG_FILE_NAME} to {CONFIG_FILE_NAME} and adapt it to the board under test."
            )

        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        # MqttConfig
        mqtt_config = MqttConfig(
            broker=data.get("broker", MqttConfig.broker),
            port=data.get("port", MqttConfig.port),
            username=data.get("username"),
            password=data.get("password"),
            cmd_topic=data.get("cmd_topic", MqttConfig.cmd_topic),
            status_topic=data.get("status_topic", MqttConfig.status_topic),
        )

        # Devices List
        devices_config = []
        for device_data in data.get("devices", []):
            device_id = OneWireAddress(device_data["device_id"])
            channel = device_data["channel"]
            devices_config.append(DeviceConfig(device_id, channel))

        board = data.get("board") or {}
        web = data.get("web") or {}
        ota = data.get("ota") or {}
        timeouts = data.get("timeouts") or {}
        browser = data.get("browser") or {}

        # The firmware image path is relative to the directory of the environment file (firmware/test).
        firmware_image = Path(ota.get("firmware_image", OtaConfig.firmware_image))
        if not firmware_image.is_absolute():
            firmware_image = path.parent / firmware_image

        return ConfigModel(
            mqtt=mqtt_config,
            devices=devices_config,
            board=BoardConfig(host=str(board.get("host") or "")),
            web=WebConfig(
                user=str(web.get("user", WebConfig.user)), password=str(web.get("password", WebConfig.password))
            ),
            ota=OtaConfig(
                password=str(ota.get("password", OtaConfig.password)), firmware_image=firmware_image.resolve()
            ),
            timeouts=TimeoutsConfig(
                restart_s=float(timeouts.get("restart_s", TimeoutsConfig.restart_s)),
                time_tolerance_s=float(timeouts.get("time_tolerance_s", TimeoutsConfig.time_tolerance_s)),
            ),
            browser=BrowserConfig(executable_path=str(browser.get("executable_path") or "")),
        )

    def assert_no_password(self, text: str, where: str) -> None:
        """Asserts that the text contains neither the configured OTA password nor the web password."""
        for name, password in [("OTA", self.ota.password), ("web", self.web.password)]:
            assert password not in text, f"{where} contains the {name} password"

    # ---- 1-Wire devices ----

    def get_family_codes_from_devices(self) -> List[int]:
        family_codes = set()
        for device in self.devices:
            family_codes.add(device.device_id.get_family_code())
        return sorted(family_codes)

    def get_by_family_code(self, family_code: int) -> List[OneWireAddress]:
        return [device for device in self.devices if device.device_id.get_family_code() == family_code]

    def get_by_attribute(self, attribute: str) -> List[OneWireAddress]:
        filtered_devices = []
        for device in self.devices:
            device_attributes = OneWireDeviceDefinition.get_attributes(device.device_id)
            if attribute in device_attributes:
                filtered_devices.append(device)

        return filtered_devices
