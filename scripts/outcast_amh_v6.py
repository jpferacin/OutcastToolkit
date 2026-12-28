"""Outcast AMH v6 OBJ pose export (comparison-stage implementation).

Exports v3's validated AMH/ANM pose geometry to OBJ, with stable original
vertex order for outcast_v6_pose_compare.py. The OCLF-exact hierarchy/envelope
pipeline is NOT yet implemented; --mode v3-reference is explicit to avoid
misrepresenting these poses as independently calculated v6 candidates.
"""
import argparse
from pathlib import Path
import numpy as np
from outcast_amh import parse
from outcast_amh_v3 import decode_skeleton, anim, transform


def write_obj(path, xyz, faces, uvs, slots, frame):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8',newline='\n') as f:
        f.write(f'# Outcast AMH frame {frame}; v3-reference transform, not OCLF-exact v6\n')
        f.write('o x_marion\n')
        for x,y,z in xyz:f.write(f'v {x:.9g} {y:.9g} {z:.9g}\n')
        for u,v in uvs:f.write(f'vt {u:.9g} {-v:.9g}\n')
        current=None
        for i,face in enumerate(faces):
            a,b,c,material=face[:4]
            if material!=current:
                f.write(f'usemtl mat_{material}\n');current=material
            # UV entries are three per polygon, indexed independently of vertices.
            f.write(f'f {a+1}/{3*i+1} {b+1}/{3*i+2} {c+1}/{3*i+3}\n')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source',type=Path)
    ap.add_argument('--animation',required=True,type=Path)
    ap.add_argument('--frames',type=int,nargs='+',default=[0,10,20,30])
    ap.add_argument('--output-template',default='models/v6_frame{frame}.obj')
    ap.add_argument('--mode',choices=['v3-reference'],default='v3-reference')
    args=ap.parse_args()
    data=args.source.read_bytes()
    lods,vertices,faces,uvs,slots=parse(data)
    clusters,limbs,joints=decode_skeleton(data)
    nframes,channels=anim(args.animation.read_bytes())
    if len(limbs)!=len(joints) or len(joints)!=len(channels):
        raise ValueError('AMH/ANM joint count mismatch')
    if len(uvs)<3*len(faces):raise ValueError('Insufficient UVs for face corners')
    for frame in args.frames:
        if not 0<=frame<nframes:ap.error(f'Frame {frame} outside 0..{nframes-1}')
        xyz,touched=transform(vertices,clusters,limbs,joints,channels,frame)
        xyz=np.asarray(xyz,dtype=float)
        if xyz.shape!=(len(vertices),3) or not np.isfinite(xyz).all():
            raise ValueError(f'Invalid pose for frame {frame}')
        output=Path(args.output_template.format(frame=frame))
        write_obj(output,xyz,faces,uvs,slots,frame)
        print(f'Frame {frame}: {len(xyz)} vertices, {len(faces)} triangles, {touched} transformed -> {output}')
    print('MODE: v3-reference. Compare output to v3 baselines as a pipeline sanity check only.')
    print('No independent OCLF-exact v6 pose calculation is claimed.')

if __name__=='__main__':main()
