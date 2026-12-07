#!/usr/bin/env python3
"""Build a USB-only experiment preserving manual analog output selection."""

import hashlib
import json
import mmap
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BuildSupport"))
from build import (ROOT, SUPPORT, BuildError, check_dependencies, require, run,
                   validate_host, verify_binary, pci_exports, LILU_REFERENCE)
from prepare_trial import validate_config
from native_trace import COLLECTION, commands

LAB = ROOT / "SpeakerRouteLab"


def audio_exports():
    with COLLECTION.open("rb") as stream, mmap.mmap(
            stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for command, position, size in commands(data, 0):
            if command != 0x80000035:
                continue
            _, offset, name, _ = struct.unpack_from("<QQII", data, position + 8)
            if data[position + name:position + size].split(b"\0")[0] != b"com.apple.iokit.IOAudioFamily":
                continue
            for command, position, _ in commands(data, offset):
                if command != 2:
                    continue
                symoff, count, stroff, strsize = struct.unpack_from("<IIII", data, position + 8)
                strings = data[stroff:stroff + strsize]
                result = set()
                for i in range(count):
                    index, kind, _, _, _ = struct.unpack_from("<IBBHQ", data, symoff + i * 16)
                    if index and not kind & 0xE0 and kind & 1 and kind & 0x0E:
                        result.add(strings[index:strings.index(b"\0", index)].decode())
                return result
    raise BuildError("IOAudioFamily export table not found")


def prepare():
    validate_host()
    deps = check_dependencies()
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    dual = SUPPORT / "output/dual-route-x9hw4dvz"
    dual_report = json.loads((dual / "dual-route-report.json").read_text())
    require(dual_report["boot_tested"] and dual_report["headphone_audio_tested"],
            "The native dual-route baseline must have been tested first.")
    require(digest(dual / "AppleALC.kext/Contents/MacOS/AppleALC")
            == dual_report["binary_sha256"], "Dual baseline binary changed")
    baseline = SUPPORT / "output/cs4208-co340ltr"
    for name, expected in dual_report["reused_baseline_objects_sha256"].items():
        require(digest(baseline / name) == expected, "Baseline object changed: " + name)
    require((dual / "kern_resources.o").is_file(), "Missing dual resource object")
    output = Path(tempfile.mkdtemp(prefix="manual-selector-", dir=SUPPORT / "output"))
    staged = output / "kern_alc.cpp"
    shutil.copyfile(deps["AppleALC"] / "AppleALC/kern_alc.cpp", staged)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p0", "-i",
                    str(LAB / "manual-selector.patch")], cwd=output, check=True)
    clang = run("xcrun", "--find", "clang++", capture=True).strip()
    sdk = deps["MacKernelSDK"]
    resource_dir = run(clang, "-print-resource-dir", capture=True).strip()
    flags = [
        "-arch", "x86_64", "-mmacosx-version-min=14.0", "-mkernel",
        "-nostdinc", "-fno-builtin", "-fno-common", "-fno-stack-protector",
        "-mno-red-zone", "-fno-asynchronous-unwind-tables", "-fno-omit-frame-pointer",
        "-O2", "-g", "-fvisibility=hidden", "-DKERNEL=1", "-DKERNEL_PRIVATE=1",
        "-DDEBUG=1", "-DPRODUCT_NAME=AppleALC", "-DMODULE_VERSION=1.9.8",
        "-DHAVE_ANALOG_AUDIO=1", "-Wno-unknown-warning-option",
        "-Wno-ossharedptr-misuse", "-Wno-deprecated-declarations",
        "-Wno-stdlibcxx-not-found", "-I", sdk / "Headers",
        "-I", deps["Lilu"] / "Lilu", "-I", deps["AppleALC"] / "AppleALC",
        "-I", LAB / "Sources",
        "-I", deps["AppleALC"] / "AppleALC/ALCUserClient",
        "-I", deps["AppleALC"] / "AppleALC/ALCUserClientProvider",
        "-isystem", Path(resource_dir) / "include", "-fapple-kext",
        "-std=c++14", "-nostdinc++", "-fno-exceptions", "-fno-rtti",
        "-fno-non-call-exceptions",
    ]
    objects = []
    for source in (staged, LAB / "Sources/manual_route.cpp"):
        obj = output / (source.stem + ".o")
        run(clang, *flags, "-c", source, "-o", obj)
        objects.append(obj)
    objects += [baseline / (name + ".o") for name in
                ("ALCUserClientProvider", "ALCUserClient", "plugin_start", "kern_start", "module")]
    objects.append(dual / "kern_resources.o")
    bundle = output / "AppleALC.kext"
    shutil.copytree(dual / "AppleALC.kext", bundle)
    binary = bundle / "Contents/MacOS/AppleALC"
    binary.unlink()
    run(clang, "-arch", "x86_64", "-mmacosx-version-min=14.0", "-nostdlib",
        "-static", "-Wl,-kext", "-Wl,-undefined,dynamic_lookup",
        *objects, sdk / "Library/x86_64/libkmod.a", "-o", binary)
    info_path = bundle / "Contents/Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    info["CS4208ExperimentalProfile"].update(
        HardwareTested=False,
        Description="USB manual routing v3; add missing choices without replacing native entries")
    info_path.write_bytes(plistlib.dumps(info))
    binary_hash = verify_binary(binary, dual / "Resources/CS4208")
    imported = set(run("nm", "-uj", binary, capture=True).splitlines())
    counts = {}
    for name, exports in (
        ("Lilu", set(run("nm", "-gjU", LILU_REFERENCE / "Contents/MacOS/Lilu",
                        capture=True).splitlines())),
        ("kernel", set(run("nm", "-gjU", "/System/Library/Kernels/kernel",
                          capture=True).splitlines())),
        ("IOPCIFamily", pci_exports()), ("IOAudioFamily", audio_exports()),
    ):
        counts[name] = len(imported & exports)
        imported -= exports
    require(not imported, "Unresolved imports: " + ", ".join(sorted(imported)))
    require(counts["IOAudioFamily"] == 0,
            "Refusing an early-bound IOAudioFamily dependency from the system collection")
    config = plistlib.loads((dual / "config.dual-route.plist").read_bytes())
    entries = [e for e in config["Kernel"]["Add"]
               if e["BundlePath"] == "CS4208DualRoute.kext"]
    require(len(entries) == 1, "Expected one dual-route entry")
    entries[0]["BundlePath"] = "CS4208ManualV3.kext"
    entries[0]["Comment"] = "USB experimental manual routing v3; preserve native entries; untested"
    config_path = output / "config.manual-selector.plist"
    config_path.write_bytes(plistlib.dumps(config, sort_keys=False))
    validation = validate_config(
        SUPPORT / "Dependencies/OpenCore-1.0.5/Utilities/ocvalidate/ocvalidate", config_path)
    report = {
        "purpose": "Keep both analog choices and prefer the native manually selected path",
        "experiment_version": 3,
        "existing_selection_entries_preserved": True,
        "selection_descriptions_replaced": False,
        "binary_sha256": binary_hash, "imports_matched": counts,
        "bundle_files_sha256": {p.relative_to(bundle).as_posix(): digest(p)
                               for p in bundle.rglob("*") if p.is_file()},
        "source_sha256": {str(p.relative_to(ROOT)): digest(p) for p in
                          (LAB / "Sources/manual_route.cpp", LAB / "Sources/manual_route.hpp",
                           LAB / "Sources/manual_policy.hpp",
                           LAB / "manual-selector.patch", LAB / "prepare_manual.py")},
        "link_objects_sha256": {str(p): digest(p) for p in objects},
        "config_sha256": digest(config_path), "ocvalidate": validation,
        "runtime_gates": ["Darwin 23", "MacBookAir7,2",
                          "Exact AppleHDAEngineOutput class", "CS4208 revision 0x00100300 address 0"],
        "hooks": [
            "__ZN20AppleHDAEngineOutput19createAudioControlsEv",
            "__ZN14AppleHDAEngine34getHighestPriorityConnectedPathSetEv",
            "__ZN14AppleHDAEngine8redirectEP15AppleHDAPathSetS1_b",
            "__ZN20AppleHDAEngineOutput22protectedChangePathSetEP14IOAudioControlii"
        ],
        "accessors": [
            "__ZNK14AppleHDAEngine18getSelectedPathSetEv",
            "__ZNK15AppleHDAPathSet31getCharCodeForDefaultDeviceTypeEv",
            "__ZN15AppleHDAPathSet9pinNodeIDEv"
        ],
        "native_jack_event_handler_executed": True,
        "output_priority_decision_overridden_when_manual_ready": True,
        "native_priority_power_and_cache_work_executed": True,
        "initial_selection_forced": False, "selection_persisted_across_reboots": False,
        "gpio_writes_added": False,
        "limitations": ["Kernel callback has not run in a boot test.",
                        "Existing descriptions are preserved; macOS may display duplicate names.",
                        "Manual persistence after jack events and sleep must be tested.",
                        "Publishing two choices does not prove audible routing."],
        "installed": False, "boot_tested": False, "manual_switch_tested": False,
        "internal_efi_modified": False,
    }
    (output / "manual-selector-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("OFFLINE MANUAL-SELECTOR CANDIDATE:", output)


if __name__ == "__main__":
    try:
        prepare()
    except (BuildError, OSError, subprocess.CalledProcessError) as error:
        print(f"Manual-selector preparation failed: {error}", file=sys.stderr)
        sys.exit(1)
