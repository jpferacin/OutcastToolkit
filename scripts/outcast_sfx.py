#!/usr/bin/env python3
"""Convert original Outcast (1999) .sfx files to WAV using FFmpeg.

Examples:
    python outcast_sfx.py a_fireplace.sfx
    python outcast_sfx.py a_fireplace.sfx.docx
    python outcast_sfx.py "C:\\OutcastExtracted" -o "C:\\OutcastWav" --recursive
    python outcast_sfx.py . --recursive --overwrite
"""
import argparse
import shutil
import struct
import subprocess
import sys
from pathlib import Path

SIGNATURE = 0x98765432


def find_files(path: Path, recursive: bool):
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise ValueError(f"Not a file or directory: {path}")
    iterator = path.rglob('*') if recursive else path.iterdir()
    return sorted(p for p in iterator if p.is_file() and p.name.lower().endswith(('.sfx', '.sfx.docx')))


def convert(source: Path, destination: Path, ffmpeg: str, overwrite: bool):
    with source.open('rb') as f:
        header = f.read(20)
    if len(header) != 20:
        raise ValueError('SFX header is truncated')
    magic, channels, factor, data_size, sample_rate = struct.unpack('<IIfII', header)
    if magic != SIGNATURE:
        raise ValueError(f'Invalid SFX signature: 0x{magic:08X}')
    if channels != 1 or not 0 < sample_rate <= 192000:
        raise ValueError(f'Unexpected audio parameters: channels={channels}, rate={sample_rate}')
    if data_size != source.stat().st_size - 20:
        raise ValueError('SFX audio size does not match the file size')
    if data_size % 33:
        raise ValueError('GSM payload length is not a multiple of 33 bytes')
    if destination.exists() and not overwrite:
        print(f'SKIP {destination} already exists')
        return 'skipped'
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Feed raw GSM data to FFmpeg without creating temporary files.
    with source.open('rb') as f:
        f.seek(20)
        payload = f.read()
    command = [ffmpeg, '-hide_banner', '-loglevel', 'error',
               '-y' if overwrite else '-n', '-f', 'gsm', '-ar', str(sample_rate),
               '-i', 'pipe:0', '-ac', '1', '-c:a', 'pcm_s16le', str(destination)]
    proc = subprocess.run(command, input=payload, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    if proc.returncode:
        destination.unlink(missing_ok=True)
        raise RuntimeError(proc.stderr.decode(errors='replace').strip() or f'FFmpeg exit {proc.returncode}')
    print(f'OK   {source.name} -> {destination} ({sample_rate} Hz, GSM -> PCM WAV)')
    return 'converted'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('input', type=Path, help='An .sfx file or a directory')
    parser.add_argument('-o', '--output', type=Path, help='Output folder (default: alongside source)')
    parser.add_argument('--recursive', action='store_true', help='Search subfolders')
    parser.add_argument('--overwrite', action='store_true', help='Replace existing WAV files')
    args = parser.parse_args()
    ffmpeg = shutil.which('ffmpeg')
    if ffmpeg is None:
        parser.error('FFmpeg not found on PATH. Install FFmpeg and restart your terminal.')
    try:
        files = find_files(args.input, args.recursive)
    except ValueError as exc:
        parser.error(str(exc))
    if not files:
        parser.error('No .sfx files found')
    ok = skipped = failed = 0
    for file in files:
        try:
            name = file.name
            if name.lower().endswith('.docx'):
                name = name[:-5]
            wav_name = Path(name).with_suffix('.wav').name
            if args.output:
                relative_dir = file.parent.relative_to(args.input) if args.input.is_dir() else Path()
                destination = args.output / relative_dir / wav_name
            else:
                destination = file.with_name(wav_name)
            result = convert(file, destination, ffmpeg, args.overwrite)
            if result == 'skipped':
                skipped += 1
            else:
                ok += 1
        except (OSError, ValueError, RuntimeError) as exc:
            failed += 1
            print(f'FAIL {file}: {exc}', file=sys.stderr)
    print(f'Finished: {ok} converted, {skipped} skipped, {failed} failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
