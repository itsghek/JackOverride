import copy
import hashlib
import plistlib
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from build import APPLEHDA, ROOT, BuildError, read_resource, validate_resources, verify_binary


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.candidate = base / "candidate"
        self.native = base / "native"
        self.candidate.mkdir()
        self.native.mkdir()
        for filename in ("Info.plist", "layout126.xml.zlib", "platforms126.xml.zlib"):
            shutil.copyfile(ROOT / "CS4208" / filename, self.candidate / filename)
        for filename in ("layout126.xml.zlib", "Platforms.xml.zlib"):
            shutil.copyfile(APPLEHDA / "Resources" / filename, self.native / filename)

    def validate(self):
        return validate_resources(self.candidate, self.native)

    def change(self, filename, mutate, native=False):
        path = (self.native if native else self.candidate) / filename
        value = plistlib.loads(path.read_bytes()) if filename.endswith(".plist") else read_resource(path)
        mutate(value)
        xml = plistlib.dumps(value)
        path.write_bytes(xml if filename.endswith(".plist") else zlib.compress(xml))

    def test_native_candidate_passes_without_modifying_sources(self):
        before = {path: hashlib.sha256(path.read_bytes()).digest()
                  for folder in (self.candidate, self.native) for path in folder.iterdir()}
        info = self.validate()
        self.assertEqual(info["Revisions"], [0x00100300])
        for path, digest in before.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), digest)

    def test_old_documented_revision_is_rejected(self):
        self.change("Info.plist", lambda value: value.update(Revisions=[0x00100100]))
        with self.assertRaisesRegex(BuildError, "revision"):
            self.validate()

    def test_wrong_layout_is_rejected(self):
        self.change("layout126.xml.zlib", lambda value: value.update(LayoutID=13))
        with self.assertRaisesRegex(BuildError, "LayoutID"):
            self.validate()

    def test_wrong_codec_is_rejected(self):
        self.change("layout126.xml.zlib",
                    lambda value: value["PathMapRef"][0].update(CodecID=[0x10134206]))
        with self.assertRaisesRegex(BuildError, "codec"):
            self.validate()

    def test_wrong_pathmap_is_rejected(self):
        self.change("layout126.xml.zlib",
                    lambda value: value["PathMapRef"][0].update(PathMapID=1))
        with self.assertRaisesRegex(BuildError, "PathMapID"):
            self.validate()

    def test_restored_headphone_output_is_rejected(self):
        self.change("layout126.xml.zlib",
                    lambda value: value["PathMapRef"][0]["Outputs"].append("Headphone"))
        with self.assertRaisesRegex(BuildError, "IntSpeaker"):
            self.validate()

    def test_unrelated_layout_change_is_rejected(self):
        self.change("layout126.xml.zlib",
                    lambda value: value["PathMapRef"][0].update(IdleTimeout=999))
        with self.assertRaisesRegex(BuildError, "differ only"):
            self.validate()

    def test_changed_speaker_node_is_rejected(self):
        def mutate(value):
            value["PathMaps"][0]["PathMap"][1][0][0][0]["NodeID"] = 16
        self.change("platforms126.xml.zlib", mutate)
        with self.assertRaisesRegex(BuildError, "preserve"):
            self.validate()

    def test_removed_inputs_are_rejected(self):
        def mutate(value):
            value["PathMaps"][0]["PathMap"][0] = []
        self.change("platforms126.xml.zlib", mutate)
        with self.assertRaisesRegex(BuildError, "preserve"):
            self.validate()

    def test_dsp_changes_are_rejected(self):
        self.change("platforms126.xml.zlib", lambda value: value.pop("CommonPeripheralDSP"))
        with self.assertRaisesRegex(BuildError, "preserve"):
            self.validate()

    def test_extra_output_route_is_rejected(self):
        def mutate(value):
            route = value["PathMaps"][0]["PathMap"][1]
            route.append(copy.deepcopy(route[0]))
        self.change("platforms126.xml.zlib", mutate)
        with self.assertRaisesRegex(BuildError, "preserve"):
            self.validate()

    def test_changed_native_topology_is_rejected(self):
        self.change("layout126.xml.zlib",
                    lambda value: value["PathMapRef"][0].update(Outputs=["Headphone"]),
                    native=True)
        with self.assertRaisesRegex(BuildError, "Native output profile"):
            self.validate()

    def test_missing_native_pathmap_is_rejected(self):
        self.change("Platforms.xml.zlib", lambda value: value.update(PathMaps=[]), native=True)
        with self.assertRaisesRegex(BuildError, "exactly one PathMap 68"):
            self.validate()

    def test_wrong_resource_path_is_rejected(self):
        self.change("Info.plist",
                    lambda value: value["Files"]["Layouts"][0].update(Path="layout13.xml.zlib"))
        with self.assertRaisesRegex(BuildError, "Layouts"):
            self.validate()

    def test_invalid_zlib_reports_filename(self):
        (self.candidate / "layout126.xml.zlib").write_bytes(b"not zlib")
        with self.assertRaisesRegex(BuildError, "layout126.xml.zlib"):
            self.validate()

    def test_invalid_xml_reports_filename(self):
        (self.candidate / "layout126.xml.zlib").write_bytes(zlib.compress(b"<dict>"))
        with self.assertRaisesRegex(BuildError, "layout126.xml.zlib"):
            self.validate()

    def test_fragment_and_wrapped_plist_decode_identically(self):
        path = self.candidate / "layout126.xml.zlib"
        expected = read_resource(path)
        path.write_bytes(zlib.compress(plistlib.dumps(expected)))
        self.assertEqual(read_resource(path), expected)
        self.validate()

    def test_user_space_executable_is_rejected(self):
        path = Path(self.temporary.name) / "not-a-kext"
        path.write_bytes(struct.pack("<8I", 0xFEEDFACF, 0x01000007, 3, 2, 0, 0, 0, 0))
        with self.assertRaisesRegex(BuildError, "MH_KEXT_BUNDLE"):
            verify_binary(path, self.candidate)


if __name__ == "__main__":
    unittest.main()
