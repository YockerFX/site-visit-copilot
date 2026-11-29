"""Unit tests for the zero-Xcode iOS CLI and deterministic pbxproj generator."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar

from tools.ios_cli import (
    build_app_info_plist,
    format_direct_xctest_filter,
    has_matching_ios_runtime,
    parse_simulators,
    pick_simulator,
    resolve_app_bundle_id,
    resolve_app_display_name,
    resolve_engine_mode,
    ui_test_filter,
)
from tools.pbxproj_sync import (
    load_config,
    pbx_quote,
    render_pbxproj,
    sync_project,
    verify_project,
)

IOS_DIR = Path(__file__).resolve().parent.parent


class PbxprojSyncTests(unittest.TestCase):
    def test_pbx_quote_handles_bare_and_special_values(self) -> None:
        self.assertEqual(pbx_quote("SiteVisitApp.swift"), "SiteVisitApp.swift")
        self.assertEqual(pbx_quote("Preview Content"), '"Preview Content"')
        self.assertEqual(pbx_quote("<group>"), '"<group>"')
        self.assertEqual(pbx_quote('"SiteVisit/Preview Content"'), '"\\"SiteVisit/Preview Content\\""')

    def test_sync_is_deterministic_and_verifies_in_temp_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_ios = Path(tmp) / "ios"
            shutil.copytree(IOS_DIR / "SiteVisit", tmp_ios / "SiteVisit")
            shutil.copytree(IOS_DIR / "SiteVisitTests", tmp_ios / "SiteVisitTests")
            shutil.copy2(IOS_DIR / "project.config.json", tmp_ios / "project.config.json")

            ok1, _ = sync_project(tmp_ios, check_only=False)
            self.assertTrue(ok1)
            pbx1 = (tmp_ios / "SiteVisit.xcodeproj/project.pbxproj").read_text(encoding="utf-8")
            scheme1 = (
                tmp_ios / "SiteVisit.xcodeproj/xcshareddata/xcschemes/SiteVisit.xcscheme"
            ).read_text(encoding="utf-8")

            # Second sync produces identical files and passes --check
            ok_check, _ = sync_project(tmp_ios, check_only=True)
            self.assertTrue(ok_check)

            ok2, _ = sync_project(tmp_ios, check_only=False)
            self.assertTrue(ok2)
            pbx2 = (tmp_ios / "SiteVisit.xcodeproj/project.pbxproj").read_text(encoding="utf-8")
            scheme2 = (
                tmp_ios / "SiteVisit.xcodeproj/xcshareddata/xcschemes/SiteVisit.xcscheme"
            ).read_text(encoding="utf-8")
            self.assertEqual(pbx1, pbx2)
            self.assertEqual(scheme1, scheme2)

            self.assertEqual(verify_project(tmp_ios), [])

            # Adding a new Swift file makes --check fail until synced
            new_file = tmp_ios / "SiteVisit/Features/Settings/LocalTestConfig.swift"
            new_file.write_text("import Foundation\nstruct LocalTestConfig {}\n", encoding="utf-8")

            stale_ok, stale_msgs = sync_project(tmp_ios, check_only=True)
            self.assertFalse(stale_ok)
            self.assertTrue(any("out of sync" in m for m in stale_msgs))

            ok3, _ = sync_project(tmp_ios, check_only=False)
            self.assertTrue(ok3)
            self.assertEqual(verify_project(tmp_ios), [])
            pbx3 = (tmp_ios / "SiteVisit.xcodeproj/project.pbxproj").read_text(encoding="utf-8")
            self.assertIn("LocalTestConfig.swift", pbx3)

    def test_custom_info_plist_keys_render_into_target_settings(self) -> None:
        config = load_config(IOS_DIR)
        config["info_plist_keys"] = {
            "NSCameraUsageDescription": "Capture site visit photos.",
            "INFOPLIST_KEY_NSMicrophoneUsageDescription": "Record voice notes.",
        }
        pbx, _ = render_pbxproj(IOS_DIR, config)
        self.assertIn('INFOPLIST_KEY_NSCameraUsageDescription = "Capture site visit photos.";', pbx)
        self.assertIn('INFOPLIST_KEY_NSMicrophoneUsageDescription = "Record voice notes.";', pbx)

    def test_dev_build_flavor_and_info_plist_render_in_pbxproj(self) -> None:
        config = load_config(IOS_DIR)
        pbx, _ = render_pbxproj(IOS_DIR, config)
        self.assertIn('INFOPLIST_FILE = SiteVisit/Info.plist;', pbx)
        self.assertIn('PRODUCT_BUNDLE_IDENTIFIER = com.reonic.sitevisit.dev;', pbx)
        self.assertIn('PRODUCT_BUNDLE_IDENTIFIER = com.reonic.sitevisit;', pbx)
        self.assertIn('INFOPLIST_KEY_CFBundleDisplayName = "Site Visit Dev";', pbx)
        self.assertIn('INFOPLIST_KEY_CFBundleDisplayName = "Site Visit";', pbx)
        self.assertIn('SWIFT_ACTIVE_COMPILATION_CONDITIONS = "DEBUG DEV_BUILD $(inherited)";', pbx)


    def test_ui_test_target_renders_target_and_own_scheme(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_ios = Path(tmp) / "ios"
            shutil.copytree(IOS_DIR / "SiteVisit", tmp_ios / "SiteVisit")
            shutil.copytree(IOS_DIR / "SiteVisitTests", tmp_ios / "SiteVisitTests")
            config = load_config(IOS_DIR)
            config["ui_test_target"] = "SiteVisitUITests"
            config["ui_test_bundle_id"] = "com.reonic.sitevisit.uitests"
            (tmp_ios / "project.config.json").write_text(json.dumps(config), encoding="utf-8")
            ui_dir = tmp_ios / "SiteVisitUITests"
            ui_dir.mkdir()
            (ui_dir / "SmokeUITests.swift").write_text(
                "import XCTest\nfinal class SmokeUITests: XCTestCase {}\n", encoding="utf-8"
            )

            ok, _ = sync_project(tmp_ios, check_only=False)
            self.assertTrue(ok)
            pbx = (tmp_ios / "SiteVisit.xcodeproj/project.pbxproj").read_text(encoding="utf-8")
            self.assertIn('productType = "com.apple.product-type.bundle.ui-testing";', pbx)
            self.assertIn('productType = "com.apple.product-type.bundle.unit-test";', pbx)
            self.assertIn("TEST_TARGET_NAME = SiteVisit;", pbx)
            self.assertIn("PRODUCT_BUNDLE_IDENTIFIER = com.reonic.sitevisit.uitests;", pbx)
            # Only the unit bundle is hosted inside the app.
            self.assertEqual(pbx.count("TEST_HOST = "), 2)

            schemes = tmp_ios / "SiteVisit.xcodeproj/xcshareddata/xcschemes"
            ui_scheme = (schemes / "SiteVisitUITests.xcscheme").read_text(encoding="utf-8")
            self.assertIn('BuildableName = "SiteVisitUITests.xctest"', ui_scheme)
            self.assertIn('parallelizable = "NO"', ui_scheme)
            main_scheme = (schemes / "SiteVisit.xcscheme").read_text(encoding="utf-8")
            self.assertNotIn("SiteVisitUITests", main_scheme)

            self.assertTrue(sync_project(tmp_ios, check_only=True)[0])
            self.assertEqual(verify_project(tmp_ios), [])

    def test_config_without_ui_target_renders_no_ui_bundle(self) -> None:
        config = load_config(IOS_DIR)
        config.pop("ui_test_target", None)
        pbx, ids = render_pbxproj(IOS_DIR, config)
        self.assertNotIn("bundle.ui-testing", pbx)
        self.assertNotIn("uitest_target", ids)

class SimulatorSelectionTests(unittest.TestCase):
    SAMPLE_PAYLOAD: ClassVar[dict[str, Any]] = {
        "devices": {
            "com.apple.CoreSimulator.SimRuntime.iOS-17-5": [
                {"udid": "U-15-SHUT", "name": "iPhone 15", "state": "Shutdown", "isAvailable": True},
                {"udid": "U-IPAD", "name": "iPad Pro 13-inch", "state": "Shutdown", "isAvailable": True},
            ],
            "com.apple.CoreSimulator.SimRuntime.iOS-18-2": [
                {"udid": "U-SE", "name": "iPhone SE (3rd generation)", "state": "Shutdown", "isAvailable": True},
                {"udid": "U-16", "name": "iPhone 16", "state": "Shutdown", "isAvailable": True},
                {"udid": "U-16-PRO", "name": "iPhone 16 Pro", "state": "Shutdown", "isAvailable": True},
                {"udid": "U-UNAVAIL", "name": "iPhone 16 Pro Max", "state": "Shutdown", "isAvailable": False},
            ],
            "com.apple.CoreSimulator.SimRuntime.watchOS-11-0": [
                {"udid": "U-WATCH", "name": "Apple Watch Series 10", "state": "Shutdown", "isAvailable": True},
            ],
        }
    }

    def test_picks_newest_modern_iphone_by_default(self) -> None:
        sims = parse_simulators(self.SAMPLE_PAYLOAD)
        self.assertEqual(len(sims), 4)
        chosen = pick_simulator(sims)
        self.assertIsNotNone(chosen)
        if chosen is None:
            self.fail("Expected a simulator to be chosen")
        self.assertEqual(chosen.udid, "U-16-PRO")

    def test_prefers_already_booted_iphone(self) -> None:
        payload = json.loads(json.dumps(self.SAMPLE_PAYLOAD))
        payload["devices"]["com.apple.CoreSimulator.SimRuntime.iOS-17-5"][0]["state"] = "Booted"
        sims = parse_simulators(payload)
        chosen = pick_simulator(sims)
        self.assertIsNotNone(chosen)
        if chosen is None:
            self.fail("Expected a simulator to be chosen")
        self.assertEqual(chosen.udid, "U-15-SHUT")

    def test_matches_explicit_udid_and_name_and_substring(self) -> None:
        sims = parse_simulators(self.SAMPLE_PAYLOAD)
        self.assertEqual(pick_simulator(sims, "U-SE").udid, "U-SE")  # type: ignore[union-attr]
        self.assertEqual(pick_simulator(sims, "iPhone 15").udid, "U-15-SHUT")  # type: ignore[union-attr]
        self.assertEqual(pick_simulator(sims, "16 pro").udid, "U-16-PRO")  # type: ignore[union-attr]
        self.assertIsNone(pick_simulator(sims, "iPhone 99"))

    def test_runtime_matches_sdk_major_minor(self) -> None:
        self.assertFalse(has_matching_ios_runtime("26.5", ["18.2"]))
        self.assertTrue(has_matching_ios_runtime("26.5", ["18.2", "26.5"]))
        self.assertTrue(has_matching_ios_runtime("26.5", ["26.5.1"]))
        self.assertFalse(has_matching_ios_runtime("26.5", []))

    def test_engine_auto_selects_direct_when_runtime_mismatches_sdk(self) -> None:
        engine, _ = resolve_engine_mode("auto", "26.5", ["18.2"])
        self.assertEqual(engine, "direct")
        engine2, _ = resolve_engine_mode("auto", "26.5", ["18.2", "26.5"])
        self.assertEqual(engine2, "xcodebuild")
        engine3, _ = resolve_engine_mode("direct", "26.5", ["26.5"])
        self.assertEqual(engine3, "direct")

    def test_direct_xctest_filter_normalizes_module_prefix(self) -> None:
        self.assertEqual(format_direct_xctest_filter("SiteVisitTests", "AppTabTests"), "SiteVisitTests.AppTabTests")
        self.assertEqual(
            format_direct_xctest_filter("SiteVisitTests", "AppTabTests/testTabTitles"),
            "SiteVisitTests.AppTabTests/testTabTitles",
        )
        self.assertEqual(
            format_direct_xctest_filter("SiteVisitTests", "SiteVisitTests/AppTabTests/testTabTitles"),
            "SiteVisitTests.AppTabTests/testTabTitles",
        )

    def test_ui_test_filter_prefixes_target(self) -> None:
        self.assertEqual(ui_test_filter("SiteVisitUITests", None), "SiteVisitUITests")
        self.assertEqual(ui_test_filter("SiteVisitUITests", "HomeUITests"), "SiteVisitUITests/HomeUITests")
        self.assertEqual(
            ui_test_filter("SiteVisitUITests", "SiteVisitUITests/HomeUITests/testA"),
            "SiteVisitUITests/HomeUITests/testA",
        )

    def test_build_app_info_plist_merges_custom_keys(self) -> None:
        config = load_config(IOS_DIR)
        config["info_plist_keys"] = {
            "NSCameraUsageDescription": "Take roof photos.",
            "INFOPLIST_KEY_NSMicrophoneUsageDescription": "Record voice notes.",
        }
        debug_plist = build_app_info_plist(config, configuration="Debug")
        self.assertEqual(debug_plist["CFBundleIdentifier"], "com.reonic.sitevisit.dev")
        self.assertEqual(debug_plist["CFBundleDisplayName"], "Site Visit Dev")
        self.assertEqual(debug_plist["MinimumOSVersion"], "18.0")
        self.assertEqual(debug_plist["NSCameraUsageDescription"], "Take roof photos.")
        self.assertEqual(debug_plist["NSMicrophoneUsageDescription"], "Record voice notes.")
        self.assertNotIn("NSAllowsLocalNetworking", debug_plist.get("NSAppTransportSecurity", {}))

        release_plist = build_app_info_plist(config, configuration="Release")
        self.assertEqual(release_plist["CFBundleIdentifier"], "com.reonic.sitevisit")
        self.assertEqual(release_plist["CFBundleDisplayName"], "Site Visit")
        self.assertEqual(resolve_app_bundle_id(config, "Debug"), "com.reonic.sitevisit.dev")
        self.assertEqual(resolve_app_bundle_id(config, "Release"), "com.reonic.sitevisit")
        self.assertEqual(resolve_app_display_name(config, "Debug"), "Site Visit Dev")
        self.assertEqual(resolve_app_display_name(config, "Release"), "Site Visit")


if __name__ == "__main__":
    unittest.main()
