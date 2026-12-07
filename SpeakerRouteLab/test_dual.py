import copy
import unittest
from unittest.mock import patch

from prepare_dual import APPLEHDA, BuildError, dual_resources, read_resource


class DualResourceTests(unittest.TestCase):
    def test_preserves_both_native_routes_and_all_other_data(self):
        native = APPLEHDA / "Resources"
        layout, platform = dual_resources(native)
        self.assertEqual(layout, read_resource(native / "layout126.xml.zlib"))
        full = read_resource(native / "Platforms.xml.zlib")
        expected = copy.deepcopy(full)
        expected["PathMaps"] = [p for p in full["PathMaps"] if p["PathMapID"] == 68]
        self.assertEqual(platform, expected)

    def test_rejects_missing_headphone_route(self):
        native = APPLEHDA / "Resources"
        layout = read_resource(native / "layout126.xml.zlib")
        platform = read_resource(native / "Platforms.xml.zlib")
        layout["PathMapRef"][0]["Outputs"] = ["IntSpeaker"]
        with patch("prepare_dual.read_resource", side_effect=[layout, platform]):
            with self.assertRaises(BuildError):
                dual_resources(native)

    def test_rejects_wrong_headphone_node(self):
        native = APPLEHDA / "Resources"
        layout = read_resource(native / "layout126.xml.zlib")
        platform = read_resource(native / "Platforms.xml.zlib")
        selected = next(p for p in platform["PathMaps"] if p["PathMapID"] == 68)
        selected["PathMap"][1][1][0][0]["NodeID"] = 17
        with patch("prepare_dual.read_resource", side_effect=[layout, platform]):
            with self.assertRaises(BuildError):
                dual_resources(native)


if __name__ == "__main__":
    unittest.main()
