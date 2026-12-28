#!/usr/bin/env python3
"""Outcast (1999) PAK extractor using PKWARE DCL / pwexplode.

Examples:
    python outcast_pak.py list ffeedback.pak
    python outcast_pak.py extract ffeedback.pak
    python outcast_pak.py extract ffeedback.pak -o extracted --file aquarex_step.frc
    python outcast_pak.py extract ffeedback.pak --overwrite
"""

import argparse
import dataclasses
import re
import struct
import sys
from pathlib import Path, PurePosixPath


class PakError(Exception):
    """Invalid or unsupported PAK data."""


@dataclasses.dataclass(frozen=True)
class Entry:
    name: str
    offset: int
    compressed_size: int
    original_size: int


def read_u32(data: bytes, offset: int) -> int:
    if offset + 4 > len(data):
        raise PakError(f"Truncated 32-bit value at 0x{offset:X}")
    return struct.unpack_from("<I", data, offset)[0]


def parse_pak(data: bytes) -> tuple[tuple[int, int, int, int], list[Entry]]:
    if len(data) < 24:
        raise PakError("PAK is too small")
    header = struct.unpack_from("<4I", data)
    count = read_u32(data, 16)
    if not 1 <= count <= 100000:
        raise PakError(f"Unreasonable file count: {count}")
    pos = 20
    entries = []
    for i in range(count):
        length = read_u32(data, pos)
        pos += 4
        if not 1 <= length <= 1024 or pos + length + 12 > len(data):
            raise PakError(f"Invalid name length for entry {i}: {length}")
        try:
            name = data[pos:pos + length].decode("ascii")
        except UnicodeDecodeError as exc:
            raise PakError(f"Non-ASCII filename in entry {i}") from exc
        pos += length
        offset, packed, original = struct.unpack_from("<3I", data, pos)
        pos += 12
        if offset + packed > len(data):
            raise PakError(f"Entry {i} ({name}) exceeds archive bounds")
        entries.append(Entry(name, offset, packed, original))
    for entry in entries:
        if entry.offset < pos:
            raise PakError(f"Entry {entry.name} overlaps directory (ends at 0x{pos:X})")
    spans = sorted((e.offset, e.offset + e.compressed_size, e.name) for e in entries)
    for previous, current in zip(spans, spans[1:]):
        if previous[1] > current[0]:
            raise PakError(f"Overlapping data: {previous[2]} and {current[2]}")
    return header, entries


def safe_relative_name(name: str) -> Path:
    # Treat DOS separators as path separators, but refuse traversal and absolute paths.
    name = name.replace("\\", "/")
    path = PurePosixPath(name)
    if (not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name)
            or any(part in ("", ".", "..") for part in name.split("/"))
            or any("\x00" in part or ":" in part for part in path.parts)):
        raise PakError(f"Unsafe resource name: {name!r}")
    return Path(*path.parts)


def extract(data: bytes, entries: list[Entry], output_dir: Path,
            requested: str | None, overwrite: bool, max_output: int, archive_mode: int) -> int:
    pwexplode = None
    if archive_mode != 3:
        try:
            import pwexplode
        except ImportError as exc:
            raise PakError("pwexplode is missing; install with: "
                           "python -m pip install git+https://github.com/Schallaven/pwexplode.git") from exc
    selected = [e for e in entries if requested is None or e.name.lower() == requested.lower()]
    if not selected:
        raise PakError(f"Resource not found: {requested}")
    succeeded = 0
    failed = 0
    for i, entry in enumerate(selected, 1):
        try:
            rel = safe_relative_name(entry.name)
            if entry.original_size > max_output:
                raise PakError(f"Expected output exceeds --max-size ({max_output} bytes)")
            destination = output_dir / rel
            if destination.exists() and not overwrite:
                print(f"[{i}/{len(selected)}] SKIP {entry.name}: already exists")
                continue
            if destination.exists() and destination.is_symlink():
                raise PakError("Refusing to overwrite a symlink")
            # Reject existing symlinked parent directories.
            parent = destination.parent
            probe = parent
            while probe != probe.parent:
                if probe.is_symlink():
                    raise PakError("Refusing output through a symlinked directory")
                probe = probe.parent
            packed = data[entry.offset:entry.offset + entry.compressed_size]
            if archive_mode == 3:
                # Observed voicesgen.pak mode. No PKWARE decoding: bytes appear
                # to be original SFX data, whose own payload is GSM-compressed.
                if entry.compressed_size != entry.original_size:
                    raise PakError("mode 3 raw-size mismatch; unsupported variant")
                result = packed
            else:
                # Also recognize raw entries in mixed archives if metadata
                # agrees and the embedded format has a known signature.
                raw_sfx = (packed.startswith(bytes.fromhex("32 54 76 98"))
                           and entry.compressed_size == entry.original_size)
                if raw_sfx:
                    result = packed
                else:
                    result = pwexplode.explode(packed)
            if len(result) != entry.original_size:
                raise PakError(f"size mismatch: expected {entry.original_size}, got {len(result)}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            if overwrite:
                destination.write_bytes(result)
            else:
                with destination.open("xb") as out:
                    out.write(result)
            succeeded += 1
            print(f"[{i}/{len(selected)}] OK   {entry.name}: "
                  f"{entry.compressed_size} -> {len(result)} bytes")
        except Exception as exc:
            failed += 1
            print(f"[{i}/{len(selected)}] FAIL {entry.name}: {exc}", file=sys.stderr)
    print(f"Finished: {succeeded} extracted, {failed} failed, "
          f"{len(selected) - succeeded - failed} skipped")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list", help="List files in a PAK")
    listing.add_argument("pak", type=Path)
    extracting = sub.add_parser("extract", help="Decompress resources from a PAK")
    extracting.add_argument("pak", type=Path)
    extracting.add_argument("-o", "--output", type=Path, default=None, help="Output directory (default: <pak>.extracted)")
    extracting.add_argument("--file", help="Extract only this resource (case-insensitive)")
    extracting.add_argument("--overwrite", action="store_true", help="Overwrite existing files")
    extracting.add_argument("--max-size", type=int, default=256 * 1024 * 1024,
                            help="Maximum expected uncompressed size per resource in bytes")
    args = parser.parse_args()
    try:
        data = args.pak.read_bytes()
        header, entries = parse_pak(data)
        print(f"PAK: {args.pak} ({len(data):,} bytes)")
        print(f"Header: {' '.join(f'0x{x:08X}' for x in header)}")
        print(f"Resources: {len(entries)}")
        if args.command == "list":
            print(f"{'Offset':>10} {'Packed':>10} {'Original':>10} Name")
            for e in entries:
                print(f"0x{e.offset:08X} {e.compressed_size:10,} {e.original_size:10,} {e.name}")
            return 0
        if args.max_size < 0:
            raise PakError("--max-size must not be negative")
        output = args.output if args.output is not None else args.pak.with_name(args.pak.name + ".extracted")
        return extract(data, entries, output, args.file, args.overwrite, args.max_size, header[3])
    except (OSError, PakError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
