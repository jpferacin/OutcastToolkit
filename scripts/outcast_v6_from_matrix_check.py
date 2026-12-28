"""Compare literal OCLF OCQuat::from_matrix against SciPy for Marion bind matrices."""
import math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from outcast_amh_v3 import decode_skeleton


def oclf_from_matrix(m):
    m = np.asarray(m, float)[:3, :3]
    xx, yy, zz = m[0,0], m[1,1], m[2,2]
    qs2 = .25 * (xx + yy + zz + 1)
    qx2 = qs2 - .5 * (yy + xx)
    qy2 = qs2 - .5 * (zz + xx)
    qz2 = qs2 - .5 * (zz + yy)
    n = (0 if qs2 > qz2 else 3) if qs2 > qy2 and qs2 > qx2 else (
        (2 if qy2 > qz2 else 3) if qs2 > qx2 else
        ((1 if qx2 > qz2 else 3) if qx2 > qy2 else (2 if qy2 > qz2 else 3)))
    # Preserve the actual source's component formulas, including its unusual cases.
    if n == 0:
        s = math.sqrt(qs2); t = .25/s
        i, j, k = (m[1,0]-m[0,1])*t, (m[0,2]-m[2,0])*t, (m[2,1]-m[1,2])*t
    elif n == 1:
        i = math.sqrt(qx2); t = .25/i
        s, j, k = (m[1,0]-m[0,1])*t, (m[2,1]+m[1,2])*t, (m[2,0]+m[0,2])*t
    elif n == 2:
        j = math.sqrt(qy2); t = .25/j
        s, k, i = (m[0,2]-m[2,0])*t, (m[1,0]+m[0,1])*t, (m[1,2]+m[2,1])*t
    else:
        k = math.sqrt(qz2); t = .25/k
        s, i, j = (m[2,1]-m[1,2])*t, (m[0,2]+m[2,0])*t, (m[0,1]+m[1,0])*t
    q = np.array([i,j,k,s],float)
    mag = np.linalg.norm(q)
    if mag == 0: raise ValueError('Zero quaternion')
    return q / (mag if s >= 0 else -mag)


def main():
    data = Path('mesh.pak.extracted/x_marion.amh').read_bytes()
    _, limbs, joints = decode_skeleton(data)
    for limb, joint in zip(limbs, joints):
        kind, _, _, _, bind, _ = limb
        if kind >> 1 != 1: continue
        a = oclf_from_matrix(bind)
        b = Rotation.from_matrix(bind).as_quat()
        diff = min(np.linalg.norm(a-b), np.linalg.norm(a+b))
        print(f'{joint[0]:15s} OCLF/SciPy quaternion difference={diff:.9g}')

if __name__ == '__main__': main()
