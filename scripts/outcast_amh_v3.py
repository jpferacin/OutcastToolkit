"""Experimental Outcast AMH/ANM skeletal OBJ exporter, based on OCLF.
Requires numpy, scipy, and outcast_amh.py. Exports selected LOD0 pose.
"""
import argparse,struct,csv,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from outcast_amh import parse
def anim(d):
 frames,joints,declared=struct.unpack_from('<HHI',d,12)
 p=20;offsetbase=len(d)-declared
 out=[]
 for i in range(joints):
  index,mask=struct.unpack_from('<HH',d,p);p+=4
  channels=[]
  for typ in ('h','f'):
   row=[]
   for axis in range(3):
    first,count,offset=struct.unpack_from('<HHI',d,p);p+=8
    at=offsetbase+offset
    if at<0 or at+count*struct.calcsize(typ)>len(d):raise ValueError('Bad ANM channel offset')
    row.append(struct.unpack_from('<'+str(count)+typ,d,at) if count else ())
   channels.append(row)
  out.append((index,mask,channels))
 return frames,out


def decode_skeleton(d):
 def u(p):
  if p+4>len(d):raise ValueError('Truncated AMH')
  return struct.unpack_from('<I',d,p)[0]
 p=u(20)+20
 lods=u(u(20)+16)
 first_clusters=first_limbs=None
 for lod in range(lods):
  p+=8
  for k,unit in enumerate((16,8,6,12,12,24)):
   n=u(p);p+=4+n*unit
   if k in (2,4):p+=4
  nt=u(p);p+=4
  for _ in range(nt):
   p+=4
   for _ in range(4):
    length=u(p);p+=4+length
   p+=12
  nc=u(p);p+=4
  clusters=[struct.unpack_from('<4If',d,p+i*20) for i in range(nc)];p+=20*nc
  nl=u(p);p+=4
  limbs=[]
  for i in range(nl):
   kind,count,start,poly=struct.unpack_from('<4I',d,p);p+=16
   pos=np.array(struct.unpack_from('<3f',d,p));p+=12
   mat=np.eye(3);pivot=np.zeros(3)
   if kind>>1==1:
    mat=np.array(struct.unpack_from('<9f',d,p)).reshape(3,3).T;p+=36
    pivot=np.array(struct.unpack_from('<3f',d,p));p+=12
   limbs.append((kind,count,start,pos,mat,pivot))
  length=u(p);p+=4+length
  nf=u(p);p+=4+nf*4
  npi=u(p);p+=4+npi*12
  if lod==0:first_clusters,first_limbs=clusters,limbs
 nj=u(p);p+=4
 joints=[]
 for i in range(nj):
  length=u(p);p+=4
  name=d[p:p+length].split(b'\0')[0].decode('latin1');p+=length
  index=struct.unpack_from('<H',d,p)[0];p+=2
  v=struct.unpack_from('<3f',d,p);p+=12
  uu=struct.unpack_from('<3f',d,p);p+=12
  ox=struct.unpack_from('<3h',d,p);p+=6
  joints.append((name,index))
 return first_clusters,first_limbs,joints

def transform(verts,clusters,limbs,joints,channels,frame):
 if len(limbs)!=len(joints) or len(joints)!=len(channels):raise ValueError('Skeleton joint counts differ')
 output=np.array(verts,dtype=float)
 matrices={0:np.eye(4)}
 bones={0:np.zeros(3)}
 touched=np.zeros(len(output),dtype=bool)
 for i,(limb,mj,ch) in enumerate(zip(limbs,joints,channels)):
  kind,count,start,pos,bind,pivot=limb
  name,index=mj
  if index<1 or index-1 not in matrices:raise ValueError(f'Invalid parent hierarchy for joint {i} {name}: {index}')
  parent=matrices[index-1]
  bone=pos-bones[index-1];bones[index]=pos
  _,mask,rows=ch
  angles=[]
  for axis in range(3):
   values=rows[0][axis]
   angles.append((values[frame] if frame<len(values) else values[0] if values else 0)*9.58752621833e-05 if mask & (1<<axis) else 0)
  rot=Rotation.from_euler('xyz',angles).as_matrix()
  def make(R,t):
   m=np.eye(4);m[:3,:3]=R;m[:3,3]=t;return m
  stack=parent@make(np.eye(3),bone)@make(rot,np.zeros(3))
  matrices[index]=stack
  if kind>>1==1:
   bone=bone+pivot
   rot=rot@bind
  env=parent@make(np.eye(3),bone)@make(rot,np.zeros(3))
  for j in range(start,start+count):
   if j>=len(clusters):raise ValueError('Cluster index out of range')
   pc,pi,vc,vi,envelope=clusters[j]
   if vi+vc>len(output):raise ValueError('Vertex cluster out of range')
   if envelope<0.8:
    # OCLF uses quaternion sscale for partial envelopes.
    r=Rotation.from_euler('xyz',angles)
    scaled=Rotation.from_rotvec(r.as_rotvec()*envelope).as_matrix()
    if kind>>1==1:scaled=bind@scaled
    m=parent@make(np.eye(3),bone)@make(scaled,np.zeros(3))
   else:m=env
   xyz=np.array(verts[vi:vi+vc]);output[vi:vi+vc]=(m[:3,:3]@xyz.T).T+m[:3,3]
   touched[vi:vi+vc]=True
 return output,int(touched.sum())

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('source',type=Path);ap.add_argument('--animation',type=Path,required=True)
 ap.add_argument('--frame',type=int,default=0);ap.add_argument('-o','--output',type=Path,required=True)
 args=ap.parse_args()
 lods,verts,faces,uvs,slots=parse(args.source.read_bytes())
 clusters,limbs,joints=decode_skeleton(args.source.read_bytes())
 frames,channels=anim(args.animation.read_bytes())
 if not 0<=args.frame<frames:ap.error(f'Frame must be 0..{frames-1}')
 posed,touched=transform(verts,clusters,limbs,joints,channels,args.frame)
 if not np.isfinite(posed).all():raise ValueError('Nonfinite posed coordinates')
 out=args.output;out.parent.mkdir(parents=True,exist_ok=True)
 mtl=out.with_suffix('.mtl');manifest=out.with_name(out.stem+'_textures.csv')
 with mtl.open('w',encoding='utf8') as f:
  for i,names in enumerate(slots):
   f.write(f'newmtl mat_{i}\nKd 1 1 1\n')
   name=names[0]
   if name and not name.lower().startswith('color '):
    png=Path(name).stem+'.png'
    if (out.parent/png).exists():f.write(f'map_Kd {png}\n')
   f.write('\n')
 with manifest.open('w',newline='',encoding='utf8') as f:
  w=csv.writer(f);w.writerow(['material','texture']);w.writerows((i,n[0]) for i,n in enumerate(slots))
 with out.open('w',encoding='utf8') as f:
  f.write(f'mtllib {mtl.name}\no Marion_LOD0_frame{args.frame}\n')
  for x,y,z in posed:f.write(f'v {x/8:.9g} {y/8:.9g} {z/8:.9g}\n')
  for u,v in uvs:f.write(f'vt {u:.9g} {v:.9g}\n')
  last=None
  for i,(a,b,c,tex,flag) in enumerate(faces):
   if tex!=last:f.write(f'usemtl mat_{tex}\n');last=tex
   f.write(f'f {a+1}/{i*3+1} {b+1}/{i*3+2} {c+1}/{i*3+3}\n')
 print(f'Wrote {out}: {len(posed)} vertices ({touched} transformed), {len(faces)} triangles, {len(joints)} joints, {len(clusters)} clusters')
 print('Experimental pose: matrix conventions and envelope interpolation require Blender visual validation.')
if __name__=='__main__':main()
