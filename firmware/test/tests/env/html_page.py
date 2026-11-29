import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

# Template variables of the web interface: %NAME%
TEMPLATE_VARIABLE_PATTERN = re.compile(r"%[A-Z][A-Z0-9_]*%")

# The page script sets the stored log level: document.getElementById('log_level-select').value = "<n>";
LOG_LEVEL_SCRIPT_PATTERN = re.compile(r"getElementById\('log_level-select'\)\.value\s*=\s*\"([^\"]*)\"")

VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

# The dashboard script holds the available 1-Wire devices: const ow_devices_json = '{"devices":[...]}';
# (anchored at the line start: the line below it is a commented-out example of the same assignment)
OW_DEVICES_SCRIPT_PATTERN = re.compile(r"^\s*const ow_devices_json = '(.*)';\s*$", re.MULTILINE)

# Dashboard uptime: [Nd ]HH:MM:SS.mmm
UPTIME_PATTERN = re.compile(r"^(?:(?P<days>\d+)d )?(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2})\.(?P<ms>\d{3})$")


@dataclass
class FormInput:
    tag: str  # input | select
    attrs: dict[str, str | None]
    options: list[str] = field(default_factory=list)  # values of the <option>s of a <select>

    @property
    def name(self) -> str | None:
        return self.attrs.get("name")

    @property
    def type(self) -> str:
        return (self.attrs.get("type") or ("select" if self.tag == "select" else "text")).lower()

    @property
    def value(self) -> str | None:
        return self.attrs.get("value")

    @property
    def checked(self) -> bool:
        return "checked" in self.attrs


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.inputs: list[FormInput] = []
        self.script_sources: list[str] = []
        self.inline_scripts: list[str] = []
        self.buttons: list[tuple[str, dict[str, str | None]]] = []
        self.headings: list[str] = []
        self.spans: list[str] = []
        # Open elements: (tag, attributes, collected text). Text is collected by every open element, so nested
        # elements such as <span><strong>value</strong></span> keep their text.
        self._stack: list[tuple[str, dict[str, str | None], list[str]]] = []
        self._select: FormInput | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "input":
            self.inputs.append(FormInput(tag=tag, attrs=attributes))
        elif tag == "select":
            self._select = FormInput(tag=tag, attrs=attributes)
            self.inputs.append(self._select)
        elif tag == "option" and self._select is not None:
            self._select.options.append(attributes.get("value") or "")
        elif tag == "script" and attributes.get("src"):
            self.script_sources.append(attributes["src"] or "")
        if tag not in VOID_ELEMENTS:
            self._stack.append((tag, attributes, []))

    def handle_endtag(self, tag: str) -> None:
        if tag == "select":
            self._select = None
        # Close up to the matching open element (tolerates missing end tags of nested elements)
        for depth in range(len(self._stack) - 1, -1, -1):
            if self._stack[depth][0] == tag:
                break
        else:
            return
        while len(self._stack) > depth:
            open_tag, attributes, collected = self._stack.pop()
            self._element_closed(open_tag, attributes, "".join(collected))

    def _element_closed(self, tag: str, attributes: dict[str, str | None], raw_text: str) -> None:
        text = raw_text.strip()
        if tag == "title":
            self.title = text
        elif tag == "script" and not attributes.get("src"):
            self.inline_scripts.append(raw_text)
        elif tag == "button":
            self.buttons.append((text, attributes))
        elif tag in {"h1", "h2", "summary"}:
            self.headings.append(text)
        elif tag == "span":
            self.spans.append(text)

    def handle_data(self, data: str) -> None:
        for _, _, collected in self._stack:
            collected.append(data)


class HtmlPage:
    def __init__(self, html: str) -> None:
        self.html = html
        parser = _PageParser()
        parser.feed(html)
        parser.close()
        self.title = parser.title
        self.inputs = parser.inputs
        self.script_sources = parser.script_sources
        self.inline_scripts = parser.inline_scripts
        self.buttons = parser.buttons
        self.headings = parser.headings
        self.spans = parser.spans

    # ---- Generic ----

    def unreplaced_template_variables(self) -> list[str]:
        return TEMPLATE_VARIABLE_PATTERN.findall(self.html)

    def input(self, name: str) -> FormInput:
        for form_input in self.inputs:
            if form_input.name == name:
                return form_input
        raise AssertionError(f"No form field named {name!r}")

    def button(self, text: str) -> dict[str, str | None]:
        for button_text, attributes in self.buttons:
            if button_text == text:
                return attributes
        raise AssertionError(f"No button {text!r} (buttons: {[text for text, _ in self.buttons]})")

    # ---- Dashboard ----

    def dashboard_values(self) -> dict[str, str]:
        """System info block: '<span>Label:</span><span><strong>value</strong></span>' pairs.

        Returns:
            The values by label, without the trailing colon.
        """
        values = {}
        for label, value in zip(self.spans[0::2], self.spans[1::2], strict=False):
            values[label.rstrip(":")] = value
        return values

    def ow_devices(self) -> list[dict]:
        """Available 1-Wire devices, embedded as JSON in the dashboard script (rendered as a table by the browser).

        Returns:
            The devices: [{"channel": 1, "device_id": "28.8F0945161301", "attributes": ["presence", ...]}, ...]
        """
        match = OW_DEVICES_SCRIPT_PATTERN.search(self.html)
        assert match is not None, "Dashboard script does not define ow_devices_json"
        devices = json.loads(match.group(1)).get("devices")
        assert isinstance(devices, list), f"ow_devices_json has no device list: {match.group(1)!r}"
        return devices

    # ---- Configuration page ----

    def log_level(self) -> str:
        """Stored log level, set by the page script (not a form attribute).

        Returns:
            The log level as the option value string ("0" to "6").
        """
        match = LOG_LEVEL_SCRIPT_PATTERN.search(self.html)
        assert match is not None, "Configuration page script does not set the log level"
        return match.group(1)

    def config_values(self) -> dict[str, str | bool]:
        """Values the configuration page shows, keyed by form field name.

        Returns:
            Text fields as strings, checkboxes as booleans, the log level as option value string.
        """
        values: dict[str, str | bool] = {"log_level": self.log_level()}
        for form_input in self.inputs:
            if form_input.name is None or form_input.tag == "select":
                continue
            if form_input.type == "checkbox":
                values[form_input.name] = form_input.checked
            elif form_input.type in {"text", "number", "password"}:
                values[form_input.name] = form_input.value or ""
        return values


def parse_uptime_s(uptime: str) -> float:
    match = UPTIME_PATTERN.match(uptime)
    assert match is not None, f"Uptime does not match '[Nd ]HH:MM:SS.mmm': {uptime!r}"
    days = int(match.group("days") or 0)
    return (
        days * 86400
        + int(match.group("h")) * 3600
        + int(match.group("m")) * 60
        + int(match.group("s"))
        + int(match.group("ms")) / 1000
    )
