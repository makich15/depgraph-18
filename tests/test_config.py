"""Unit tests for command-line configuration validation."""

from pathlib import Path
import tempfile
import unittest

from depgraph.config import (
    ConfigError,
    format_settings,
    make_settings,
    parse_bool,
    validate_depth,
    validate_filter,
    validate_package,
    validate_repo,
    validate_version,
)


def valid_settings(**changes):
    """Return a valid raw settings dictionary with selected overrides."""
    values = {
        "package": "Newtonsoft.Json",
        "repo": "https://api.nuget.org/v3/index.json",
        "test_mode": "false",
        "version": "13.0.3",
        "max_depth": 0,
        "filter_text": "",
    }
    values.update(changes)
    return make_settings(**values)


class TestBooleanParsing(unittest.TestCase):
    """Check accepted and rejected test-mode values."""

    def test_true_values(self):
        """Recognized true strings produce True."""
        for value in ("true", "1", "on", "YES"):
            self.assertTrue(parse_bool(value))

    def test_false_values(self):
        """Recognized false strings produce False."""
        for value in ("false", "0", "off", "NO"):
            self.assertFalse(parse_bool(value))

    def test_invalid_value(self):
        """Unknown boolean strings are rejected."""
        with self.assertRaises(ConfigError):
            parse_bool("sometimes")


class TestFieldValidation(unittest.TestCase):
    """Check validation of every configurable field."""

    def test_package(self):
        """Package identifiers must use a supported NuGet ID form."""
        self.assertEqual(validate_package(" Demo.Core "), "Demo.Core")
        with self.assertRaises(ConfigError):
            validate_package("  ")

    def test_repository_url(self):
        """Real mode requires an HTTP or HTTPS repository URL."""
        self.assertTrue(validate_repo("https://example.test/v3", False))
        with self.assertRaises(ConfigError):
            validate_repo("not-a-url", False)

    def test_test_repository_file(self):
        """Test mode requires an existing regular file."""
        with tempfile.TemporaryDirectory() as folder:
            file_path = Path(folder) / "graph.txt"
            file_path.write_text("A: B\n", encoding="utf-8")
            self.assertEqual(
                validate_repo(str(file_path), True), str(file_path)
            )
            with self.assertRaises(ConfigError):
                validate_repo(str(file_path) + ".missing", True)

    def test_version(self):
        """A version is optional but must have a valid basic format."""
        self.assertIsNone(validate_version(""))
        self.assertEqual(validate_version("1.2.3-beta"), "1.2.3-beta")
        with self.assertRaises(ConfigError):
            validate_version("latest please")

    def test_depth(self):
        """Depth must be zero or a positive integer."""
        self.assertEqual(validate_depth(0), 0)
        self.assertEqual(validate_depth(4), 4)
        with self.assertRaises(ConfigError):
            validate_depth(-1)

    def test_filter(self):
        """Empty filters normalize to None and line breaks are rejected."""
        self.assertIsNone(validate_filter("  "))
        self.assertEqual(validate_filter("Test"), "Test")
        with self.assertRaises(ConfigError):
            validate_filter("bad\nfilter")


class TestSettings(unittest.TestCase):
    """Check integration of validation and key-value output."""

    def test_valid_configuration(self):
        """Valid values produce a settings object."""
        settings = valid_settings()
        self.assertEqual(settings.package, "Newtonsoft.Json")
        self.assertFalse(settings.test_mode)

    def test_settings_output(self):
        """All six settings are printed in key-value form."""
        output = format_settings(valid_settings())
        self.assertIn("package=Newtonsoft.Json", output)
        self.assertIn("test_mode=false", output)
        self.assertIn("max_depth=0", output)
        self.assertIn("filter=(none)", output)


if __name__ == "__main__":
    unittest.main()
