"""OCLF xmath reference operations for AMH v6 research.

Matrices use the row-vector convention of XMat4::MultiplyVector:
[x,y,z,1] @ M, with translation in M[3,:3].
Angles in degrees. This module does NOT implement OCQuat::sscale or AMH skinning.
"""
import math
import numpy as np


def mat_translate(x, y, z):
    m = np.eye(4, dtype=np.float64)
    m[3, :3] = (x, y, z)
    return m


def mat_multiply(a, b):
    """XMat4::MultiplyThis: ordinary row-vector matrix product."""
    return np.asarray(a, dtype=np.float64) @ np.asarray(b, dtype=np.float64)


def transform_point(m, xyz):
    """XMat4::MultiplyVector, including homogeneous divide."""
    v = np.array([*xyz, 1.0], dtype=np.float64)
    r = v @ np.asarray(m, dtype=np.float64)
    if abs(r[3]) < 1e-12:
        raise ValueError('Homogeneous w is zero')
    return r[:3] / r[3]


def quat_multiply(a, b):
    """XQuat multiplication; quaternion layout (x,y,z,w)."""
    x,y,z,w = map(float,a)
    X,Y,Z,W = map(float,b)
    return np.array([w*X+W*x+y*Z-z*Y,
                     w*Y+W*y+z*X-x*Z,
                     w*Z+W*z+x*Y-y*X,
                     w*W-x*X-y*Y-z*Z], dtype=np.float64)


def axis_angle_degrees(axis, degrees):
    a=np.asarray(axis,dtype=np.float64)
    norm=np.linalg.norm(a)
    if norm==0:raise ValueError('Zero rotation axis')
    half=math.radians(degrees)/2
    return np.r_[a/norm*math.sin(half), math.cos(half)]


def quat_from_euler(yaw,pitch,roll):
    """XQuat(XEuler): Y yaw, then X pitch, then Z roll."""
    return quat_multiply(quat_multiply(axis_angle_degrees((0,1,0),yaw),
                                       axis_angle_degrees((1,0,0),pitch)),
                         axis_angle_degrees((0,0,1),roll))


def mat3_from_quat(q):
    """XMat3(XQuat) as stored in vecs[0..2]."""
    x,y,z,w=map(float,q)
    x2,y2,z2=2*x,2*y,2*z
    xy,xz,yz=x*y2,x*z2,y*z2
    wx,wy,wz=w*x2,w*y2,w*z2
    xs,ys,zs=x*x2,y*y2,z*z2
    return np.array([[1-(ys+zs),xy-wz,xz+wy],
                     [xy+wz,1-(xs+zs),yz-wx],
                     [xz-wy,yz+wx,1-(xs+ys)]],dtype=np.float64)


def mat4_from_quat(q):
    m=np.eye(4,dtype=np.float64)
    m[:3,:3]=mat3_from_quat(q)
    return m


def euler_angle_vectors(yaw,pitch,roll):
    """XEuler::AngleVectors, returning right/up/forward."""
    sy,cy=math.sin(math.radians(yaw)),math.cos(math.radians(yaw))
    sp,cp=math.sin(math.radians(pitch)),math.cos(math.radians(pitch))
    sr,cr=math.sin(math.radians(roll)),math.cos(math.radians(roll))
    right=(cp*cy,cp*sy,-sp)
    up=(-sr*sp*cy+cr*sy,-sr*sp*sy-cr*cy,-sr*cp)
    forward=(cr*sp*cy+sr*sy,cr*sp*sy-sr*cy,cr*cp)
    return np.array([right,up,forward],dtype=np.float64)


def self_test():
    assert np.allclose(transform_point(mat_translate(3,4,5),(1,2,3)),(4,6,8))
    assert np.allclose(mat_multiply(mat_translate(1,0,0),mat_translate(0,2,0)),mat_translate(1,2,0))
    identity=quat_from_euler(0,0,0)
    assert np.allclose(identity,(0,0,0,1))
    assert np.allclose(mat3_from_quat(identity),np.eye(3))
    assert np.allclose(euler_angle_vectors(0,0,0),np.diag([1,-1,1]))
    assert np.allclose(quat_multiply(identity,axis_angle_degrees((1,0,0),90)),axis_angle_degrees((1,0,0),90))
    print('PASS: six basic xmath reference checks')

if __name__=='__main__':self_test()
