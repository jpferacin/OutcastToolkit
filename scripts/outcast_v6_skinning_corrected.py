"""Independent OCLF-style AMH pose evaluator, using existing binary decoders.

This is a single-animation, integer-frame comparison implementation. It does
not claim bit-exact correspondence with compiled OCLF or Blender skinning.
"""
import argparse
from pathlib import Path
import numpy as np
from outcast_amh import parse
from outcast_amh_v3 import anim, decode_skeleton
from outcast_v6_ocmath import (identity, from_vector, from_euler,
    multiply, apply, quat_from_euler, quat_multiply, quat_to_matrix, sscale)


def pose(vertices, clusters, limbs, joints, channels, frame):
    if not (len(limbs) == len(joints) == len(channels)):
        raise ValueError('Joint counts differ')
    source = np.asarray(vertices, dtype=float)
    output = source.copy()
    matrices = {0: identity()}
    bone_stack = {0: np.zeros(3)}
    touched = np.zeros(len(source), dtype=bool)
    for i, (limb, model_joint, channel) in enumerate(zip(limbs, joints, channels)):
        kind, count, start, position, bind, pivot = limb
        name, index = model_joint
        if index < 1 or index-1 not in matrices:
            raise ValueError(f'Invalid hierarchy at {i} {name}: {index}')
        parent = matrices[index-1]
        pos = np.asarray(position, dtype=float)
        bone = pos - bone_stack[index-1]
        bone_stack[index] = pos
        _, mask, rows = channel
        angles = []
        for axis in range(3):
            values = rows[0][axis]
            value = values[frame] if frame < len(values) else (values[0] if values else 0)
            angles.append(value * 9.58752621833e-05 if mask & (1 << axis) else 0.0)
        yaw, pitch, roll = angles
        rotation = from_euler(yaw, pitch, roll)
        q = quat_from_euler(yaw, pitch, roll)
        matrices[index] = multiply(multiply(parent, from_vector(bone)), rotation)
        if kind >> 1 == 1:
            # decode_skeleton already transposes mRot as in OCLF's RenderAMH.
            bind4 = identity()
            bind4[:3, :3] = bind
            # OCLF: q = from_matrix(bind4) * q. The current math module
            # does not implement from_matrix; derive qbind from the 3x3
            # matrix using scipy (only for this special bind rotation).
            from outcast_v6_from_matrix_check import oclf_from_matrix
            qb = oclf_from_matrix(bind)
            q = quat_multiply(qb, q)
            bone = bone + np.asarray(pivot, dtype=float)
            rotation = multiply(rotation, bind4)
        cmin = multiply(parent, from_vector(bone))
        env = multiply(cmin, rotation)
        for j in range(start, start+count):
            if j >= len(clusters):
                raise ValueError(f'Cluster index {j} out of bounds')
            _, _, vc, vi, envelope = clusters[j]
            if vi+vc > len(source):
                raise ValueError(f'Cluster {j} vertex range invalid')
            if np.any(touched[vi:vi+vc]):
                raise ValueError(f'Overlapping cluster at {j}')
            matrix = multiply(cmin, quat_to_matrix(sscale(q, envelope))) if envelope < .8 else env
            output[vi:vi+vc] = (matrix[:3,:3] @ source[vi:vi+vc].T).T + matrix[:3,3]
            touched[vi:vi+vc] = True
    if not np.isfinite(output).all():
        raise ValueError('Nonfinite pose')
    return output, int(touched.sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--animation', required=True, type=Path)
    parser.add_argument('--frames', nargs='+', type=int, default=[0,10,20,30])
    parser.add_argument('--output-template', default='models/v6_oclf_frame{frame}.obj')
    args = parser.parse_args()
    from outcast_amh_v6 import write_obj
    raw = args.source.read_bytes()
    _, vertices, faces, uvs, slots = parse(raw)
    clusters, limbs, joints = decode_skeleton(raw)
    frames, channels = anim(args.animation.read_bytes())
    for frame in args.frames:
        if frame < 0 or frame >= frames:
            parser.error(f'Frame {frame} outside 0..{frames-1}')
        xyz, count = pose(vertices, clusters, limbs, joints, channels, frame)
        path = Path(args.output_template.format(frame=frame))
        # Existing v6 OBJ writer expects coordinates in native AMH units.
        write_obj(path, xyz, faces, uvs, slots, frame)
        print(f'Frame {frame}: {len(xyz)} vertices, {count} transformed -> {path}')
    print('MODE: independent OCLF-style candidate; C++ equivalence not verified.')

if __name__ == '__main__':
    main()
