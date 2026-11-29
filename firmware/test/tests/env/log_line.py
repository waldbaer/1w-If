import re
from dataclasses import dataclass

# YYYY-MM-DD HH:MM:SS.mmm [L] [Component] message
LOG_LINE_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}) \[(?P<level>[SFEWIDV])\] \[(?P<component>[^\]]+)\] "
    r"(?P<message>.*)$"
)

LEVEL_NAMES = {
    "S": "Silent",
    "F": "Fatal",
    "E": "Error",
    "W": "Warning",
    "I": "Info",
    "D": "Debug",
    "V": "Verbose",
}


@dataclass(frozen=True)
class LogLine:
    raw: str
    timestamp: str
    level: str
    component: str
    message: str

    @staticmethod
    def parse(line: str) -> "LogLine | None":
        match = LOG_LINE_PATTERN.match(line)
        if match is None:
            return None
        return LogLine(raw=line, **match.groupdict())

    @staticmethod
    def parse_or_fail(line: str) -> "LogLine":
        log_line = LogLine.parse(line)
        assert log_line is not None, f"Log line does not match 'YYYY-MM-DD HH:MM:SS.mmm [L] [Component] ...': {line!r}"
        return log_line


# Configuration printout of the Persistency component (startup and after saving), grouped in sections:
#   [Persistency] +- Configuration ----...
#   [Persistency] | Ethernet
#   [Persistency] |   Hostname:  owif
#   [Persistency] | MQTT:
#   [Persistency] |   Server:    192.168.0.10:1883
#   [Persistency] +-----...
# Keys repeat in different sections (MQTT and NTP both have 'Server'), so the values are kept per section.
PRINTOUT_START = "[Persistency] +- Configuration"
PRINTOUT_END_PATTERN = re.compile(r"\[Persistency\] \+-+\s*$")
PRINTOUT_SECTION_PATTERN = re.compile(r"\[Persistency\] \| (?P<section>[\w-]+):?\s*$")
PRINTOUT_VALUE_PATTERN = re.compile(r"\[Persistency\] \|\s{2,}(?P<key>[\w-]+):\s+(?P<value>.*?)\s*$")

# Log level option values of the configuration page -> names in the printout
PRINTOUT_LOG_LEVELS = {"0": "Off", "1": "Fatal", "2": "Error", "3": "Warn", "4": "Info", "5": "Debug", "6": "Verbose"}


@dataclass(frozen=True)
class ConfigPrintout:
    lines: list[str]
    # Values by section and key, e.g. {"Logging": {"Log-Level": "Verbose", ...}, "NTP": {"Server": "pool.ntp.org"}}
    values: dict[str, dict[str, str]]

    @staticmethod
    def find_last(lines: list[str]) -> "ConfigPrintout | None":
        """Finds the last complete configuration printout in the lines.

        Returns:
            The printout, or None if the lines contain no complete printout.
        """
        starts = [index for index, line in enumerate(lines) if PRINTOUT_START in line]
        for start in reversed(starts):
            for end in range(start + 1, len(lines)):
                if PRINTOUT_END_PATTERN.search(lines[end]):
                    block = lines[start : end + 1]
                    return ConfigPrintout(lines=block, values=ConfigPrintout._parse_values(block))
        return None

    @staticmethod
    def _parse_values(block: list[str]) -> dict[str, dict[str, str]]:
        values: dict[str, dict[str, str]] = {}
        section = ""
        for line in block:
            if match := PRINTOUT_SECTION_PATTERN.search(line):
                section = match.group("section")
                values.setdefault(section, {})
            elif match := PRINTOUT_VALUE_PATTERN.search(line):
                values.setdefault(section, {})[match.group("key")] = match.group("value")
        return values
