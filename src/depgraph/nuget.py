"""Read direct dependency metadata from a NuGet V3 package source."""

from dataclasses import dataclass
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen
import xml.etree.ElementTree as element_tree


HTTP_TIMEOUT = 60
HTTP_RETRY_ATTEMPTS = 3
HTTP_RETRY_LIMIT = 2
RETRY_DELAY_SECONDS = 1
RETRY_ATTEMPT_OFFSET = 1
RETRYABLE_HTTP_CODES = frozenset({429, 500, 502, 503, 504})
USER_AGENT = "DepGraph18/0.3 (Python standard library)"
PACKAGE_BASE_TYPE = "PackageBaseAddress/3.0.0"
HTTP_NOT_FOUND = 404
VERSION_COMPONENTS_MINIMUM = 3
VERSION_COMPONENTS_NORMALIZED = 4
SINGLE_RANGE_PART_COUNT = 1
COMPARISON_EQUAL = 0


class NuGetError(RuntimeError):
    """Raised when NuGet metadata cannot be retrieved or parsed."""


@dataclass(frozen=True)
class Dependency:
    """One direct dependency declared by a package manifest."""

    package_id: str
    version_range: str
    target_framework: str


class NuGetClient:
    """Retrieve package manifests through the NuGet V3 HTTP protocol."""

    def __init__(self, service_index_url: str) -> None:
        """Create a client for the given NuGet V3 service index."""
        self.service_index_url = service_index_url
        self._package_base_url: str | None = None

    def get_direct_dependencies(
        self,
        package_id: str,
        version: str,
    ) -> list[Dependency]:
        """Return direct dependencies for one exact package version."""
        base_url = self._get_package_base()
        manifest_url = self._build_manifest_url(
            base_url, package_id, version
        )
        manifest_data = self._download(manifest_url)
        return parse_manifest(manifest_data)

    def get_available_versions(self, package_id: str) -> list[str]:
        """Return versions listed by the NuGet flat-container endpoint."""
        base_url = self._get_package_base()
        safe_id = quote(package_id.lower(), safe=".-")
        versions_url = urljoin(base_url, f"{safe_id}/index.json")
        data = self._download(versions_url)
        try:
            document = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise NuGetError("NuGet version index is not valid JSON") from error
        versions = None
        if isinstance(document, dict):
            versions = document.get("versions")
        if not isinstance(versions, list):
            raise NuGetError("NuGet version index has no versions list")
        result = [item for item in versions if isinstance(item, str)]
        if not result:
            message = "NuGet package has no published versions: " + package_id
            raise NuGetError(message)
        return result

    def resolve_version(self, package_id: str, version_range: str) -> str:
        """Select the highest published version matching a NuGet range."""
        versions = self.get_available_versions(package_id)
        return select_version(versions, version_range)

    def _get_package_base(self) -> str:
        """Return the cached flat-container URL."""
        if self._package_base_url is None:
            index = self._get_service_index()
            self._package_base_url = self._find_package_base(index)
        return self._package_base_url

    def _get_service_index(self) -> dict:
        """Download and decode the NuGet service index JSON document."""
        data = self._download(self.service_index_url)
        try:
            index = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise NuGetError("NuGet service index is not valid JSON") from error
        if not isinstance(index, dict):
            raise NuGetError("NuGet service index must be a JSON object")
        return index

    def _find_package_base(self, service_index: dict) -> str:
        """Find the PackageBaseAddress resource in the service index."""
        resources = service_index.get("resources", [])
        if not isinstance(resources, list):
            raise NuGetError("NuGet service index has invalid resources")
        for resource in resources:
            if not isinstance(resource, dict):
                continue
            resource_type = resource.get("@type", [])
            if isinstance(resource_type, str):
                resource_types = [resource_type]
            elif isinstance(resource_type, list):
                resource_types = resource_type
            else:
                continue
            if PACKAGE_BASE_TYPE not in resource_types:
                continue
            resource_url = resource.get("@id", "")
            if resource_url.startswith(("http://", "https://")):
                return resource_url.rstrip("/") + "/"
        raise NuGetError(
            "NuGet service index has no PackageBaseAddress/3.0.0 resource"
        )

    def _build_manifest_url(
        self,
        base_url: str,
        package_id: str,
        version: str,
    ) -> str:
        """Build the flat-container URL for a package's nuspec manifest."""
        lower_id = quote(package_id.lower(), safe=".-")
        normalized = normalize_version(version)
        lower_version = quote(normalized, safe=".-")
        relative_path = (
            f"{lower_id}/{lower_version}/{lower_id}.nuspec"
        )
        return urljoin(base_url, relative_path)

    def _download(self, url: str) -> bytes:
        """Download a resource with retries for temporary network failures."""
        request = Request(url, headers={"User-Agent": USER_AGENT})
        for attempt in range(HTTP_RETRY_ATTEMPTS):
            try:
                with urlopen(request, timeout=HTTP_TIMEOUT) as response:
                    return response.read()
            except HTTPError as error:
                if self._should_retry_http(error, attempt):
                    self._wait_before_retry(attempt)
                    continue
                message = self._http_error_message(error, url)
                raise NuGetError(message) from error
            except (URLError, TimeoutError, OSError) as error:
                if attempt < HTTP_RETRY_LIMIT:
                    self._wait_before_retry(attempt)
                    continue
                message = "cannot access NuGet resource: " + str(error)
                raise NuGetError(message) from error
        raise NuGetError("NuGet request failed after retries: " + url)

    def _should_retry_http(self, error: HTTPError, attempt: int) -> bool:
        """Return whether an HTTP response is temporary and retryable."""
        return (
            error.code in RETRYABLE_HTTP_CODES
            and attempt < HTTP_RETRY_LIMIT
        )

    def _wait_before_retry(self, attempt: int) -> None:
        """Wait briefly before repeating a failed HTTP request."""
        delay = RETRY_DELAY_SECONDS * (attempt + RETRY_ATTEMPT_OFFSET)
        time.sleep(delay)

    def _http_error_message(self, error: HTTPError, url: str) -> str:
        """Build a readable message for a permanent HTTP failure."""
        if error.code == HTTP_NOT_FOUND:
            return "package or NuGet resource was not found: " + url
        return f"NuGet returned HTTP {error.code}: {url}"


def normalize_version(version: str) -> str:
    """Normalize common NuGet version forms for flat-container URLs."""
    value = version.strip().lower().split("+", 1)[0]
    core, separator, prerelease = value.partition("-")
    parts = core.split(".")
    while len(parts) < VERSION_COMPONENTS_MINIMUM:
        parts.append("0")
    extra_component = VERSION_COMPONENTS_MINIMUM + 1
    if len(parts) == extra_component and parts[-1] == "0":
        parts.pop()
    normalized = ".".join(parts)
    if separator:
        normalized += "-" + prerelease
    return normalized


def select_version(versions: list[str], version_range: str) -> str:
    """Apply NuGet's lowest-applicable and floating-version rules."""
    bounds = _parse_version_range(version_range)
    matching = [item for item in versions if _matches_range(item, bounds)]
    matching = _stable_versions(matching, version_range)
    if not matching:
        message = "no published stable version matches range: "
        raise NuGetError(message + version_range)
    if "*" in version_range:
        return max(matching, key=_version_key)
    return min(matching, key=_version_key)


def _stable_versions(versions: list[str], version_range: str) -> list[str]:
    """Exclude prereleases unless the requested range names one."""
    if "-" in version_range:
        return versions
    return [version for version in versions if "-" not in version]


def _parse_version_range(value: str) -> tuple:
    """Parse common NuGet exact, minimum, and interval range forms."""
    text = value.strip()
    if text in {"", "*"}:
        return (None, True, None, True, "")
    if "*" in text:
        return (None, True, None, True, text.split("*", 1)[0])
    if text.startswith(("[", "(")) and text.endswith(("]", ")")):
        return _parse_interval(text)
    return (text, True, None, True, "")


def _parse_interval(value: str) -> tuple:
    """Convert a bracketed NuGet interval into lower and upper bounds."""
    content = value[1:-1].strip()
    parts = content.split(",", 1)
    if len(parts) == SINGLE_RANGE_PART_COUNT:
        if value[0] != "[" or value[-1] != "]":
            raise NuGetError("invalid exact NuGet version range: " + value)
        if not content:
            return (None, True, None, True, "")
        if "*" in content:
            return (None, True, None, True, content.split("*", 1)[0])
        return (content, True, content, True, "")
    lower = parts[0].strip() or None
    upper = parts[1].strip() or None
    return (lower, value[0] == "[", upper, value[-1] == "]", "")


def _matches_range(version: str, bounds: tuple) -> bool:
    """Check one published version against parsed range boundaries."""
    lower, lower_inclusive, upper, upper_inclusive, prefix = bounds
    if prefix:
        return version.lower().startswith(prefix.lower())
    if lower is not None:
        comparison = _compare_versions(version, lower)
        below_lower = comparison < COMPARISON_EQUAL
        excluded_lower = (
            comparison == COMPARISON_EQUAL and not lower_inclusive
        )
        if below_lower or excluded_lower:
            return False
    if upper is not None:
        comparison = _compare_versions(version, upper)
        above_upper = comparison > COMPARISON_EQUAL
        excluded_upper = (
            comparison == COMPARISON_EQUAL and not upper_inclusive
        )
        if above_upper or excluded_upper:
            return False
    return True


def _compare_versions(left: str, right: str) -> int:
    """Compare two NuGet versions using their numeric and prerelease parts."""
    left_key = _version_key(left)
    right_key = _version_key(right)
    return (left_key > right_key) - (left_key < right_key)


def _version_key(value: str) -> tuple:
    """Build a sortable key for common NuGet semantic versions."""
    normalized = value.lower().split("+", 1)[0]
    core, separator, prerelease = normalized.partition("-")
    numbers = [int(part) for part in core.split(".") if part.isdigit()]
    numbers.extend([0] * max(0, 4 - len(numbers)))
    pre_key = _prerelease_key(prerelease) if separator else ()
    return (tuple(numbers), not bool(separator), pre_key)


def _prerelease_key(value: str) -> tuple:
    """Create comparable identifiers for a prerelease suffix."""
    result = []
    for item in value.split("."):
        if item.isdigit():
            result.append((0, int(item)))
        else:
            result.append((1, item))
    return tuple(result)


def parse_manifest(manifest_data: bytes) -> list[Dependency]:
    """Parse direct dependencies and preserve their framework groups."""
    try:
        root = element_tree.fromstring(manifest_data)
    except element_tree.ParseError as error:
        raise NuGetError("package manifest is not valid XML") from error
    metadata = _find_child(root, "metadata")
    dependencies = _find_child(metadata, "dependencies")
    if dependencies is None:
        return []
    result = []
    for node in dependencies:
        node_name = _local_name(node.tag)
        if node_name == "dependency":
            result.append(_make_dependency(node, "(any)"))
        elif node_name == "group":
            framework = node.attrib.get("targetFramework", "(any)")
            for child in node:
                if _local_name(child.tag) == "dependency":
                    result.append(_make_dependency(child, framework))
    return _unique_dependencies(result)


def _find_child(
    parent: element_tree.Element | None, name: str
) -> element_tree.Element | None:
    """Find a direct child by its XML local name."""
    if parent is None:
        return None
    for child in parent:
        if _local_name(child.tag) == name:
            return child
    return None


def _local_name(tag: str) -> str:
    """Remove an optional XML namespace from a tag name."""
    return tag.rsplit("}", 1)[-1]


def _make_dependency(node: element_tree.Element, framework: str) -> Dependency:
    """Convert one nuspec dependency element to a model object."""
    package_id = node.attrib.get("id", "").strip()
    if not package_id:
        raise NuGetError("nuspec contains a dependency without an id")
    version_range = node.attrib.get("version", "*").strip() or "*"
    return Dependency(package_id, version_range, framework)


def _unique_dependencies(
    dependencies: list[Dependency],
) -> list[Dependency]:
    """Remove duplicate entries without changing their original order."""
    unique = []
    seen = set()
    for dependency in dependencies:
        key = (
            dependency.package_id.lower(),
            dependency.version_range,
            dependency.target_framework.lower(),
        )
        if key not in seen:
            seen.add(key)
            unique.append(dependency)
    return unique


def format_dependencies(
    dependencies: list[Dependency],
) -> str:
    """Format direct dependencies for readable terminal output."""
    if not dependencies:
        return "No direct dependencies declared."
    lines = ["Direct dependencies:"]
    for dependency in dependencies:
        lines.append(
            f"- {dependency.package_id} "
            f"{dependency.version_range} "
            f"[framework: {dependency.target_framework}]"
        )
    return "\n".join(lines)
