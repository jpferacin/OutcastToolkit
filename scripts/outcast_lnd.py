"""Outcast LND resource-reference inventory (first-pass analyzer).
Scans identifiable COCStr-like tile references; does not reconstruct tile grid.
No third-party dependencies. Python 3.9+.
"""
import argparse
import csv
import re
import struct
from collections import Counter
from pathlib import Path

TILE = re.compile(rb'(?:PFlatTile|PVoxelTile|PTexturedVoxelTile)\x00{0,8}.{0,12}?([A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]{1,64})', re.DOTALL)
WORDS = re.compile(rb'[A-Za-z][A-Za-z0-9_]{3,80}')
TYPES = {'PFlatTile', 'PVoxelTile', 'PTexturedVoxelTile'}

def read_lnd(path):
    data = path.read_bytes()
    if len(data) < 40 or struct.unpack_from('<I', data)[0] != 0x6e71:
        raise ValueError('Not a recognized Outcast LND header')
    words = [(m.start(), m.group().decode('ascii')) for m in WORDS.finditer(data)]
    # Associate tile-type strings with their following name within a small record.
    records = []
    for i, (offset, value) in enumerate(words[:-1]):
        if value not in TYPES:
            continue
        name_offset, name = words[i + 1]
        if name_offset - (offset + len(value)) > 48 or '_' not in name:
            continue
        first_underscore = name.find('_')
        texture = name[:first_underscore + 1] + 'v' + name[first_underscore + 2:] + '.btm' if first_underscore + 1 < len(name) else ''
        records.append({'offset': f'0x{offset:08X}', 'tile_type': value, 'tile_name': name, 'texture': texture})
    skies = [(offset, value) for offset, value in words if value.lower().endswith('_sky')]
    return data, records, skies

def main():
    parser = argparse.ArgumentParser(description='Inventory Outcast .LND tile and sky references')
    parser.add_argument('source', type=Path, help='LND file or folder')
    parser.add_argument('-o', '--output', type=Path, help='CSV output folder (default: alongside source)')
    parser.add_argument('--recursive', action='store_true')
    args = parser.parse_args()
    if args.source.is_file():
        files = [args.source]
    elif args.source.is_dir():
        files = sorted(f for f in (args.source.rglob('*') if args.recursive else args.source.iterdir()) if f.is_file() and f.suffix.lower() == '.lnd')
    else:
        parser.error('Source not found')
    errors = 0
    for file in files:
        try:
            data, records, skies = read_lnd(file)
            print(f'\nLandscape: {file.name} ({len(data):,} bytes)')
            print('Sky candidates:', ', '.join(f'{s}.btm @ 0x{o:X}' for o, s in skies) or '(none found)')
            print(f'Tile references detected: {len(records)}; unique names: {len(set(r["tile_name"] for r in records))}')
            print('Tile types:', dict(Counter(r['tile_type'] for r in records)))
            print('Unique textures:', len(set(r['texture'] for r in records)))
            dest = (args.output or file.parent) / (file.stem.replace('.lnd', '') + '_tiles.csv')
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('w', newline='', encoding='utf-8-sig') as output:
                writer = csv.DictWriter(output, fieldnames=['offset', 'tile_type', 'tile_name', 'texture'])
                writer.writeheader(); writer.writerows(records)
            print('CSV:', dest)
            print('Note: text-record scan; grid positions, map dimensions and elevation are not decoded.')
        except (OSError, ValueError) as exc:
            print(f'FAIL {file}: {exc}'); errors += 1
    return bool(errors)

if __name__ == '__main__':
    raise SystemExit(main())
