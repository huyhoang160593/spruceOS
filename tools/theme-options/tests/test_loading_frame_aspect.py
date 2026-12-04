"""Loading-frame scaling: config-driven prefixes and aspect-preserving size."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "App" / "PyUI" / "main-ui"))

from themes.default_theme_patcher import DefaultThemePatcher, ThemeScalePlan  # noqa: E402
from themes.theme_config_path import config_path  # noqa: E402


class ConfigPathTests(unittest.TestCase):
    def test_resolution_specific_config_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config.json").write_text("{}")
            Path(tmp, "config_720x720.json").write_text("{}")
            path, specific = config_path(tmp, 720, 720)
            self.assertTrue(specific)
            self.assertEqual(Path(path).name, "config_720x720.json")

    def test_falls_back_to_base_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config.json").write_text("{}")
            path, specific = config_path(tmp, 720, 720)
            self.assertFalse(specific)
            self.assertEqual(Path(path).name, "config.json")


class PrefixTests(unittest.TestCase):
    def test_declared_prefixes_replace_the_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config.json").write_text(json.dumps({
                "loadingScreens": {
                    "loadingPrefix": "top",
                    "screens": {
                        "otaDownload": {"loadingPrefix": "ota"},
                        "optimizeArt": {"loadingPrefix": "art"},
                    },
                }
            }))
            self.assertEqual(
                DefaultThemePatcher.loading_frame_prefixes(tmp, 720, 720),
                ("art", "ota", "top"),
            )

    def test_resolution_config_overrides_base_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config.json").write_text(json.dumps({
                "loadingScreens": {"loadingPrefix": "base"}}))
            Path(tmp, "config_720x720.json").write_text(json.dumps({
                "loadingScreens": {"loadingPrefix": "hd"}}))
            self.assertEqual(
                DefaultThemePatcher.loading_frame_prefixes(tmp, 720, 720),
                ("hd",),
            )

    def test_missing_or_broken_config_keeps_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                DefaultThemePatcher.loading_frame_prefixes(tmp, 720, 720),
                ("app_loading",),
            )
            Path(tmp, "config.json").write_text("{not json")
            self.assertEqual(
                DefaultThemePatcher.loading_frame_prefixes(tmp, 720, 720),
                ("app_loading",),
            )

    def test_frame_name_matching(self):
        prefixes = ("app_loading", "ota")
        self.assertTrue(DefaultThemePatcher.is_loading_frame("app_loading_04.png", prefixes))
        self.assertTrue(DefaultThemePatcher.is_loading_frame("ota_01.png", prefixes))
        self.assertFalse(DefaultThemePatcher.is_loading_frame("app_loading_bg.png", prefixes))
        self.assertFalse(DefaultThemePatcher.is_loading_frame("app_loading_04.qoi", prefixes))
        self.assertFalse(DefaultThemePatcher.is_loading_frame("banner.png", prefixes))


class DimensionTests(unittest.TestCase):
    def _dimensions(self, filename, width, height, dims=(100, 480), scale=1.0):
        plan = ThemeScalePlan(scale, 640, 480, width, height, ("app_loading",))
        return DefaultThemePatcher.scaled_dimensions(
            dims[0], dims[1], filename, plan)

    def test_frame_fills_height_and_keeps_ratio_on_square_screen(self):
        self.assertEqual(self._dimensions("app_loading_04.png", 720, 720), (150, 720, False))

    def test_frame_matches_existing_16x9_asset(self):
        self.assertEqual(self._dimensions("app_loading_04.png", 1280, 720), (150, 720, False))

    def test_frame_on_portrait_screen(self):
        self.assertEqual(self._dimensions("app_loading_04.png", 480, 800), (166, 800, False))

    def test_background_keeps_old_fullscreen_rule(self):
        self.assertEqual(
            self._dimensions("app_loading_bg.png", 720, 720, dims=(640, 480)),
            (720, 720, False),
        )

    def test_other_full_height_images_keep_old_rule(self):
        self.assertEqual(
            self._dimensions("side_banner.png", 720, 720, scale=1.125),
            (112, 720, False),
        )


if __name__ == "__main__":
    unittest.main()
