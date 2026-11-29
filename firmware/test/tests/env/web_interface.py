"""What the tests expect of the board's web interface.

Every test and helper takes routes, texts and limits from here. The values are written down on
purpose instead of being read from firmware/data, so a changed web file makes a test fail.
"""

import re
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent.parent.parent / "data"  # firmware/data: the web files flashed by flash-fs.sh

# ---- Routes ----------------------------------------------------------------------------------------------------------
LOGIN_PAGE = "/login"
LOGOUT = "/logout"
DASHBOARD = "/"
CONFIG_PAGE = "/config"
CONSOLE_PAGE = "/console"
OTA_PAGE = "/ota"
SAVE = "/save"
RESTART = "/restart"
OTA_UPDATE = "/ota_update"

MENU_PAGES = [DASHBOARD, CONFIG_PAGE, CONSOLE_PAGE, OTA_PAGE]  # protected pages, all show the menu
ALL_PAGES = [LOGIN_PAGE, *MENU_PAGES]
STYLE_CSS = "/css/style.css"
MENU_JS = "/js/menu.js"  # LoadMenu(): the menu of every page except login
CONFIG_UTIL_JS = "/js/config-util.js"  # restartHardware()
EMBLEM = "/img/logo-emblem.svg"
STATIC_FILES = [STYLE_CSS, MENU_JS, CONFIG_UTIL_JS, EMBLEM]  # served without session

MENU_ENTRIES = [
    (DASHBOARD, "Dashboard"),
    (CONFIG_PAGE, "Configuration"),
    (CONSOLE_PAGE, "Console"),
    (OTA_PAGE, "OTA"),
    (LOGOUT, "Logout"),
]

# ---- Session ---------------------------------------------------------------------------------------------------------
SESSION_COOKIE_NAME = "OWIF_SESSION_ID"
SESSION_TIMEOUT_S = 30 * 60
SESSION_TOKEN_BYTES = 20
SESSION_TOKEN_PATTERN = re.compile(rf"[0-9a-f]{{{2 * SESSION_TOKEN_BYTES}}}")

# ---- Response texts --------------------------------------------------------------------------------------------------
LOGIN_SUCCESS = "LOGIN_SUCCESS"
LOGIN_FAILED = "Login failed"
SAVE_RESPONSE = "Stored! Restart necessary..."
RESTART_RESPONSE = "Restarting... (Reloading page in 5sec)"
OTA_SUCCESS = "Update success! Restarting..."
OTA_FAILED = "Update failed!"

# ---- Pages -----------------------------------------------------------------------------------------------------------
PRODUCT_NAME = "1-Wire Interface"
ONE_WIRE_CHANNELS = (1, 2, 3, 4)
ONE_WIRE_CHANNEL_CHECKBOXES = tuple(f"ow_ch{channel}_enabled" for channel in ONE_WIRE_CHANNELS)
CONFIG_CHECKBOXES = ("serial_log", "web_log", *ONE_WIRE_CHANNEL_CHECKBOXES)  # sent by the form only when checked
# Setting groups of the configuration form (h1), then the restart button below the form (h2)
CONFIG_HEADINGS = ["Logging", "1-Wire", "Ethernet", "OTA Config (espota)", "WebServer", "MQTT", "NTP", "Control"]
CONFIG_PASSWORD_FIELDS = ("ota_pass", "webserver_pass", "mqtt_pass")  # always shown empty, empty keeps the stored one
DEVICES_HEADING = "Available 1-Wire Devices"  # dashboard; the page script appends " (<number of devices>)"
DEVICES_TABLE_HEADER = ["Device ID", "Channel", "Attributes"]
RESTART_BUTTON = "Restart Hardware"
PAGE_RELOAD_DELAY_S = 5.0  # page scripts reload / navigate 5 s after a restart or upload response


# ---- Look (css/style.css, the 1w-If palette) -------------------------------------------------------------------------
BACKGROUND_COLOR = "#30323e"
TEXT_COLOR = "#F2F2F2"
HIGHLIGHT_COLOR = "#2682A6"  # active menu entry
LOG_LEVEL_COLORS = {  # console line color by level letter (class log-<L>)
    "S": "#888888",
    "V": "#AAAAAA",
    "D": "#61AFEF",
    "I": "#98C379",
    "W": "#E5C07B",
    "E": "#E06C75",
    "F": "#FF1A1A",
}


def css_rgb(hex_color: str) -> str:
    """Color as the browser reports a computed style.

    Returns:
        The color as 'rgb(r, g, b)'.
    """
    value = hex_color.lstrip("#")
    red, green, blue = (int(value[index : index + 2], 16) for index in (0, 2, 4))
    return f"rgb({red}, {green}, {blue})"


def page_title(hostname: str) -> str:
    return f"{PRODUCT_NAME} ({hostname})"


def relative(path: str) -> str:
    """Route as the pages reference it (src="js/menu.js").

    Returns:
        The route without the leading slash.
    """
    return path.lstrip("/")
