#!/usr/bin/env python3
"""Inspect kernel collection symbols/instructions offline; never attach to a process."""

import argparse
import mmap
import struct
import subprocess
import tempfile
from pathlib import Path

COLLECTION = Path("/System/Library/KernelCollections/SystemKernelExtensions.kc")


def commands(data, offset):
    if struct.unpack_from("<I", data, offset)[0] != 0xFEEDFACF:
        raise ValueError("Expected a 64-bit Mach-O header")
    position = offset + 32
    for _ in range(struct.unpack_from("<I", data, offset + 16)[0]):
        command, size = struct.unpack_from("<II", data, position)
        if size < 8 or position + size > len(data):
            raise ValueError("Invalid load command")
        yield command, position, size
        position += size


def inspect(pattern, disassemble, max_bytes=768,
            bundle_id="com.apple.driver.AppleHDA"):
    with COLLECTION.open("rb") as stream, mmap.mmap(
            stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        offset = None
        for command, position, size in commands(data, 0):
            if command != 0x80000035:
                continue
            _, entry, name, _ = struct.unpack_from("<QQII", data, position + 8)
            identifier = data[position + name:position + size].split(b"\0")[0]
            if identifier == bundle_id.encode():
                offset = entry
                break
        if offset is None:
            raise ValueError(f"{bundle_id} not found")
        segments, symbols = [], {}
        for command, position, _ in commands(data, offset):
            if command == 0x19:
                name, vm, _, fileoff, filesize = struct.unpack_from(
                    "<16sQQQQ", data, position + 8)
                segments.append((vm, filesize, fileoff, name.rstrip(b"\0")))
            if command == 2:
                symoff, count, stroff, strsize = struct.unpack_from(
                    "<IIII", data, position + 8)
                strings = data[stroff:stroff + strsize]
                for i in range(count):
                    index, kind, _, _, value = struct.unpack_from(
                        "<IBBHQ", data, symoff + i * 16)
                    if index and not kind & 0xE0 and kind & 0x0E:
                        end = strings.index(b"\0", index)
                        symbols[strings[index:end].decode()] = value
        matches = [(name, value) for name, value in symbols.items()
                   if pattern.lower() in name.lower()]
        if not matches:
            raise ValueError("No matching symbols")
        if disassemble and len(matches) != 1:
            raise ValueError("Disassembly requires one exact/unambiguous symbol")
        for name, value in matches:
            print(hex(value), name, flush=True)
            if not disassemble:
                continue
            start = value & ~0xFFF
            raw = None
            for vm, filesize, fileoff, segment in segments:
                if segment == b"__TEXT" and vm <= start < vm + filesize:
                    size = min(0x2000, vm + filesize - start)
                    raw = data[fileoff + start - vm:fileoff + start - vm + size]
                    break
            if raw is None:
                raise ValueError("Symbol not in mapped __TEXT")
            header = struct.pack("<IIIIIIII", 0xFEEDFACF, 0x1000007, 3,
                                 2, 1, 152, 0, 0)
            segment = struct.pack("<II16sQQQQIIII", 0x19, 152, b"__TEXT",
                                  start, size, 4096, size, 7, 5, 1, 0)
            section = struct.pack("<16s16sQQIIIIIIII", b"__text", b"__TEXT",
                                  start, size, 4096, 4, 0, 0, 0x80000400, 0, 0, 0)
            following = sorted(v for v in symbols.values() if value < v < start + size)
            end = min(following[0] if following else start + size, value + max_bytes)
            with tempfile.TemporaryDirectory(prefix="cs4208-native-trace-") as tmp:
                path = Path(tmp) / "text.macho"
                path.write_bytes((header + segment + section).ljust(4096, b"\0") + raw)
                result = subprocess.run(
                    ["lldb", "--batch", "-o", f"target create {path}", "-o",
                     f"disassemble --start-address {value} --end-address {end}"],
                    check=True, text=True, stdout=subprocess.PIPE)
                print(result.stdout)
                for target, address in sorted(symbols.items(), key=lambda item: item[1]):
                    if hex(address) in result.stdout and address != value:
                        print("REFERENCED SYMBOL:", hex(address), target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbol_substring")
    parser.add_argument("--disassemble", action="store_true")
    parser.add_argument("--bundle-id", default="com.apple.driver.AppleHDA",
                        help="Kernel collection bundle to inspect offline")
    parser.add_argument("--max-bytes", type=int, default=768, choices=range(1, 4097),
                        metavar="1..4096")
    args = parser.parse_args()
    inspect(args.symbol_substring, args.disassemble, args.max_bytes, args.bundle_id)
