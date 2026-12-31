from __future__ import annotations

import sys
import unittest
from unittest.mock import patch

from sudo_request.lib.platform import UnsupportedPlatformError, _DARWIN, _LINUX, detect_platform_name, platform_paths, reset_platform_cache_for_tests


class PlatformTests(unittest.TestCase):
    def tearDown(self) -> None:
        reset_platform_cache_for_tests()

    def test_detect_platform_name_on_current_host(self) -> None:
        name = detect_platform_name()
        self.assertIn(name, {"darwin", "linux"})

    def test_platform_paths_matches_detected_name(self) -> None:
        name = detect_platform_name()
        paths = platform_paths()
        self.assertEqual(paths.name, name)
        if name == "darwin":
            self.assertIs(paths, _DARWIN)
        else:
            self.assertIs(paths, _LINUX)

    def test_unsupported_platform_raises(self) -> None:
        with patch.object(sys, "platform", "freebsd13"):
            with self.assertRaises(UnsupportedPlatformError):
                detect_platform_name()