"""Read direct dependency metadata from a NuGet V3 package source."""

from dataclasses import dataclass
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen
import xml.etree.ElementTree as element_tree


HTTP_TIMEOUT = 20
USER_AGENT = "DepGraph18/0.2 (Python standard library)"
PACKAGE_BASE_TYPE = "PackageBaseAddress/3.0.0"
HTTP_NOT_FOUND = 404
VERSION_COMPONENTS_MINIMUM = 3
VERSION_COMPONENTS_NORMALIZED = 4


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

    def get_direct_dependencies(
        self,
        package_id: str,
        version: str,
    ) -> list[Dependency]:
        """Return direct dependencies for one exact package version."""
        service_index = self._get_service_index()
        base_url = self._find_package_base(service_index)
        manifest_url = self._build_manifest_url(
            base_url, package_id, version
        )
        manifest_data = self._download(manifest_url)
        return parse_manifest(manifest_data)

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
        """Download a resource and convert network failures to NuGetError."""
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=HTTP_TIMEOUT) as response:
                return response.read()
        except HTTPError as error:
            if error.code == HTTP_NOT_FOUND:
                message = "package or NuGet resource was not found: " + url
            else:
                message = f"NuGet returned HTTP {error.code}: {url}"
            raise NuGetError(message) from error
        except (URLError, TimeoutError, OSError) as error:
            message = "cannot access NuGet resource: " + str(error)
            raise NuGetError(message) from error


def normalize_version(version: str) -> str:
    """Normalize common NuGet version forms for flat-container URLs."""
    value = version.strip().lower().split("+", 1)[0]
    core, separator, prerelease = value.partition("-")
    parts = core.split(".")
    while len(parts) < VERSION_COMPONENTS_MINIMUM:
        parts.append("0")
    if len(parts) == VERSION_COMPONENTS_NORMALIZED and parts[-1] == "0":
        parts.pop()
    normalized = ".".join(parts)
    if separator:
        normalized += "-" + prerelease
    return normalized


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
