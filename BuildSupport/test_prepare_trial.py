import copy
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from build import BuildError
from prepare_trial import BASELINE_ISSUES, BUNDLE, HDEF_PATH, make_trial_config, validate_config


class TrialConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "#Revision": {"OpenCore-Version": "1.0.5 - RELEASE"},
            "Kernel": {
                "Add": [{"BundlePath": "Lilu.kext", "Enabled": True}],
                "Patch": [{"Enabled": False}],
            },
            "DeviceProperties": {"Add": {"PciRoot(0x0)/Pci(0x2,0x0)": {"test": b"value"}}},
            "NVRAM": {"Add": {"test-guid": {"boot-args": "existing-args"}}},
            "Misc": {"Boot": {"Timeout": 5}},
        }

    def test_only_requested_config_fields_change(self):
        original = copy.deepcopy(self.config)
        result = make_trial_config(self.config, "23.6.0")
        self.assertEqual(self.config, original)
        self.assertEqual(result["NVRAM"], original["NVRAM"])
        self.assertEqual(result["Misc"], original["Misc"])
        self.assertEqual(result["Kernel"]["Patch"], original["Kernel"]["Patch"])
        self.assertEqual(result["Kernel"]["Add"][:-1], original["Kernel"]["Add"])
        self.assertEqual(result["DeviceProperties"]["Add"][HDEF_PATH],
                         {"alc-layout-id": b"\x7e\0\0\0"})
        added = result["Kernel"]["Add"].pop()
        result["DeviceProperties"]["Add"].pop(HDEF_PATH)
        self.assertEqual(result, original)
        self.assertEqual(added["BundlePath"], BUNDLE)
        self.assertEqual(added["MinKernel"], "23.6.0")
        self.assertEqual(added["MaxKernel"], "23.6.0")
        self.assertEqual(added["Arch"], "x86_64")
        self.assertTrue(added["Enabled"])

    def test_existing_unrelated_hdef_properties_are_preserved(self):
        self.config["DeviceProperties"]["Add"][HDEF_PATH] = {"unrelated": b"keep"}
        result = make_trial_config(self.config, "23.6.0")
        self.assertEqual(result["DeviceProperties"]["Add"][HDEF_PATH]["unrelated"], b"keep")

    def test_conflicting_layout_property_is_rejected(self):
        self.config["DeviceProperties"]["Add"][HDEF_PATH] = {"alc-layout-id": b"\x01\0\0\0"}
        with self.assertRaisesRegex(BuildError, "overwrite"):
            make_trial_config(self.config, "23.6.0")

    def test_other_opencore_version_is_rejected(self):
        self.config["#Revision"]["OpenCore-Version"] = "1.0.4 - RELEASE"
        with self.assertRaisesRegex(BuildError, "OpenCore 1.0.5"):
            make_trial_config(self.config, "23.6.0")

    def test_other_kernel_is_rejected(self):
        with self.assertRaisesRegex(BuildError, "23.6.0"):
            make_trial_config(self.config, "24.0.0")

    def test_disabled_lilu_is_rejected(self):
        self.config["Kernel"]["Add"][0]["Enabled"] = False
        with self.assertRaisesRegex(BuildError, "Lilu"):
            make_trial_config(self.config, "23.6.0")

    def test_duplicate_audio_entry_is_rejected(self):
        for bundle in ("AppleALC.kext", BUNDLE):
            with self.subTest(bundle=bundle):
                config = copy.deepcopy(self.config)
                config["Kernel"]["Add"].append({"BundlePath": bundle, "Enabled": False})
                with self.assertRaisesRegex(BuildError, "duplicate"):
                    make_trial_config(config, "23.6.0")


class ValidatorTests(unittest.TestCase):
    def validate_output(self, status, output):
        result = subprocess.CompletedProcess(["ocvalidate"], status, stdout=output)
        with patch("prepare_trial.subprocess.run", return_value=result):
            return validate_config(Path("ocvalidate"), Path("config.plist"))

    def test_clean_config_is_accepted(self):
        result = self.validate_output(
            0, "NOTE: compatible version\n\nCompleted validating config.plist in 1 ms.\n")
        self.assertEqual(result, {"exit_status": 0, "issues": []})

    def test_known_baseline_issue_is_reported_not_hidden(self):
        result = self.validate_output(1, "\n".join(BASELINE_ISSUES) + "\n")
        self.assertEqual(result["exit_status"], 1)
        self.assertEqual(result["issues"], BASELINE_ISSUES)

    def test_additional_issue_is_rejected(self):
        with self.assertRaisesRegex(BuildError, "other than"):
            self.validate_output(1, "\n".join(BASELINE_ISSUES + ["Kernel: invalid entry"]))

    def test_validator_failure_is_rejected(self):
        with self.assertRaisesRegex(BuildError, "unexpectedly"):
            self.validate_output(2, "Cannot parse config")


if __name__ == "__main__":
    unittest.main()
