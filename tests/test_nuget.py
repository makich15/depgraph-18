"""Tests for NuGet V3 metadata retrieval and nuspec parsing."""

from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from depgraph.nuget import (
    Dependency,
    NuGetClient,
    NuGetError,
    format_dependencies,
    normalize_version,
    parse_manifest,
)


SERVICE_INDEX = b'''{
  "resources": [
    {
      "@id": "https://api.example.test/flat/",
      "@type": "PackageBaseAddress/3.0.0"
    }
  ]
}'''

MANIFEST = b'''<?xml version="1.0"?>
<package xmlns="http://schemas.microsoft.com/packaging/2013/05/nuspec.xsd">
  <metadata>
    <id>Demo.Root</id>
    <version>1.2.3</version>
    <dependencies>
      <group targetFramework="net8.0">
        <dependency id="Demo.Core" version="[2.0.0,3.0.0)" />
        <dependency id="Demo.Logging" version="4.1.0" />
      </group>
      <group targetFramework="netstandard2.0">
        <dependency id="Demo.Core" version="[1.0.0,2.0.0)" />
      </group>
    </dependencies>
  </metadata>
</package>'''


class TestManifestParsing(TestCase):
    """Verify extraction of direct dependencies from nuspec XML."""

    def test_grouped_dependencies(self):
        """Framework groups and version ranges are preserved."""
        dependencies = parse_manifest(MANIFEST)
        self.assertEqual(len(dependencies), 3)
        self.assertEqual(dependencies[0].package_id, "Demo.Core")
        self.assertEqual(
            dependencies[0].version_range, "[2.0.0,3.0.0)"
        )
        self.assertEqual(dependencies[0].target_framework, "net8.0")
        self.assertEqual(dependencies[2].target_framework, "netstandard2.0")

    def test_dependencies_without_groups(self):
        """Ungrouped dependencies are marked as any framework."""
        document = b"""<package><metadata><dependencies>
        <dependency id='Demo.Core' version='1.0.0'/>
        </dependencies></metadata></package>"""
        dependencies = parse_manifest(document)
        self.assertEqual(dependencies[0].target_framework, "(any)")

    def test_manifest_without_dependencies(self):
        """A package without dependencies returns an empty list."""
        document = b"<package><metadata><id>Empty</id></metadata></package>"
        self.assertEqual(parse_manifest(document), [])

    def test_invalid_xml(self):
        """Malformed XML produces a clear NuGetError."""
        with self.assertRaises(NuGetError):
            parse_manifest(b"<package>")

    def test_missing_dependency_id(self):
        """A dependency without an ID is rejected."""
        document = b"""<package><metadata><dependencies>
        <dependency version='1.0.0'/>
        </dependencies></metadata></package>"""
        with self.assertRaises(NuGetError):
            parse_manifest(document)

    def test_format_empty_dependencies(self):
        """Empty dependency lists have readable output."""
        self.assertEqual(
            format_dependencies([]), "No direct dependencies declared."
        )


class TestNuGetClient(TestCase):
    """Verify service-index discovery and nuspec download URLs."""

    @patch("depgraph.nuget.urlopen")
    def test_downloads_service_index_and_manifest(self, mocked_urlopen):
        """The client discovers the flat container before fetching nuspec."""
        mocked_urlopen.side_effect = [
            BytesIO(SERVICE_INDEX),
            BytesIO(MANIFEST),
        ]
        client = NuGetClient("https://api.example.test/v3/index.json")
        dependencies = client.get_direct_dependencies("Demo.Root", "1.2.3")
        self.assertEqual(len(dependencies), 3)
        urls = [
            call.args[0].full_url
            for call in mocked_urlopen.call_args_list
        ]
        self.assertEqual(
            urls[1],
            "https://api.example.test/flat/demo.root/1.2.3/demo.root.nuspec",
        )

    @patch("depgraph.nuget.urlopen")
    def test_missing_package_base_address(self, mocked_urlopen):
        """A source without the flat-container resource is rejected."""
        response = BytesIO(b'{"resources": []}')
        mocked_urlopen.return_value = response
        client = NuGetClient("https://api.example.test/index.json")
        with self.assertRaises(NuGetError):
            client.get_direct_dependencies("Demo.Root", "1.2.3")
        self.assertEqual(mocked_urlopen.call_count, 1)

    @patch("depgraph.nuget.urlopen")
    def test_invalid_service_index_json(self, mocked_urlopen):
        """Invalid JSON is reported as a NuGetError."""
        mocked_urlopen.return_value = BytesIO(b"not-json")
        client = NuGetClient("https://api.example.test/index.json")
        with self.assertRaises(NuGetError):
            client.get_direct_dependencies("Demo.Root", "1.2.3")

    def test_version_normalization(self):
        """Version path segments are lowercased and build data is removed."""
        self.assertEqual(normalize_version("1"), "1.0.0")
        self.assertEqual(normalize_version("1.2"), "1.2.0")
        self.assertEqual(
            normalize_version("1.2.3-BETA+meta"), "1.2.3-beta"
        )

    def test_dependency_model(self):
        """Dependency records expose the three required fields."""
        item = Dependency("Demo.Core", "1.0.0", "net8.0")
        self.assertEqual(item.package_id, "Demo.Core")
        self.assertEqual(item.version_range, "1.0.0")
        self.assertEqual(item.target_framework, "net8.0")


if __name__ == "__main__":
    import unittest

    unittest.main()
