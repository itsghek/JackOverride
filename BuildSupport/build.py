#!/usr/bin/env python3
"""Build an experimental CS4208 AppleALC with Command Line Tools only."""

import hashlib
import json
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from xml.parsers.expat import ExpatError


ROOT = Path(__file__).resolve().parent.parent
SUPPORT = ROOT / "BuildSupport"
DEPENDENCIES = {
    "AppleALC": "c44a22fb41876e9c19a93e89454e2efa18006735",
    "Lilu": "dc01cb583295ceded4f42a6310a15e3abac1c025",
    "MacKernelSDK": "3f750085caa17ec3a7880f11c11bf4f48cd6a164",
}
CODEC_ID = 0x10134208
REVISION = 0x00100300
APPLEHDA = Path("/System/Library/Extensions/AppleHDA.kext/Contents")
LILU_REFERENCE = SUPPORT / "Dependencies" / "LiluReference" / "Lilu.kext"
LILU_BINARY_SHA256 = "7bffe96691d5955742bf270172ef41592ec785be58a0f0bb9f93c87e5d67923a"


class BuildError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise BuildError(message)


def run(*args, capture=False):
    print("+ " + " ".join(str(arg) for arg in args), flush=True)
    return subprocess.run(
        [str(arg) for arg in args],
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def read_resource(path):
    try:
        raw = zlib.decompress(path.read_bytes()).lstrip()
        if not raw.startswith((b"<?xml", b"<plist")):
            raw = b'<plist version="1.0">' + raw + b"</plist>"
        return plistlib.loads(raw)
    except (OSError, zlib.error, ValueError, ExpatError,
            plistlib.InvalidFileException) as error:
        raise BuildError(f"Cannot read resource {path}: {error}") from error


def validate_resources(candidate, native):
    layout = read_resource(candidate / "layout126.xml.zlib")
    platform = read_resource(candidate / "platforms126.xml.zlib")
    original_layout = read_resource(native / "layout126.xml.zlib")
    original_platform = read_resource(native / "Platforms.xml.zlib")
    info = plistlib.loads((candidate / "Info.plist").read_bytes())

    require(layout.get("LayoutID") == original_layout.get("LayoutID") == 126,
            "LayoutID must be 126 in both native and candidate resources.")
    require(len(layout.get("PathMapRef", [])) == 1
            and len(original_layout.get("PathMapRef", [])) == 1,
            "Expected exactly one codec profile in layout 126.")
    profile = layout["PathMapRef"][0]
    original_profile = original_layout["PathMapRef"][0]
    require(profile.get("CodecID") == original_profile.get("CodecID") == [CODEC_ID],
            "Layout codec does not match CS4208 (0x10134208).")
    require(profile.get("PathMapID") == original_profile.get("PathMapID") == 68,
            "Expected PathMapID 68.")
    require(original_profile.get("Outputs") == ["IntSpeaker", "Headphone"],
            "Native output profile differs from this Mac's expected topology.")
    expected_layout = dict(original_layout)
    expected_profile = dict(original_profile, Outputs=["IntSpeaker"])
    expected_layout["PathMapRef"] = [expected_profile]
    require(layout == expected_layout,
            "Candidate layout must differ only by Outputs=[IntSpeaker].")

    maps = [item for item in original_platform.get("PathMaps", [])
            if item.get("PathMapID") == 68]
    require(len(maps) == 1, "Native Platforms must contain exactly one PathMap 68.")
    native_paths = maps[0]["PathMap"]
    require(len(native_paths) == 2 and len(native_paths[1]) == 2,
            "Unexpected native input/output structure in PathMap 68.")
    require(native_paths[1][0][0][0]["NodeID"] == 18
            and native_paths[1][0][0][1]["NodeID"] == 3
            and native_paths[1][1][0][0]["NodeID"] == 16
            and native_paths[1][1][0][1]["NodeID"] == 2,
            "Native speaker/headphone nodes do not match 18->3 and 16->2.")
    expected_map = dict(maps[0], PathMap=[native_paths[0], native_paths[1][:1]])
    expected_platform = dict(original_platform, PathMaps=[expected_map])
    require(platform == expected_platform,
            "Candidate must preserve native inputs, speaker path, DSP and other keys.")
    require(info.get("Vendor") == "CirrusLogic" and info.get("CodecID") == 0x4208
            and info.get("Revisions") == [REVISION],
            "Resource Info.plist must declare CirrusLogic CS4208 revision 0x00100300.")
    for kind, filename in (
        ("Layouts", "layout126.xml.zlib"),
        ("Platforms", "platforms126.xml.zlib"),
    ):
        files = info.get("Files", {}).get(kind, [])
        require(len(files) == 1 and files[0].get("Id") == 126
                and files[0].get("Path") == filename,
                f"Incorrect {kind} resource declaration.")
    return info


def validate_host():
    require(run("sysctl", "-n", "hw.model", capture=True).strip() == "MacBookAir7,2",
            "This build is limited to the project MacBookAir7,2.")
    require(run("sw_vers", "-productVersion", capture=True).strip() == "14.8.9",
            "Expected macOS 14.8.9; revalidate resources before building elsewhere.")
    require(run("uname", "-m", capture=True).strip() == "x86_64",
            "This candidate is Intel x86_64 only.")
    native_info = plistlib.loads((APPLEHDA / "Info.plist").read_bytes())
    require(native_info["CFBundleVersion"] == "540.3", "Expected AppleHDA 540.3.")
    registry = plistlib.loads(
        run("ioreg", "-a", "-r", "-c", "IOHDACodecDevice", capture=True).encode()
    )
    codecs = [item for item in registry if item.get("IOHDACodecVendorID") == CODEC_ID]
    require(len(codecs) == 1 and codecs[0].get("IOHDACodecRevisionID") == REVISION
            and codecs[0].get("IOHDACodecAddress") == 0,
            "Live CS4208 codec revision/address does not match this candidate.")


def check_dependencies():
    paths = {}
    for name, commit in DEPENDENCIES.items():
        path = SUPPORT / "Dependencies" / name
        require(path.is_dir(),
                f"Missing {name}. Clone https://github.com/acidanthera/{name}.git "
                f"into {path} and check out commit {commit}.")
        actual = run("git", "-C", path, "rev-parse", "HEAD", capture=True).strip()
        require(actual == commit, f"{name}: expected {commit}, found {actual}.")
        dirty = run("git", "-C", path, "status", "--porcelain",
                    "--untracked-files=normal", capture=True)
        require(not dirty.strip(), f"{name} has local changes; refusing unverified sources.")
        paths[name] = path
    return paths


def verify_binary(binary, candidate):
    data = binary.read_bytes()
    require(len(data) >= 32, "Truncated Mach-O executable.")
    magic, cpu, _, filetype = struct.unpack_from("<IIII", data)
    require((magic, cpu, filetype) == (0xFEEDFACF, 0x01000007, 11),
            "Expected a 64-bit x86_64 MH_KEXT_BUNDLE, not a user-space executable.")
    for filename in ("layout126.xml.zlib", "platforms126.xml.zlib"):
        require((candidate / filename).read_bytes() in data,
                f"Compiled executable does not embed {filename}.")
    symbols = run("nm", "-g", binary, capture=True)
    for symbol in ("_kmod_info", "_AppleALC_kern_start", "_AppleALC_kern_stop"):
        require(any(line.split()[-1:] == [symbol] and " U " not in line
                    for line in symbols.splitlines()),
                f"Missing defined entry point: {symbol}.")
    dependencies = run("otool", "-L", binary, capture=True)
    require(".dylib" not in dependencies and ".framework/" not in dependencies,
            "Kernel executable must not link user-space libraries.")
    undefined = run("nm", "-u", binary, capture=True)
    require(not any(name in undefined for name in ("___cxa_", "___gxx_", "_main")),
            "Unexpected user-space C++ runtime symbols in kext.")
    return hashlib.sha256(data).hexdigest()


def pci_exports():
    data = Path("/System/Library/KernelCollections/BootKernelExtensions.kc").read_bytes()

    def commands(offset):
        require(struct.unpack_from("<I", data, offset)[0] == 0xFEEDFACF,
                "Expected a 64-bit Mach-O header in the kernel collection.")
        count = struct.unpack_from("<I", data, offset + 16)[0]
        position = offset + 32
        for _ in range(count):
            command, size = struct.unpack_from("<II", data, position)
            require(size >= 8 and position + size <= len(data),
                    "Invalid load command in the kernel collection.")
            yield command, position, size
            position += size

    for command, position, size in commands(0):
        if command != 0x80000035:  # LC_FILESET_ENTRY
            continue
        _, offset, name_offset, _ = struct.unpack_from("<QQII", data, position + 8)
        name = data[position + name_offset:position + size].split(b"\0", 1)[0]
        if name != b"com.apple.iokit.IOPCIFamily":
            continue
        for inner, entry, _ in commands(offset):
            if inner != 2:  # LC_SYMTAB; offsets are relative to the collection.
                continue
            symoff, count, stroff, strsize = struct.unpack_from("<IIII", data, entry + 8)
            require(symoff + count * 16 <= len(data) and stroff + strsize <= len(data),
                    "Invalid IOPCIFamily symbol table.")
            exports = set()
            strings = data[stroff:stroff + strsize]
            for index in range(count):
                string, kind, _, _, _ = struct.unpack_from("<IBBHQ", data, symoff + index * 16)
                if (kind & 0xE0) or not (kind & 1) or (kind & 0x0E) == 0:
                    continue
                require(string < strsize, "Invalid IOPCIFamily symbol string.")
                exports.add(strings[string:].split(b"\0", 1)[0].decode())
            return exports
        raise BuildError("IOPCIFamily has no symbol table in this kernel collection.")
    raise BuildError("IOPCIFamily was not found in this kernel collection.")


def verify_imports(binary):
    reference = LILU_REFERENCE / "Contents" / "MacOS" / "Lilu"
    require(reference.is_file(),
            "Missing reference Lilu binary. Extract official Lilu-1.7.1-DEBUG.zip "
            f"into {LILU_REFERENCE.parent}. This is for validation only, not installation.")
    require(hashlib.sha256(reference.read_bytes()).hexdigest() == LILU_BINARY_SHA256,
            "Reference Lilu executable does not match the pinned official 1.7.1 DEBUG binary.")
    unresolved = set(run("nm", "-uj", binary, capture=True).splitlines())
    counts = {}
    for name, exports in (
        ("Lilu 1.7.1", set(run("nm", "-gjU", reference, capture=True).splitlines())),
        ("Sonoma kernel", set(run("nm", "-gjU", "/System/Library/Kernels/kernel",
                                 capture=True).splitlines())),
        ("IOPCIFamily", pci_exports()),
    ):
        counts[name] = len(unresolved & exports)
        unresolved -= exports
    require(not unresolved,
            "Imports not found in target kernel/Lilu/PCI exports: " + ", ".join(sorted(unresolved)))
    return counts


def build():
    validate_host()
    resource_info = validate_resources(ROOT / "CS4208", APPLEHDA / "Resources")
    deps = check_dependencies()
    clang = run("xcrun", "--find", "clang", capture=True).strip()
    clangxx = run("xcrun", "--find", "clang++", capture=True).strip()
    sdk = run("xcrun", "--show-sdk-path", capture=True).strip()
    compiler = run(clang, "--version", capture=True).splitlines()[0]
    output_parent = SUPPORT / "output"
    output_parent.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="cs4208-", dir=output_parent))
    print(f"Build directory: {output}", flush=True)

    alc = deps["AppleALC"]
    kernel_sdk = deps["MacKernelSDK"]
    staged = output / "Resources"
    staged.mkdir()
    for filename in ("Vendors.plist", "Kexts.plist", "Controllers.plist"):
        shutil.copyfile(alc / "Resources" / filename, staged / filename)
    codec = staged / "CS4208"
    codec.mkdir()
    for filename in ("layout126.xml.zlib", "platforms126.xml.zlib"):
        shutil.copyfile(ROOT / "CS4208" / filename, codec / filename)
    for entries in resource_info["Files"].values():
        for entry in entries:
            entry.update(MinKernel=23, MaxKernel=23)
    (codec / "Info.plist").write_bytes(plistlib.dumps(resource_info))

    converter = output / "ResourceConverter"
    run(clangxx, "-std=c++14", "-fobjc-arc", "-isysroot", sdk,
        alc / "ResourceConverter" / "main.mm",
        "-framework", "Foundation", "-framework", "Cocoa", "-o", converter)
    generated = output / "kern_resources.cpp"
    run(converter, staged, generated)
    require(generated.is_file() and "0x4208" in generated.read_text(),
            "Official resource converter did not generate the CS4208 profile.")

    flags = [
        "-arch", "x86_64", "-mmacosx-version-min=14.0",
        "-mkernel", "-nostdinc", "-fno-builtin",
        "-fno-common", "-fno-stack-protector", "-mno-red-zone",
        "-fno-asynchronous-unwind-tables", "-fno-omit-frame-pointer",
        "-O2", "-g", "-fvisibility=hidden",
        "-DKERNEL=1", "-DKERNEL_PRIVATE=1", "-DDEBUG=1",
        "-DPRODUCT_NAME=AppleALC", "-DMODULE_VERSION=1.9.8", "-DHAVE_ANALOG_AUDIO=1",
        "-Wno-unknown-warning-option", "-Wno-ossharedptr-misuse",
        "-Wno-deprecated-declarations", "-Wno-stdlibcxx-not-found",
        "-I", str(kernel_sdk / "Headers"),
        "-I", str(deps["Lilu"] / "Lilu"),
        "-I", str(alc / "AppleALC"),
        "-I", str(alc / "AppleALC" / "ALCUserClient"),
        "-I", str(alc / "AppleALC" / "ALCUserClientProvider"),
        "-isystem", str(Path(run(clang, "-print-resource-dir", capture=True).strip()) / "include"),
    ]
    sources = [
        alc / "AppleALC" / "kern_alc.cpp",
        alc / "AppleALC" / "ALCUserClientProvider" / "ALCUserClientProvider.cpp",
        alc / "AppleALC" / "ALCUserClient" / "ALCUserClient.cpp",
        deps["Lilu"] / "Lilu" / "Library" / "plugin_start.cpp",
        alc / "AppleALC" / "kern_start.cpp",
        generated,
    ]
    objects = []
    for source in sources:
        obj = output / (source.stem + ".o")
        run(clangxx, *flags, "-fapple-kext", "-std=c++14", "-nostdinc++",
            "-fno-exceptions", "-fno-rtti", "-fno-non-call-exceptions",
            "-c", source, "-o", obj)
        objects.append(obj)

    module = output / "module.c"
    module.write_text(
        '#include <mach/mach_types.h>\n#include <mach/kmod.h>\n'
        'extern kern_return_t _start(kmod_info_t *, void *);\n'
        'extern kern_return_t _stop(kmod_info_t *, void *);\n'
        'extern kern_return_t AppleALC_kern_start(kmod_info_t *, void *);\n'
        'extern kern_return_t AppleALC_kern_stop(kmod_info_t *, void *);\n'
        'KMOD_EXPLICIT_DECL(as.vit9696.AppleALC, "1.9.8", _start, _stop)\n'
        '__private_extern__ kmod_start_func_t *_realmain = AppleALC_kern_start;\n'
        '__private_extern__ kmod_stop_func_t *_antimain = AppleALC_kern_stop;\n'
        '__private_extern__ int _kext_apple_cc = __APPLE_CC__;\n'
    )
    obj = output / "module.o"
    run(clang, *flags, "-fvisibility=default", "-c", module, "-o", obj)
    objects.append(obj)

    contents = output / "AppleALC.kext" / "Contents"
    executable_dir = contents / "MacOS"
    executable_dir.mkdir(parents=True)
    binary = executable_dir / "AppleALC"
    run(clangxx, "-arch", "x86_64", "-mmacosx-version-min=14.0",
        "-nostdlib", "-static", "-Wl,-kext", "-Wl,-undefined,dynamic_lookup",
        *objects, kernel_sdk / "Library" / "x86_64" / "libkmod.a", "-o", binary)

    template = (alc / "AppleALC" / "AppleALC-Info.plist").read_text()
    for key, value in {
        "EXECUTABLE_NAME": "AppleALC",
        "PRODUCT_BUNDLE_IDENTIFIER": "as.vit9696.AppleALC",
        "PRODUCT_NAME:rfc1034identifier": "AppleALC",
        "PRODUCT_NAME": "AppleALC",
        "MODULE_VERSION": "1.9.8",
    }.items():
        template = template.replace("$(" + key + ")", value)
    require("$(" not in template, "Unexpanded Xcode variable in bundle Info.plist.")
    info = plistlib.loads(template.encode())
    info["OSBundleLibraries"]["as.vit9696.Lilu"] = "1.7.1"
    info["CS4208ExperimentalProfile"] = {
        "Model": "MacBookAir7,2",
        "AppleHDA": "540.3",
        "CodecID": CODEC_ID,
        "Revision": REVISION,
        "LayoutID": 126,
        "HardwareTested": False,
        "Description": "Speaker-only candidate; not an installation or a proven fix.",
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    run("plutil", "-lint", contents / "Info.plist")
    digest = verify_binary(binary, ROOT / "CS4208")
    imports = verify_imports(binary)
    licenses = output / "Licenses"
    licenses.mkdir()
    for name in DEPENDENCIES:
        shutil.copyfile(deps[name] / "LICENSE.txt", licenses / (name + ".txt"))
    manifest = {
        "dependencies": DEPENDENCIES,
        "compiler": compiler,
        "sdk": sdk,
        "configuration": "Debug x86_64, no Xcode, no signing, no installation",
        "binary_sha256": digest,
        "imports_matched": imports,
        "lilu_reference_sha256": LILU_BINARY_SHA256,
        "resources_sha256": {
            filename: hashlib.sha256((codec / filename).read_bytes()).hexdigest()
            for filename in ("layout126.xml.zlib", "platforms126.xml.zlib")
        },
        "profile": info["CS4208ExperimentalProfile"],
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\nSTATIC CHECKS PASSED: {contents.parent}\nSHA256: {digest}")
    print("NOT installed, loaded, signed or hardware-tested. Audio has not been verified.")


if __name__ == "__main__":
    try:
        build()
    except (BuildError, OSError, ValueError, KeyError, IndexError,
            zlib.error, plistlib.InvalidFileException, subprocess.CalledProcessError) as error:
        print(f"BUILD FAILED: {error}", file=sys.stderr)
        sys.exit(1)
