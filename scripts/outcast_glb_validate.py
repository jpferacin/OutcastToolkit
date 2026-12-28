"""Validate an Outcast skinned GLB and report missing geometry."""
import argparse
import json
import struct
from pathlib import Path


def validate(path):
    raw = Path(path).read_bytes()
    if len(raw) < 20 or raw[:4] != b'glTF':
        raise ValueError('Not a GLB file')
    magic, version, total = struct.unpack_from('<4sII', raw)
    if version != 2 or total != len(raw):
        raise ValueError('Invalid GLB header or length')
    size, kind = struct.unpack_from('<I4s', raw, 12)
    if kind != b'JSON' or 20 + size > len(raw):
        raise ValueError('Missing or truncated JSON chunk')
    doc = json.loads(raw[20:20+size])
    meshes = doc.get('meshes', [])
    nodes = doc.get('nodes', [])
    skins = doc.get('skins', [])
    animations = doc.get('animations', [])
    mesh_nodes = [(i, n.get('name'), n['mesh'], n.get('skin')) for i,n in enumerate(nodes) if 'mesh' in n]
    primitives = sum(len(m.get('primitives', [])) for m in meshes)
    print(f'File: {path}\nMeshes: {len(meshes)}\nPrimitives: {primitives}\nSkins: {len(skins)}\nNodes: {len(nodes)}\nAnimations: {len(animations)}\nMesh nodes: {mesh_nodes}')
    if not meshes or not primitives or not mesh_nodes:
        raise ValueError('FAIL: no usable mesh geometry linked to a node')
    if not any(n.get('skin') is not None for n in nodes if 'mesh' in n):
        raise ValueError('FAIL: mesh node is not bound to a skin')
    for mesh in meshes:
        for prim in mesh.get('primitives', []):
            attrs = prim.get('attributes', {})
            missing = {'POSITION','JOINTS_0','WEIGHTS_0'} - set(attrs)
            if missing:
                raise ValueError(f'FAIL: missing skinned attributes: {sorted(missing)}')
    print('PASS: skinned mesh is present (visual correctness not verified)')


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('glb', type=Path)
    a=p.parse_args()
    validate(a.glb)
