"""Literal Python port of selected OCLF OC_data/OCMath.cpp operations.

OCMtx uses column vectors and translation in column 4 (unlike xmath/XMat4).
Quaternion layout is (i,j,k,s). Angles for from_euler are RADIANS.
Source-faithful quirks are retained in quat_to_matrix; do not silently fix them.
"""
import math
import numpy as np


def identity():
    return np.eye(4, dtype=float)


def from_vector(v):
    m=identity(); m[:3,3]=np.asarray(v,float); return m


def apply(m, p):
    m=np.asarray(m,float); p=np.asarray(p,float)
    return m[:3,:3] @ p + m[:3,3]


def multiply(m,n):
    """OCMtx::operator*: affine matrix composition m*n."""
    return np.asarray(m,float) @ np.asarray(n,float)


def from_euler(yaw,pitch,roll):
    """Literal OCMtx::from_euler (including swapped sr/cr naming)."""
    sy,cy=math.sin(yaw),math.cos(yaw)
    sp,cp=math.sin(pitch),math.cos(pitch)
    sr,cr=math.cos(roll),math.sin(roll)
    spsy,spcy=sp*sy,sp*cy
    m=identity()
    m[:3,:3]=[[sr*cp, sr*spsy-cr*cy, sr*spcy+cr*sy],
              [cr*cp, cr*spsy+sr*cy, cr*spcy-sr*sy],
              [-sp, cp*sy, cp*cy]]
    return m


def quat_multiply(q,p):
    i,j,k,s=map(float,q); I,J,K,S=map(float,p)
    return np.array([s*I+S*i+j*K-k*J,
                     s*J+S*j+k*I-i*K,
                     s*K+S*k+i*J-j*I,
                     s*S-(i*I+j*J+k*K)],float)


def quat_from_euler(yaw,pitch,roll):
    hy,hp,hr=yaw/2,pitch/2,roll/2
    cy,cp,cr=math.cos(hy),math.cos(hp),math.cos(hr)
    sy,sp,sr=math.sin(hy),math.sin(hp),math.sin(hr)
    return np.array([sr*cp*cy-cr*sp*sy,
                     cr*sp*cy+sr*cp*sy,
                     cr*cp*sy-sr*sp*cy,
                     cr*cp*cy+sr*sp*sy],float)


def sscale(q,t):
    """Literal OCQuat::sscale: spherical scaling from identity to q."""
    i,j,k,s=map(float,q)
    cosphi=-s if s<0 else s
    flip=s<0
    if 1.0-cosphi < 1e-8:
        return np.array([i,j,k,s],float)
    phi=math.acos(cosphi)
    inv=1.0/math.sin(phi)
    k0=math.sin((1.0-t)*phi)*inv
    k1=math.sin(t*phi)*inv
    if flip:k1=-k1
    return np.array([i*k1,j*k1,k*k1,s*k1+k0],float)


def quat_to_matrix(q):
    """Literal OCQuat::to_matrix; preserves its nonstandard element assignments."""
    x,y,z,w=map(float,q)
    mag=math.sqrt(x*x+y*y+z*z+w*w)
    if mag==0:raise ValueError('Zero quaternion')
    S=2.0/mag
    xs,ys,zs=x*S,y*S,z*S
    wx,wy,wz=w*xs,w*ys,w*zs
    xx,xy,xz=x*xs,x*ys,x*zs
    yy,yz,zz=y*ys,y*zs,z*zs
    m=identity()
    # Preserve assignments exactly as in OC_data/OCMath.cpp.
    m[2,2]=1-yy-zz; m[2,1]=xy+wz; m[2,0]=xz-wy
    m[1,2]=xy-wz; m[1,1]=1-xx-zz; m[1,0]=yz+wx
    m[0,2]=xz+wy; m[0,1]=yz-wx; m[0,0]=1-xx-yy
    return m


def test():
    I=identity()
    assert np.allclose(apply(from_vector([2,3,4]),[1,2,3]),[3,5,7])
    assert np.allclose(multiply(from_vector([1,0,0]),from_vector([0,2,0])),from_vector([1,2,0]))
    assert np.allclose(from_euler(0,0,0),I)
    q=quat_from_euler(0,0,0)
    assert np.allclose(q,[0,0,0,1])
    assert np.allclose(sscale(q,.5),q)
    assert np.allclose(quat_multiply(q,q),q)
    assert np.allclose(quat_to_matrix(q),I)
    a=quat_from_euler(.3,.2,.1)
    assert np.allclose(sscale(a,0),q,atol=1e-7)
    assert np.allclose(sscale(a,1),a,atol=1e-7)
    print('PASS: 9 OCLF formula checks (not yet cross-compiled C++ tests)')

if __name__=='__main__':test()
