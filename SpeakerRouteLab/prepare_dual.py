#!/usr/bin/env python3
"""Build an offline native dual-route candidate; never write a mounted EFI."""

import copy
import hashlib
import json
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "BuildSupport"))
from build import (APPLEHDA, ROOT, SUPPORT, BuildError, check_dependencies,
                   read_resource, require, run, validate_host, verify_binary,
                   verify_imports)


def dual_resources(native):
    layout = copy.deepcopy(read_resource(native / "layout126.xml.zlib"))
    platform = copy.deepcopy(read_resource(native / "Platforms.xml.zlib"))
    require(layout["LayoutID"] == 126 and len(layout["PathMapRef"]) == 1,
            "Unexpected native layout.")
    profile = layout["PathMapRef"][0]
    require(profile["CodecID"] == [0x10134208] and profile["PathMapID"] == 68
            and profile["Outputs"] == ["IntSpeaker", "Headphone"],
            "Unexpected native codec/output profile.")
    maps = [p for p in platform["PathMaps"] if p["PathMapID"] == 68]
    require(len(maps) == 1, "Expected exactly one native PathMap 68.")
    paths = maps[0]["PathMap"][1]
    require(len(paths) == 2 and
            [[p["NodeID"] for p in path[0]] for path in paths] == [[18, 3], [16, 2]],
            "Unexpected speaker/headphone topology.")
    platform["PathMaps"] = maps
    return layout, platform


def prepare():
    validate_host()
    deps = check_dependencies()
    baseline = SUPPORT / "output" / "cs4208-co340ltr"
    manifest = json.loads((baseline / "manifest.json").read_text())
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    require(digest(baseline / "AppleALC.kext/Contents/MacOS/AppleALC")
            == manifest["binary_sha256"], "Baseline binary changed.")
    output = Path(tempfile.mkdtemp(prefix="dual-route-", dir=SUPPORT / "output"))
    resources = output / "Resources"
    shutil.copytree(baseline / "Resources", resources)
    codec = resources / "CS4208"
    layout, platform = dual_resources(APPLEHDA / "Resources")
    for name, value in (("layout126.xml.zlib", layout),
                        ("platforms126.xml.zlib", platform)):
        (codec / name).write_bytes(zlib.compress(plistlib.dumps(value), 9))
        require(read_resource(codec / name) == value, "Resource round-trip failed.")
    info_path = codec / "Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    info["CodecName"] = "CS4208 native dual-route experiment; no sensor override"
    info_path.write_bytes(plistlib.dumps(info))
    generated = output / "kern_resources.cpp"
    run(baseline / "ResourceConverter", resources, generated)
    clang = run("xcrun", "--find", "clang++", capture=True).strip()
    sdk = deps["MacKernelSDK"]
    resource_dir = run(clang, "-print-resource-dir", capture=True).strip()
    obj = output / "kern_resources.o"
    run(clang, "-arch", "x86_64", "-mmacosx-version-min=14.0",
        "-mkernel", "-nostdinc", "-fno-builtin", "-fno-common",
        "-fno-stack-protector", "-mno-red-zone", "-fno-asynchronous-unwind-tables",
        "-fno-omit-frame-pointer", "-O2", "-g", "-fvisibility=hidden",
        "-DKERNEL=1", "-DKERNEL_PRIVATE=1", "-DDEBUG=1",
        "-DPRODUCT_NAME=AppleALC", "-DMODULE_VERSION=1.9.8", "-DHAVE_ANALOG_AUDIO=1",
        "-Wno-unknown-warning-option", "-Wno-ossharedptr-misuse",
        "-Wno-deprecated-declarations", "-Wno-stdlibcxx-not-found",
        "-I", sdk / "Headers", "-I", deps["Lilu"] / "Lilu",
        "-I", deps["AppleALC"] / "AppleALC",
        "-isystem", Path(resource_dir) / "include",
        "-fapple-kext", "-std=c++14", "-nostdinc++", "-fno-exceptions",
        "-fno-rtti", "-fno-non-call-exceptions", "-c", generated, "-o", obj)
    reused = [baseline / (name + ".o") for name in
              ("kern_alc", "ALCUserClientProvider", "ALCUserClient",
               "plugin_start", "kern_start", "module")]
    require(all(p.is_file() for p in reused), "Missing baseline object files.")
    bundle = output / "AppleALC.kext"
    shutil.copytree(baseline / "AppleALC.kext", bundle)
    binary = bundle / "Contents/MacOS/AppleALC"
    binary.unlink()
    run(clang, "-arch", "x86_64", "-mmacosx-version-min=14.0", "-nostdlib",
        "-static", "-Wl,-kext", "-Wl,-undefined,dynamic_lookup",
        *reused, obj, sdk / "Library/x86_64/libkmod.a", "-o", binary)
    metadata = bundle / "Contents/Info.plist"
    data = plistlib.loads(metadata.read_bytes())
    data["CS4208ExperimentalProfile"].update(
        HardwareTested=False,
        Description="Native dual-route USB experiment; no manual switch proven.")
    metadata.write_bytes(plistlib.dumps(data))
    binary_hash = verify_binary(binary, codec)
    imports = verify_imports(binary)
    diagnostic = SUPPORT / "output/usb-route-diagnostics-bvc_0cda/config.diagnostics.plist"
    config = plistlib.loads(diagnostic.read_bytes())
    entries = [e for e in config["Kernel"]["Add"]
               if e["BundlePath"] == "CS4208SpeakerOnly.kext"]
    require(len(entries) == 1, "Expected exactly one experimental audio entry.")
    entries[0]["BundlePath"] = "CS4208DualRoute.kext"
    entries[0]["Comment"] = "CS4208 native dual-route experiment; USB only"
    config_path = output / "config.dual-route.plist"
    config_path.write_bytes(plistlib.dumps(config, sort_keys=False))
    from prepare_trial import validate_config
    validation = validate_config(
        SUPPORT / "Dependencies/OpenCore-1.0.5/Utilities/ocvalidate/ocvalidate",
        config_path)
    report = {
        "purpose": "Offline dual-route baseline, not a proven manual switch",
        "binary_sha256": binary_hash, "imports_matched": imports,
        "reused_baseline_objects_sha256": {p.name: digest(p) for p in reused},
        "bundle_files_sha256": {p.relative_to(bundle).as_posix(): digest(p)
                               for p in bundle.rglob("*") if p.is_file()},
        "config_sha256": digest(config_path), "ocvalidate": validation,
        "outputs": layout["PathMapRef"][0]["Outputs"],
        "sensor_override_added": False, "gpio_writes_added": False,
        "installed": False, "boot_tested": False, "switching_tested": False,
        "internal_efi_modified": False,
        "limitation": "Native auto-selection may still expose only Headphones. "
                      "CoreAudio tool must refuse unavailable sources."
    }
    (output / "dual-route-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("OFFLINE CANDIDATE:", output)


if __name__ == "__main__":
    try:
        prepare()
    except (BuildError, OSError, subprocess.CalledProcessError) as error:
        print(f"Dual-route preparation failed: {error}", file=sys.stderr)
        sys.exit(1)
