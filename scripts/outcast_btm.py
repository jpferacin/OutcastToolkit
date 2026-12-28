#!/usr/bin/env python3
"""Convert original Outcast BTM textures to PNG using OCLF palette logic.

Examples:
  python outcast_btm.py tem_v100.btm
  python outcast_btm.py tem_v100.btm --layer 1
  python outcast_btm.py 11.pak.extracted -o png --recursive
"""
import argparse
import struct
import sys
from pathlib import Path
from PIL import Image

BTM_ID = 0x04023750


def decode(path, layer=0):
    b = path.read_bytes()
    if len(b) < 56:
        raise ValueError('Truncated BTM header')
    header = struct.unpack_from('<14I', b)
    signature, type_id = header[:2]
    width, height, layers, image_size = header[9:13]
    file_size = header[6]
    if signature != 0x6e71 or type_id != BTM_ID:
        raise ValueError('Not an Outcast BTM')
    if not 0 < width <= 16384 or not 0 < height <= 16384 or not 1 <= layers <= 16:
        raise ValueError('Invalid BTM dimensions or layers')
    if image_size != width * height * layers:
        raise ValueError('Unsupported BTM image layout or mipmapped data')
    if layer < 0 or layer >= layers:
        raise ValueError(f'Layer {layer} not available (0..{layers-1})')
    data_end = 56 + image_size
    if data_end > len(b) or file_size > len(b):
        raise ValueError('Truncated BTM image data')
    pixels = b[56 + layer:data_end:layers]
    if len(pixels) != width * height:
        raise ValueError('Invalid interleaved pixel count')
    # OCLF: if a PLT structure follows the pixel array, read its 56-byte
    # header and 12-byte TPLTColor entries (unknown, unknown, dwRGB).
    palette = None
    if data_end < file_size:
        if data_end + 56 > file_size:
            raise ValueError('Truncated PLT header')
        ph = struct.unpack_from('<14I', b, data_end)
        if ph[0] != 0x6e71:
            raise ValueError('Unexpected embedded palette signature')
        count = ph[13]
        if not 1 <= count <= 65536 or data_end + 56 + count * 12 > file_size:
            raise ValueError('Invalid embedded palette length')
        palette = []
        for i in range(count):
            raw = struct.unpack_from('<I', b, data_end + 56 + i*12 + 8)[0]
            # OCLF pltfile.cpp swaps red/blue; output equivalent RGB components.
            palette.append((raw & 255, (raw >> 8) & 255, (raw >> 16) & 255))
    if layer == 0 and palette is not None:
        if max(pixels, default=0) >= len(palette):
            raise ValueError('Pixel index exceeds palette length')
        image = Image.frombytes('P', (width, height), pixels)
        flat = [component for color in palette[:256] for component in color]
        image.putpalette(flat + [0] * (768 - len(flat)))
        return image.convert('RGB'), layers, bool(palette)
    return Image.frombytes('L', (width, height), pixels), layers, bool(palette)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('input', type=Path)
    parser.add_argument('-o', '--output', type=Path, help='Output folder')
    parser.add_argument('--recursive', action='store_true')
    parser.add_argument('--layer', type=int, default=0, help='Layer index, default 0')
    parser.add_argument('--overwrite', action='store_true')
    args = parser.parse_args()
    if args.input.is_file():
        files = [args.input]
    elif args.input.is_dir():
        iterator = args.input.rglob('*') if args.recursive else args.input.iterdir()
        files = sorted(f for f in iterator if f.is_file() and f.name.lower().endswith(('.btm', '.btm.docx')))
    else:
        parser.error('Input not found')
    if not files:
        parser.error('No BTM files found')
    ok = skipped = failed = 0
    for file in files:
        name = file.name[:-5] if file.name.lower().endswith('.docx') else file.name
        relative = file.parent.relative_to(args.input) if args.input.is_dir() else Path()
        suffix = f'_layer{args.layer}' if args.layer else ''
        output = (args.output / relative if args.output else file.parent) / (Path(name).stem + suffix + '.png')
        if output.exists() and not args.overwrite:
            print(f'SKIP {output} exists'); skipped += 1; continue
        try:
            image, layers, has_palette = decode(file, args.layer)
            output.parent.mkdir(parents=True, exist_ok=True)
            image.save(output)
            ok += 1
            print(f'OK {file.name} -> {output} ({image.width}x{image.height}, {layers} layers, palette={has_palette})')
        except Exception as exc:
            failed += 1
            print(f'FAIL {file}: {exc}', file=sys.stderr)
    print(f'Finished: {ok} converted, {skipped} skipped, {failed} failed')
    return int(failed > 0)

if __name__ == '__main__':
    sys.exit(main())

