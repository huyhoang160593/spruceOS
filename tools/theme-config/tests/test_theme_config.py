import ast
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

# tools/theme-config/tests -> repo root, then PyUI's main-ui folder (where the device code lives)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
MAIN_UI = os.path.join(REPO_ROOT, "App", "PyUI", "main-ui")
if MAIN_UI not in sys.path:
    sys.path.insert(0, MAIN_UI)

from themes import theme_config as tc  # noqa: E402


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=4)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class TmpDirTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.theme = os.path.join(self.tmp, "Example")
        os.makedirs(self.theme)


class DeviceTestCase(TmpDirTestCase):
    """Theme's own logger is uninitialised off-device, so give the class a quiet one."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch("themes.theme.PyUiLogger")
        self.logger = patcher.start()
        self.addCleanup(patcher.stop)


class NamingTests(unittest.TestCase):
    """Theme options patches config*.json and deletes config_WxH.json; settings must match neither."""

    def test_settings_file_is_outside_both_patterns(self):
        name = tc.settings_name(1024, 768)
        self.assertEqual(name, "settings_1024x768.json")
        self.assertFalse(name.startswith("config"))
        self.assertIsNone(re.match(r"^config_(\d+x\d+)\.json$", name))

    def test_base_file_is_the_resolution_specific_one(self):
        self.assertEqual(tc.base_name(480, 800), "config_480x800.json")
        self.assertIsNotNone(re.match(r"^config_(\d+x\d+)\.json$", tc.base_name(480, 800)))

    def test_meta_and_prev_suffixes_keep_the_json_extension(self):
        base = tc.base_name(640, 480)
        self.assertEqual(os.path.basename(tc.meta_path(base)), "config_640x480.json.meta")
        self.assertEqual(os.path.basename(tc.prev_path(base)), "config_640x480.json.prev")


class JsonFileTests(TmpDirTestCase):
    def test_round_trip_keeps_content(self):
        path = os.path.join(self.tmp, "a.json")
        tc.write_json(path, {"name": "Thème", "list": [1, 2]})
        self.assertEqual(read(path), {"name": "Thème", "list": [1, 2]})

    def test_write_is_atomic_and_leaves_no_temp_file(self):
        path = os.path.join(self.tmp, "a.json")
        write(path, {"keep": True})
        with self.assertRaises(TypeError):
            tc.write_json(path, {"bad": object()})
        self.assertEqual(read(path), {"keep": True})
        self.assertFalse(os.path.exists(path + ".tmp"))

    def test_missing_file_raises_for_the_caller_to_handle(self):
        with self.assertRaises(OSError):
            tc.read_json(os.path.join(self.tmp, "missing.json"))


class MergeAndDiffTests(unittest.TestCase):
    def test_merge_goes_deep_and_lists_are_atomic(self):
        base = {"a": {"x": 1, "y": 2}, "list": [1, 2], "keep": 3}
        tc.merge_into(base, {"a": {"y": 20, "z": 30}, "list": [9]})
        self.assertEqual(base, {"a": {"x": 1, "y": 20, "z": 30}, "list": [9], "keep": 3})

    def test_merge_does_not_alias_the_override(self):
        override = {"a": {"b": 1}}
        base = {}
        tc.merge_into(base, override)
        override["a"]["b"] = 2
        self.assertEqual(base, {"a": {"b": 1}})

    def test_diff_keeps_only_changed_leaves(self):
        base = {"a": {"x": 1, "y": 2}, "b": [1], "c": 3}
        data = {"a": {"x": 1, "y": 9}, "b": [1], "c": 4, "new": 5}
        self.assertEqual(tc.deep_diff(data, base), {"a": {"y": 9}, "c": 4, "new": 5})

    def test_diff_of_equal_data_is_empty(self):
        data = {"a": {"b": [1, {"c": 2}]}}
        self.assertEqual(tc.deep_diff(data, data), {})

    def test_diff_ignores_keys_removed_from_data(self):
        self.assertEqual(tc.deep_diff({"a": 1}, {"a": 1, "gone": True}), {})

    def test_add_missing_only_adds(self):
        target = {"a": {"x": 1}, "list": [1]}
        added = tc.add_missing(target, {"a": {"x": 9, "y": 2}, "list": [9], "b": {"c": 3}})
        self.assertTrue(added)
        self.assertEqual(target, {"a": {"x": 1, "y": 2}, "list": [1], "b": {"c": 3}})
        self.assertFalse(tc.add_missing(target, {"a": {"x": 1, "y": 2}}))


class PathTests(unittest.TestCase):
    def test_get_set_and_delete(self):
        data = {"a": {"b": 1}}
        self.assertEqual(tc.get_path(data, ("a", "b")), 1)
        self.assertIs(tc.get_path(data, ("a", "missing")), tc._MISSING)
        tc.set_path(data, ("a", "c", "d"), 2)
        self.assertEqual(data, {"a": {"b": 1, "c": {"d": 2}}})
        tc.delete_path(data, ("a", "b"))
        self.assertEqual(data, {"a": {"c": {"d": 2}}})
        tc.delete_path(data, ("nope", "x"))

    def test_leaves_walk_scalars_and_lists(self):
        self.assertEqual(sorted(tc.iter_leaves({"a": {"b": 1}, "c": [1]})),
                         [("a", "b"), ("c",)])

    def test_leaves_skip_an_empty_dict(self):
        self.assertEqual(list(tc.iter_leaves({"a": {}})), [])


class ScalingTests(unittest.TestCase):
    CONFIG = {
        "grid1x4": 10, "FontSize": 12, "fooSize": 9, "bar_size": 7,
        "mainMenuColCount": 4, "gameSelectRowCount": 3, "recentsEnabled": False,
        "name": "X", "grid": {"color": "#112233", "selSize": 8},
        "screensaver": {"widgets": [{"x": 5, "size": 3}]},
    }

    def test_factors_match_the_patcher_math(self):
        self.assertEqual(tc.scaling_factors(640, 480, 1024, 768), (1.6, 1.0, 1.0, False))
        scale, width_multiplier, height_multiplier, reset = tc.scaling_factors(640, 480, 1280, 720)
        self.assertAlmostEqual(scale, 1.5)
        self.assertAlmostEqual(width_multiplier, 4 / 3)
        self.assertEqual(height_multiplier, 1.0)
        self.assertTrue(reset)
        self.assertFalse(tc.scaling_factors(640, 480, 752, 560)[3])

    def test_scales_the_same_keys_with_the_same_rounding(self):
        # Values recorded from the patcher the device shipped before this module existed.
        self.assertEqual(tc.scale_config(self.CONFIG, 640, 480, 1024, 768), {
            "grid1x4": 16, "FontSize": 19, "fooSize": 14, "bar_size": 11,
            "mainMenuColCount": 4, "gameSelectRowCount": 3, "recentsEnabled": False,
            "name": "X", "grid": {"color": "#112233", "selSize": 12},
            "screensaver": {"widgets": [{"x": 5, "size": 3}]},
        })

    def test_width_multiplier_widens_the_main_menu(self):
        scaled = tc.scale_config(self.CONFIG, 640, 480, 1280, 720)
        self.assertEqual(scaled["mainMenuColCount"], 5)
        self.assertTrue(scaled["recentsEnabled"])

    def test_screensaver_block_is_copied_verbatim(self):
        scaled = tc.scale_config(self.CONFIG, 640, 480, 1024, 768)
        self.assertEqual(scaled["screensaver"], self.CONFIG["screensaver"])

    def test_non_numbers_pass_through_untouched(self):
        self.assertEqual(tc.scale_if_number("12", 2.0), "12")
        self.assertEqual(tc.scale_values(["a", 2], 2.0, 1.0, 1.0, False), ["a", 2])


class MetaTests(TmpDirTestCase):
    def setUp(self):
        super().setUp()
        self.source = os.path.join(self.theme, "config.json")
        self.base = tc.base_path(self.theme, 800, 600)
        write(self.source, {"a": 1})
        write(self.base, {"a": 2})

    def test_mark_and_match(self):
        self.assertFalse(tc.is_generated(self.base))
        tc.mark_generated(self.base, self.source, 640, 480)
        self.assertTrue(tc.is_generated(self.base))
        self.assertTrue(tc.source_matches(self.base, self.source))
        self.assertEqual(tc.read_meta(self.base)["sourceWidth"], 640)

    def test_changed_source_does_not_match(self):
        tc.mark_generated(self.base, self.source, 640, 480)
        write(self.source, {"a": 2})
        self.assertFalse(tc.source_matches(self.base, self.source))

    def test_missing_or_broken_meta_is_no_meta(self):
        self.assertIsNone(tc.read_meta(self.base))
        with open(tc.meta_path(self.base), "w") as fh:
            fh.write("{not json")
        self.assertIsNone(tc.read_meta(self.base))
        self.assertFalse(tc.source_matches(self.base, self.source))

    def test_clear_generated(self):
        tc.mark_generated(self.base, self.source, 640, 480)
        tc.clear_generated(self.base)
        self.assertFalse(tc.is_generated(self.base))
        tc.clear_generated(self.base)  # already gone: no error

    def test_cleanup_prev_keeps_the_shared_source_copy_for_other_sizes(self):
        source_prev = tc.prev_path(os.path.join(self.theme, "config.json"))
        write(source_prev, {})
        write(tc.prev_path(tc.base_path(self.theme, 800, 600)), {})
        write(tc.prev_path(tc.base_path(self.theme, 1024, 768)), {})

        tc.cleanup_prev(self.theme, 800, 600)

        self.assertFalse(os.path.exists(tc.prev_path(tc.base_path(self.theme, 800, 600))))
        self.assertTrue(os.path.exists(source_prev))

        tc.cleanup_prev(self.theme, 1024, 768)
        self.assertFalse(os.path.exists(source_prev))


class UserOverridesTests(unittest.TestCase):
    def test_keeps_only_values_a_menu_can_write(self):
        legacy = {"listFontSize": 30, "name": "Old theme", "grid": {"color": "#000000"}}
        fresh = {"listFontSize": 24, "name": "New theme", "grid": {"color": "#FFFFFF"}}
        self.assertEqual(tc.user_overrides(legacy, fresh), {"listFontSize": 30})

    def test_equal_values_are_not_overrides(self):
        self.assertEqual(tc.user_overrides({"listFontSize": 24}, {"listFontSize": 24}), {})

    def test_screensaver_subtree_is_kept_where_it_differs(self):
        legacy = {"screensaver": {"showClock": False, "blur": 0}}
        fresh = {"screensaver": {"showClock": True, "blur": 0, "newOption": 1}}
        self.assertEqual(tc.user_overrides(legacy, fresh), {"screensaver": {"showClock": False}})

    def test_dict_written_key_keeps_only_the_changed_leaf(self):
        legacy = {"hint": {"size": 30, "color": "#000000", "font": "old.ttf"}}
        fresh = {"hint": {"size": 22, "color": "#000000", "font": "old.ttf"}}
        self.assertEqual(tc.user_overrides(legacy, fresh), {"hint": {"size": 30}})

    def test_nested_unknown_key_is_not_kept(self):
        legacy = {"unknown": {"value": 1}}
        self.assertEqual(tc.user_overrides(legacy, {"unknown": {"value": 2}}), {})

    def test_apply_overrides_to_base_points_at_the_theme_value(self):
        base = {"listFontSize": 30, "screensaver": {"blur": 0}}
        fresh = {"listFontSize": 24, "screensaver": {"blur": 0, "showClock": True}}
        tc.apply_overrides_to_base(base, fresh, {"listFontSize": 30, "screensaver": {"blur": 0}})
        self.assertEqual(base, {"listFontSize": 24, "screensaver": {"blur": 0}})


class WritableKeyListTests(unittest.TestCase):
    """The migration list has to follow the settings menus, so guard it against drift."""

    def test_every_key_a_setter_writes_is_migrated(self):
        path = os.path.join(MAIN_UI, "themes", "theme.py")
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        written = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("set_"):
                for sub in ast.walk(node):
                    if (isinstance(sub, ast.Subscript)
                            and isinstance(sub.value, ast.Attribute)
                            and sub.value.attr == "_data"
                            and isinstance(sub.slice, ast.Constant)
                            and isinstance(sub.slice.value, str)):
                        written.add(sub.slice.value)
        self.assertTrue(written)
        self.assertEqual(written - tc.WRITABLE_KEYS, set())

    def test_screensaver_settings_menu_is_covered(self):
        self.assertIn("screensaver", tc.WRITABLE_PREFIXES)


class ThemeSettingsTests(DeviceTestCase):
    """Load base + user overrides, save back only the diff."""

    def setUp(self):
        super().setUp()
        from themes.theme import Theme
        self.Theme = Theme
        self.saved = (Theme._data, Theme._base_data, Theme._path, Theme._loaded_file_path)
        Theme._data = {}
        Theme._base_data = {}
        Theme._path = ""
        Theme._loaded_file_path = ""
        self.addCleanup(self.restore)

        self.source = os.path.join(self.theme, "config.json")
        self.base = tc.base_path(self.theme, 800, 600)
        self.settings = tc.settings_path(self.theme, 800, 600)
        write(self.source, {"name": "Example", "listFontSize": 24, "showClock": True})
        write(self.base, {"name": "Example", "listFontSize": 24, "showClock": True})
        self.display = types.SimpleNamespace(Display=mock.MagicMock())
        patcher = mock.patch.dict(sys.modules, {"display.display": self.display})
        patcher.start()
        self.addCleanup(patcher.stop)

    def restore(self):
        (self.Theme._data, self.Theme._base_data, self.Theme._path,
         self.Theme._loaded_file_path) = self.saved

    def load(self):
        with mock.patch("themes.theme.Device") as dev:
            dev.get_device.return_value.screen_width.return_value = 800
            dev.get_device.return_value.screen_height.return_value = 600
            self.Theme.set_theme_path(self.theme, 800, 600, setup_audio=False)
        return self.Theme._data

    def test_settings_are_merged_over_the_base(self):
        write(self.settings, {"listFontSize": 30})
        self.assertEqual(self.load()["listFontSize"], 30)
        self.assertEqual(self.Theme._base_data["listFontSize"], 24)

    def test_save_writes_only_the_diff(self):
        self.load()
        self.Theme._data["listFontSize"] = 30
        self.Theme.save_changes()
        self.assertEqual(read(self.settings), {"listFontSize": 30})
        self.assertEqual(read(self.base)["listFontSize"], 24)

    def test_setting_a_value_back_removes_the_override(self):
        write(self.settings, {"listFontSize": 30, "showClock": False})
        self.load()
        self.Theme._data["listFontSize"] = 24
        self.Theme.save_changes()
        self.assertEqual(read(self.settings), {"showClock": False})

    def test_broken_settings_file_keeps_the_theme(self):
        with open(self.settings, "w") as fh:
            fh.write("{broken")
        data = self.load()
        self.logger.get_logger.return_value.exception.assert_called_once()
        self.assertEqual(data["listFontSize"], 24)

    def test_settings_that_are_not_an_object_are_ignored(self):
        write(self.settings, [1, 2])
        data = self.load()
        self.logger.get_logger.return_value.warning.assert_called_once()
        self.assertEqual(data["listFontSize"], 24)

    def test_theme_defaults_are_not_written_into_the_base(self):
        self.load()
        self.Theme.save_changes()
        self.assertEqual(read(self.settings), {})
        self.assertEqual(read(self.base), {"name": "Example", "listFontSize": 24, "showClock": True})


class MigrationTests(DeviceTestCase):
    def setUp(self):
        super().setUp()
        from themes.theme import Theme
        self.Theme = Theme
        self.saved = (Theme._data, Theme._base_data)
        self.addCleanup(self.restore)
        self.base = tc.base_path(self.theme, 800, 600)
        self.settings = tc.settings_path(self.theme, 800, 600)
        self.legacy = {"name": "Example", "listFontSize": 30, "grid": {"color": "#000000"},
                       "themedLoadingScreens": "Theme Default"}
        write(self.base, self.legacy)
        Theme._data = json.loads(json.dumps(self.legacy))
        Theme._base_data = json.loads(json.dumps(self.legacy))

    def restore(self):
        self.Theme._data, self.Theme._base_data = self.saved

    def fresh(self):
        return {"name": "Example", "listFontSize": 24, "grid": {"color": "#FFFFFF"},
                "themedLoadingScreens": "Off"}

    def test_keeps_only_menu_written_values(self):
        with mock.patch.object(self.Theme, "_fresh_config", return_value=self.fresh()):
            self.Theme._migrate_settings(self.theme, 800, 600)
        self.assertEqual(read(self.settings), {"listFontSize": 30, "themedLoadingScreens": "Theme Default"})

    def test_base_points_at_the_theme_value_so_the_next_save_keeps_the_override(self):
        with mock.patch.object(self.Theme, "_fresh_config", return_value=self.fresh()):
            self.Theme._migrate_settings(self.theme, 800, 600)
        self.assertEqual(self.Theme._base_data["listFontSize"], 24)
        self.assertEqual(self.Theme._data["listFontSize"], 30)
        self.assertEqual(tc.deep_diff(self.Theme._data, self.Theme._base_data)["listFontSize"], 30)

    def test_no_fresh_config_means_no_migration(self):
        with mock.patch.object(self.Theme, "_fresh_config", return_value=None):
            self.Theme._migrate_settings(self.theme, 800, 600)
        self.assertFalse(os.path.exists(self.settings))

    def test_settings_file_is_the_marker(self):
        write(self.settings, {"listFontSize": 29})
        with mock.patch.object(self.Theme, "_fresh_config") as fresh:
            self.Theme._migrate_settings(self.theme, 800, 600)
        fresh.assert_not_called()
        self.assertEqual(read(self.settings), {"listFontSize": 29})

    def test_prev_copies_give_the_exact_overrides(self):
        source = os.path.join(self.theme, "config.json")
        write(source, {"name": "Example", "listFontSize": 24, "grid": {"color": "#FFFFFF"}})
        tc.write_json(tc.prev_path(self.base), {"name": "Example", "listFontSize": 33,
                                                "grid": {"color": "#FFFFFF"},
                                                "showBottomBar": True})
        tc.write_json(tc.prev_path(source), {"name": "Example", "listFontSize": 24,
                                             "grid": {"color": "#FFFFFF"}})
        tc.write_json(tc.prev_path(tc.meta_path(self.base)), {
            "version": tc.META_VERSION,
            "sourceSha256": tc.source_hash(tc.prev_path(source)),
            "sourceWidth": 640, "sourceHeight": 480,
        })
        self.Theme._migrate_settings(self.theme, 800, 600)
        self.assertEqual(read(self.settings), {"listFontSize": 33})
        self.assertFalse(os.path.exists(tc.prev_path(self.base)))
        self.assertFalse(os.path.exists(tc.prev_path(source)))

    def test_prev_without_a_matching_meta_falls_back_to_menu_written_keys(self):
        source = os.path.join(self.theme, "config.json")
        write(source, {"name": "Example", "listFontSize": 24})
        tc.write_json(tc.prev_path(self.base), {"name": "Example", "listFontSize": 30,
                                                "grid": {"color": "#000000"}})
        tc.write_json(tc.prev_path(source), {"name": "Example", "listFontSize": 24})
        with mock.patch.object(self.Theme, "_fresh_config", return_value=self.fresh()):
            self.Theme._migrate_settings(self.theme, 800, 600)
        self.assertEqual(read(self.settings), {"listFontSize": 30})


class RebuildTests(DeviceTestCase):
    def setUp(self):
        super().setUp()
        from themes.theme import Theme
        self.Theme = Theme
        self.saved = (Theme._fresh_config_cache,)
        Theme._fresh_config_cache = {}
        self.addCleanup(self.restore)
        self.source = os.path.join(self.theme, "config.json")
        self.base = tc.base_path(self.theme, 800, 600)
        write(self.source, {"name": "Example", "listFontSize": 24})

    def restore(self):
        self.Theme._fresh_config_cache = self.saved[0]

    def test_rebuild_writes_the_copy_and_its_meta(self):
        fresh = {"name": "Example", "listFontSize": 24, "loadingScreens": {}}
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(fresh, 640, 480)):
            self.assertTrue(self.Theme._rebuild_generated_config(self.theme, 800, 600))
        self.assertEqual(read(self.base), fresh)
        self.assertTrue(tc.source_matches(self.base, self.source))
        write(self.source, {"name": "Example", "changed": True})
        self.assertFalse(tc.source_matches(self.base, self.source))

    def test_rebuild_without_a_source_size_does_nothing(self):
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(None, 0, 0)):
            self.assertFalse(self.Theme._rebuild_generated_config(self.theme, 800, 600))
        self.assertFalse(os.path.exists(self.base))

    def test_failed_write_keeps_the_previous_copy_and_its_meta(self):
        write(self.base, {"name": "Example", "listFontSize": 20})
        tc.mark_generated(self.base, self.source, 640, 480)
        fresh = {"name": "Example", "listFontSize": 24}
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(fresh, 640, 480)), \
                mock.patch.object(tc, "write_json", side_effect=OSError("ENOSPC")):
            self.assertFalse(self.Theme._rebuild_generated_config(self.theme, 800, 600))
        self.assertTrue(tc.is_generated(self.base))
        self.assertEqual(read(self.base), {"name": "Example", "listFontSize": 20})

    def test_failed_mark_drops_the_new_copy_so_it_is_rebuilt(self):
        fresh = {"name": "Example", "listFontSize": 24}
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(fresh, 640, 480)), \
                mock.patch.object(tc, "mark_generated", side_effect=OSError("read-only")):
            self.assertFalse(self.Theme._rebuild_generated_config(self.theme, 800, 600))
        self.assertFalse(os.path.exists(self.base))
        self.assertFalse(tc.is_generated(self.base))


class ConvertWiringTests(DeviceTestCase):
    def setUp(self):
        super().setUp()
        from themes.theme import Theme
        self.Theme = Theme
        self.saved = (Theme._fresh_config_cache, Theme._data, Theme._base_data,
                      Theme._loaded_settings, Theme._loaded_file_path)
        Theme._fresh_config_cache = {}
        Theme._loaded_settings = {}
        Theme._loaded_file_path = ""
        self.addCleanup(self.restore)
        self.source = os.path.join(self.theme, "config.json")
        self.base = tc.base_path(self.theme, 800, 600)
        write(self.source, {"name": "Example", "listFontSize": 24})

    def restore(self):
        (self.Theme._fresh_config_cache, self.Theme._data, self.Theme._base_data,
         self.Theme._loaded_settings, self.Theme._loaded_file_path) = self.saved

    def test_stale_generated_config_is_rebuilt_and_restarts_once(self):
        write(self.source, {"name": "Example", "listFontSize": 20})
        write(self.base, {"name": "Example", "listFontSize": 20})
        tc.mark_generated(self.base, self.source, 640, 480)
        write(self.source, {"name": "Example", "listFontSize": 24})
        fresh = {"name": "Example", "listFontSize": 24}
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(fresh, 640, 480)), \
                mock.patch("themes.theme.Device") as dev:
            self.Theme.convert_theme_if_needed(self.theme, 800, 600)
        dev.get_device.return_value.exit_pyui.assert_called_once()
        self.assertEqual(read(self.base), fresh)

    def test_theme_owned_config_gets_new_keys_without_a_restart(self):
        write(self.base, {"name": "Example", "listFontSize": 20})
        write(tc.settings_path(self.theme, 800, 600), {})
        fresh = {"name": "Example", "listFontSize": 24, "loadingScreens": {}}
        theme_data = {"name": "Example", "listFontSize": 20}
        self.Theme._data = dict(theme_data)
        self.Theme._base_data = dict(theme_data)
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(fresh, 640, 480)), \
                mock.patch("themes.theme.Device") as dev:
            self.Theme.convert_theme_if_needed(self.theme, 800, 600)
        dev.get_device.return_value.exit_pyui.assert_not_called()
        self.assertEqual(self.Theme._data["loadingScreens"], {})
        self.assertEqual(self.Theme._data["listFontSize"], 20)
        self.assertEqual(self.Theme._base_data["loadingScreens"], {})

    def test_theme_owned_config_keeps_existing_overrides_through_a_save(self):
        settings = tc.settings_path(self.theme, 800, 600)
        write(settings, {"listFontSize": 20})
        write(self.base, {"name": "Example", "listFontSize": 20})
        self.Theme._data = {"name": "Example", "listFontSize": 20}
        self.Theme._base_data = {"name": "Example", "listFontSize": 20}
        self.Theme._loaded_settings = {"listFontSize": 20}
        self.Theme._loaded_file_path = settings
        fresh = {"name": "Example", "listFontSize": 38}
        display = types.SimpleNamespace(Display=mock.MagicMock())
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(fresh, 640, 480)), \
                mock.patch("themes.theme.Device"), \
                mock.patch.dict(sys.modules, {"display.display": display}):
            self.Theme.convert_theme_if_needed(self.theme, 800, 600)
            self.Theme.save_changes()
        self.assertEqual(self.Theme._base_data["listFontSize"], 38)
        self.assertEqual(read(settings), {"listFontSize": 20})

    def test_migration_restarts_once_so_the_user_values_show(self):
        settings = tc.settings_path(self.theme, 800, 600)
        write(self.base, {"name": "Example", "listFontSize": 20})
        self.Theme._data = {"name": "Example", "listFontSize": 20}
        self.Theme._base_data = {"name": "Example", "listFontSize": 20}
        fresh = {"name": "Example", "listFontSize": 38}
        with mock.patch.object(self.Theme, "_scaled_source", return_value=(fresh, 640, 480)), \
                mock.patch("themes.theme.Device") as dev:
            self.Theme.convert_theme_if_needed(self.theme, 800, 600)
        dev.get_device.return_value.exit_pyui.assert_called_once()
        self.assertEqual(read(settings), {"listFontSize": 20})

    def test_prev_copies_are_split_even_when_the_copy_is_gone(self):
        settings = tc.settings_path(self.theme, 800, 600)
        tc.write_json(tc.prev_path(self.base), {"name": "Example", "listFontSize": 20})
        tc.write_json(tc.prev_path(self.source), {"name": "Example", "listFontSize": 24})
        self.Theme._data = {"name": "Example", "listFontSize": 20}
        self.Theme._base_data = {"name": "Example", "listFontSize": 20}
        fresh = {"name": "Example", "listFontSize": 38}
        with mock.patch.object(self.Theme, "_fresh_config", return_value=fresh), \
                mock.patch("themes.theme.ThemePatcher.patch_theme", return_value=False), \
                mock.patch("themes.theme.Device") as dev:
            self.Theme.convert_theme_if_needed(self.theme, 800, 600)
        self.assertEqual(read(settings), {"listFontSize": 20})
        dev.get_device.return_value.exit_pyui.assert_called_once()


class ThemeOptionsInteractionTests(DeviceTestCase):
    """A theme options apply deletes PyUI's resized copies; their meta must go with them."""

    def test_meta_is_deleted_with_the_resized_config(self):
        from themes.theme_options import ThemeOptions

        base = tc.base_path(self.theme, 800, 600)
        write(base, {"a": 1})
        tc.mark_generated(base, base, 640, 480)
        os.makedirs(os.path.join(self.theme, "skin_800x600"))
        write(tc.settings_path(self.theme, 800, 600), {"listFontSize": 30})

        removed = ThemeOptions._remove_resized_copies(self.theme, config_replaced=True)

        self.assertEqual(removed, 2)
        self.assertFalse(os.path.exists(base))
        self.assertFalse(os.path.exists(tc.meta_path(base)))
        self.assertTrue(os.path.exists(tc.settings_path(self.theme, 800, 600)))


if __name__ == "__main__":
    unittest.main()
