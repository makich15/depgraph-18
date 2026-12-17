"""Command-line configuration and validation for the application."""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
import re


PACKAGE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
VERSION_PATTERN = re.compile(r"^[0-9]+(?:\.[0-9A-Za-z+-]+)*$")
HTTP_SCHEMES = {"http", "https"}
TRUE_VALUES = {"true", "1", "on", "yes"}
FALSE_VALUES = {"false", "0", "off", "no"}
MINIMUM_DEPTH = 0


class ConfigError(ValueError):
    """Raised when a command-line setting is invalid."""


@dataclass(frozen=True)
class Settings:
    """Validated user settings for one dependency analysis run."""

    package: str
    repo: str
    test_mode: bool
    version: str | None
    max_depth: int
    filter_text: str | None


def parse_bool(value: str) -> bool:
    """Convert a supported textual boolean to a Python boolean."""
    normalized = value.strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise ConfigError("--test-mode must be true or false")


def validate_package(value: str) -> str:
    """Validate and normalize a NuGet package identifier."""
    package = value.strip()
    if not PACKAGE_PATTERN.fullmatch(package):
        raise ConfigError("--package must be a non-empty package ID")
    return package


def validate_repo(value: str, test_mode: bool) -> str:
    """Validate a test-file path or an HTTP(S) NuGet service URL."""
    repo = value.strip()
    if not repo:
        raise ConfigError("--repo must not be empty")
    if test_mode:
        if not Path(repo).is_file():
            raise ConfigError("test repository file does not exist: " + repo)
        return str(Path(repo))
    parsed = urlparse(repo)
    if parsed.scheme not in HTTP_SCHEMES or not parsed.netloc:
        raise ConfigError("--repo must be a valid HTTP(S) URL")
    return repo


def validate_version(value: str) -> str | None:
    """Validate an optional NuGet version string."""
    version = value.strip()
    if not version:
        return None
    if not VERSION_PATTERN.fullmatch(version):
        raise ConfigError("--version has an invalid version format")
    return version


def validate_depth(value: int) -> int:
    """Ensure that maximum dependency depth is not negative."""
    if value < MINIMUM_DEPTH:
        raise ConfigError("--max-depth cannot be negative")
    return value


def validate_filter(value: str) -> str | None:
    """Normalize an optional package-name filter substring."""
    filter_text = value.strip()
    if any(char in filter_text for char in "\r\n"):
        raise ConfigError("--filter must be a single line")
    return filter_text or None


def make_settings(package: str, repo: str, test_mode: str,
                  version: str, max_depth: int,
                  filter_text: str) -> Settings:
    """Validate raw arguments and return an immutable settings object."""
    is_test = parse_bool(test_mode)
    return Settings(
        package=validate_package(package),
        repo=validate_repo(repo, is_test),
        test_mode=is_test,
        version=validate_version(version),
        max_depth=validate_depth(max_depth),
        filter_text=validate_filter(filter_text),
    )


def format_settings(settings: Settings) -> str:
    """Format validated settings as key-value lines."""
    values = (
        ("package", settings.package),
        ("repo", settings.repo),
        ("test_mode", str(settings.test_mode).lower()),
        ("version", settings.version or "(latest)"),
        ("max_depth", str(settings.max_depth)),
        ("filter", settings.filter_text or "(none)"),
    )
    return "\n".join("%s=%s" % item for item in values)
