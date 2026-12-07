#!/usr/bin/env python3
"""Prepare, but never install, a reversible CS4208 boot trial."""

import argparse
import copy
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from build import ROOT, SUPPORT, BuildError, require, validate_host


HDEF_PATH = "PciRoot(0x0)/Pci(0x1B,0x0)"
BUNDLE = "CS4208SpeakerOnly.kext"
OC_ARCHIVE_SHA256 = "2608743afe81001114a85b6fba6555edbc43813b82538e1f70220aeb0662d8be"
BASELINE_ISSUES = [
    r"Misc->BlessOverride: \EFI\Microsoft\Boot\bootmgfw.efi is redundant!",
    "CheckMisc returns 1 error!",
]


def make_trial_config(original, kernel):
    require(original.get("#Revision", {}).get("OpenCore-Version") == "1.0.5 - RELEASE",
            "Expected the verified OCLP configuration for OpenCore 1.0.5.")
    require(kernel == "23.6.0", "Only the currently verified Sonoma kernel 23.6.0 is supported.")
    config = copy.deepcopy(original)
    entries = config["Kernel"]["Add"]
    require(any(entry.get("BundlePath") == "Lilu.kext" and entry.get("Enabled")
                for entry in entries), "Enabled Lilu.kext entry is required.")
    require(not any("applealc" in entry.get("BundlePath", "").lower()
                    or "cs4208" in entry.get("BundlePath", "").lower()
                    for entry in entries),
            "An AppleALC/CS4208 entry already exists; refusing a duplicate.")
    properties = config["DeviceProperties"]["Add"].setdefault(HDEF_PATH, {})
    require("alc-layout-id" not in properties,
            "HDEF already has alc-layout-id; refusing to overwrite it.")
    properties["alc-layout-id"] = (126).to_bytes(4, "little")
    entries.append({
        "Arch": "x86_64",
        "BundlePath": BUNDLE,
        "Comment": "CS4208 experimental speaker-only; not hardware-tested",
        "Enabled": True,
        "ExecutablePath": "Contents/MacOS/AppleALC",
        "MaxKernel": kernel,
        "MinKernel": kernel,
        "PlistPath": "Contents/Info.plist",
    })
    return config


def validate_config(validator, path):
    result = subprocess.run([str(validator), str(path)], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, flush=True)
    require(result.returncode in (0, 1),
            f"ocvalidate failed unexpectedly with status {result.returncode}.")
    issues = [line.strip() for line in result.stdout.splitlines()
              if line.strip() and not line.startswith(("NOTE:", "Completed validating"))]
    require((result.returncode == 0 and not issues)
            or (result.returncode == 1 and issues == BASELINE_ISSUES),
            "ocvalidate found issues other than the original OCLP BlessOverride warning.")
    return {"exit_status": result.returncode, "issues": issues}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(backup, candidate):
    os.umask(0o077)
    backup = backup.resolve()
    candidate = candidate.resolve()
    require(backup.is_relative_to(ROOT / "Backups"),
            "Use a verified backup inside this project's Backups directory.")
    require(candidate.is_relative_to(SUPPORT / "output"),
            "Use a candidate built inside BuildSupport/output.")
    validate_host()
    registry = plistlib.loads(subprocess.run(
        ["ioreg", "-a", "-r", "-n", "HDEF", "-p", "IOService"],
        check=True, stdout=subprocess.PIPE).stdout)
    require(len(registry) == 1
            and registry[0].get("acpi-path") == "IOACPIPlane:/_SB/PCI0@0/HDEF@1b0000"
            and registry[0].get("pcidebug") == "0:27:0"
            and registry[0].get("layout-id") == b"\x7e\0\0\0",
            "Live HDEF PCI address/native layout differs from the verified Mac.")
    kernel = subprocess.run(["uname", "-r"], check=True, text=True,
                            stdout=subprocess.PIPE).stdout.strip()

    volume = backup / "EFI-volume"
    original_path = volume / "EFI" / "OC" / "config.plist"
    manifest = json.loads((backup / "manifest.json").read_text())
    require(manifest.get("source_device") == "disk0s1"
            and manifest.get("source_mounted_read_only") is True,
            "Backup was not recorded from the expected read-only EFI.")
    for relative, item in manifest["files"].items():
        require(sha256(volume / relative) == item["sha256"],
                f"Backup file changed: {relative}.")

    build_manifest = json.loads((candidate / "manifest.json").read_text())
    source_kext = candidate / "AppleALC.kext"
    executable = source_kext / "Contents" / "MacOS" / "AppleALC"
    require(sha256(executable) == build_manifest["binary_sha256"],
            "Candidate executable differs from the compiled/verified binary.")
    kext_info = plistlib.loads((source_kext / "Contents" / "Info.plist").read_bytes())
    require(kext_info.get("CFBundleIdentifier") == "as.vit9696.AppleALC"
            and kext_info.get("CS4208ExperimentalProfile") == build_manifest["profile"],
            "Candidate bundle metadata differs from the build manifest.")
    require(not (volume / "EFI" / "OC" / "Kexts" / BUNDLE).exists(),
            "Trial kext folder already exists in the backup.")

    archive = SUPPORT / "Dependencies" / "OpenCore-1.0.5-RELEASE.zip"
    validator = SUPPORT / "Dependencies" / "OpenCore-1.0.5" / "Utilities" / "ocvalidate" / "ocvalidate"
    require(sha256(archive) == OC_ARCHIVE_SHA256, "OpenCore archive checksum mismatch.")
    with zipfile.ZipFile(archive) as package:
        require(validator.read_bytes() == package.read("Utilities/ocvalidate/ocvalidate"),
                "Validator binary differs from the verified official archive.")

    original = plistlib.loads(original_path.read_bytes())
    trial = make_trial_config(original, kernel)
    baseline_result = validate_config(validator, original_path)
    output = Path(tempfile.mkdtemp(prefix="boot-trial-", dir=SUPPORT / "output"))
    staged = output / "EFI-volume"
    shutil.copytree(volume, staged)
    shutil.copyfile(original_path, output / "config.original.plist")
    shutil.copytree(source_kext, staged / "EFI" / "OC" / "Kexts" / BUNDLE)
    trial_path = staged / "EFI" / "OC" / "config.plist"
    trial_path.write_bytes(plistlib.dumps(trial, sort_keys=False))
    trial_result = validate_config(validator, trial_path)
    require(trial_result == baseline_result,
            "Trial validation differs from the unchanged baseline.")

    original_files = {p.relative_to(volume).as_posix() for p in volume.rglob("*") if p.is_file()}
    staged_files = {p.relative_to(staged).as_posix() for p in staged.rglob("*") if p.is_file()}
    expected_extra = {
        f"EFI/OC/Kexts/{BUNDLE}/{p.relative_to(source_kext).as_posix()}"
        for p in source_kext.rglob("*") if p.is_file()
    }
    require(staged_files == original_files | expected_extra,
            "Staged EFI contains missing or unexpected files.")
    changed = [name for name in sorted(original_files)
               if sha256(volume / name) != sha256(staged / name)]
    require(changed == ["EFI/OC/config.plist"],
            "Staged EFI changed files other than config.plist.")
    require(trial["NVRAM"] == original["NVRAM"],
            "NVRAM settings must remain unchanged.")
    for name in expected_extra:
        relative = Path(name).relative_to(Path("EFI/OC/Kexts") / BUNDLE)
        require(sha256(staged / name) == sha256(source_kext / relative),
                f"Staged kext file differs: {relative}.")
    report = {
        "installed": False,
        "boot_tested": False,
        "backup": str(backup),
        "candidate": str(candidate),
        "config_original_sha256": sha256(original_path),
        "config_trial_sha256": sha256(trial_path),
        "candidate_binary_sha256": sha256(executable),
        "changes": [
            f"Append Kernel/Add entry for {BUNDLE}, x86_64, Darwin {kernel} only",
            f"Add DeviceProperties/Add/{HDEF_PATH}/alc-layout-id = 126 (data)",
        ],
        "nvram_settings_unchanged": True,
        "baseline_validation": baseline_result,
        "trial_validation": trial_result,
        "validation_status": "No additional issues; existing OCLP BlessOverride warning retained",
        "recovery_limit": "No external boot device has been tested. Safe mode is not guaranteed recovery.",
    }
    (output / "trial-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nTRIAL PREPARED ONLY: {output}")
    print("Existing OCLP warning remains. No EFI mounted/written, no NVRAM changed, no reboot.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        prepare(args.backup, args.candidate)
    except (BuildError, OSError, ValueError, KeyError, IndexError,
            zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        print(f"TRIAL PREPARATION FAILED: {error}", file=sys.stderr)
        sys.exit(1)
