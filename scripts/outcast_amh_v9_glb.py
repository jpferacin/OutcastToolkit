"""Experimental v9: 27-joint rigid-fit skin from v6 poses, using v7.1 mesh.
One rigid joint per AMH limb. This is a lossy reduction of 58 clusters.
Inputs are Marion's v6 GLB, v7.1 GLB and hierarchy JSON.
"""
import argparse,json,struct
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
DT={5126:'<f4',5123:'<u2',5125:'<u4',5121:'u1'}
NC={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
def load(path):
    b=path.read_bytes();magic,v,total=struct.unpack_from('<4sII',b)
    if magic!=b'glTF' or v!=2 or total!=len(b):raise ValueError('Bad GLB')
    n,t=struct.unpack_from('<I4s',b,12)
    if t!=b'JSON':raise ValueError('Missing JSON')
    d=json.loads(b[20:20+n]);off=20+n;m,t=struct.unpack_from('<I4s',b,off)
    if t!=b'BIN\0':raise ValueError('Missing BIN')
    return d,bytearray(b[off+8:off+8+m])
def get(d,b,i):
    a=d['accessors'][i];v=d['bufferViews'][a['bufferView']]
    if 'sparse' in a or 'byteStride' in v:raise ValueError('Sparse/interleaved unsupported')
    return np.frombuffer(b,dtype=DT[a['componentType']],count=a['count']*NC[a['type']],offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(-1,NC[a['type']]).copy()
def add(d,b,a,kind,target=None):
    a=np.ascontiguousarray(a)
    while len(b)%4:b.append(0)
    off=len(b);b.extend(a.tobytes());vi=len(d['bufferViews'])
    view={'buffer':0,'byteOffset':off,'byteLength':a.nbytes}
    if target:view['target']=target
    d['bufferViews'].append(view)
    dtype=np.dtype(a.dtype);code={np.dtype('float32'):5126,np.dtype('uint16'):5123,np.dtype('uint32'):5125}[dtype]
    i=len(d['accessors']);d['accessors'].append({'bufferView':vi,'componentType':code,'count':len(a),'type':kind})
    return i
def fit(x,y):
    xc=x.mean(0);yc=y.mean(0);H=(x-xc).T@(y-yc)
    u,s,vt=np.linalg.svd(H);fix=np.diag([1,1,np.linalg.det(u@vt)])
    R=(u@fix@vt).T;t=yc-R@xc
    return R,t

def parents_of(joints):
    parents=[];stack=[]
    for i,j in enumerate(joints):
        depth=int(j['record'][1]);stack=stack[:depth-1]
        if depth<1 or depth>len(stack)+1 or (i and not stack):raise ValueError('Invalid hierarchy depth')
        parents.append(stack[-1] if stack else None);stack.append(i)
    return parents

def write(path,d,b):
    while len(b)%4:b.append(0)
    d['buffers'][0]['byteLength']=len(b)
    js=json.dumps(d,separators=(',',':')).encode();js+=b' '*((-len(js))%4)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('wb') as f:
        f.write(struct.pack('<4sII',b'glTF',2,12+8+len(js)+8+len(b)))
        f.write(struct.pack('<I4s',len(js),b'JSON'));f.write(js)
        f.write(struct.pack('<I4s',len(b),b'BIN\0'));f.write(b)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--v6',type=Path,required=True);p.add_argument('--v7',type=Path,required=True)
    p.add_argument('--hierarchy',type=Path,required=True);p.add_argument('-o','--output',type=Path,required=True)
    p.add_argument('--fps',type=float,default=25)
    a=p.parse_args();h=json.loads(a.hierarchy.read_text(encoding='utf-8'))
    joints=h['joints'];limbs=h['limbs'];n=len(joints);nc=len(h['clusters'])
    parents=parents_of(joints)
    piv=np.asarray([l['record'][3] for l in limbs],float)
    owner=np.full(nc,-1,dtype=np.int32)
    for j,l in enumerate(limbs):
        rec=l['record'];start=int(rec[2]);count=int(rec[1])
        if start<0 or start+count>nc or (owner[start:start+count]>=0).any():raise ValueError('Invalid cluster ownership')
        owner[start:start+count]=j
    if (owner<0).any():raise ValueError('Unassigned clusters')
    d,b=load(a.v7);ref,rb=load(a.v6)
    prims=d['meshes'][0]['primitives'];refs=ref['meshes'][0]['primitives']
    if len(prims)!=len(refs):raise ValueError('Primitive mismatch')
    nframes=len(refs[0].get('targets',[]))+1
    xs=[];ys=[[] for _ in range(nframes)];owners=[]
    for pr,rp in zip(prims,refs):
        x=get(d,b,pr['attributes']['POSITION']).astype(float)
        xref=get(ref,rb,rp['attributes']['POSITION']).astype(float)
        if x.shape!=xref.shape or np.max(np.abs(x-xref))>1e-4:raise ValueError('Base geometry mismatch')
        cluster=get(d,b,pr['attributes']['JOINTS_0'])[:,0].astype(int)
        if cluster.max()>=nc:raise ValueError('Cluster ID out of range')
        ji=owner[cluster];owners.append(ji);xs.append(x)
        for f in range(nframes):
            y=xref if f==0 else xref+get(ref,rb,rp['targets'][f-1]['POSITION'])
            ys[f].append(y)
    x=np.concatenate(xs);joint_for_vertex=np.concatenate(owners)
    posed=[np.concatenate(parts) for parts in ys]
    # Build a new skin with exactly n joints. Each vertex has one rigid influence.
    nodes=d['nodes'];old_joints=d['skins'][0]['joints']
    scene=d['scenes'][d.get('scene',0)]
    scene['nodes']=[i for i in scene['nodes'] if i not in old_joints]
    control=[]
    for j in range(n):
        parent=parents[j];local=piv[j]-(piv[parent] if parent is not None else 0)
        control.append(len(nodes));nodes.append({'name':f"JNT_{j:02d}_{joints[j]['record'][0]}",
                                                  'translation':local.tolist()})
    for j,parent in enumerate(parents):
        if parent is not None:nodes[control[parent]].setdefault('children',[]).append(control[j])
    scene['nodes'].append(control[0])
    # Keep original old nodes in GLB but remove their animations and scene roots.
    meshnode=next(i for i,node in enumerate(nodes) if node.get('mesh')==0)
    ib=[]
    for pivot in piv:
        M=np.eye(4,dtype=np.float32);M[:3,3]=-pivot
        ib.append(M.T.reshape(16))
    d['skins']=[{'name':f'{n} joint fitted skin (v9 experimental)','joints':control,
                 'inverseBindMatrices':add(d,b,np.asarray(ib,dtype=np.float32),'MAT4')}]
    nodes[meshnode]['skin']=0
    for pr,ji in zip(prims,owners):
        ids=np.zeros((len(ji),4),dtype=np.uint16);ids[:,0]=ji
        weights=np.zeros((len(ji),4),dtype=np.float32);weights[:,0]=1
        pr['attributes']['JOINTS_0']=add(d,b,ids,'VEC4',34962)
        pr['attributes']['WEIGHTS_0']=add(d,b,weights,'VEC4',34962)
    # Fit a world-space rigid transform to all vertices owned by each joint.
    world=[];errors=[]
    for f,y in enumerate(posed):
        mats=[];estimated=np.empty_like(y)
        for j in range(n):
            mask=joint_for_vertex==j
            if not mask.any():R=np.eye(3);t=np.zeros(3)
            elif mask.sum()==1:R=np.eye(3);t=y[mask][0]-x[mask][0]
            else:R,t=fit(x[mask],y[mask])
            estimated[mask]=(R@x[mask].T).T+t
            M=np.eye(4);M[:3,:3]=R;M[:3,3]=R@piv[j]+t
            mats.append(M)
        err=np.linalg.norm(estimated-y,axis=1)
        errors.append((float(np.sqrt(np.mean(err**2))),float(err.max())))
        world.append(mats)
    times=np.arange(nframes,dtype=np.float32)/a.fps
    ti=add(d,b,times,'SCALAR');animation={'name':'v9 fitted 27-joint animation','samplers':[],'channels':[]}
    for j in range(n):
        trans=[];quat=[]
        for f in range(nframes):
            parent=parents[j];M=world[f][j] if parent is None else np.linalg.inv(world[f][parent])@world[f][j]
            trans.append(M[:3,3]);quat.append(Rotation.from_matrix(M[:3,:3]).as_quat())
        for kind,values,typ in [('translation',trans,'VEC3'),('rotation',quat,'VEC4')]:
            output=add(d,b,np.asarray(values,dtype=np.float32),typ)
            si=len(animation['samplers']);animation['samplers'].append({'input':ti,'output':output,'interpolation':'STEP'})
            animation['channels'].append({'sampler':si,'target':{'node':control[j],'path':kind}})
    d['animations']=[animation];d['meshes'][0].pop('weights',None)
    write(a.output,d,b)
    print(f'Wrote {a.output}: {n} animated joints, {nframes} frames, {len(x)} vertices')
    for f in sorted(set([0,10,20,30,nframes-1])):
        if f<nframes:print(f'Frame {f}: fitted RMS={errors[f][0]:.9g} max={errors[f][1]:.9g}')
    print('EXPERIMENTAL: these are fitted rigid-joint errors, not a full GLB validation.')
if __name__=='__main__':main()
