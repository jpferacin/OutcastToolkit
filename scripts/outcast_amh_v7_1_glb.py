"""Outcast AMH v7.1: fitted cluster skin from v6 morph GLB.
Improves two-vertex cluster rotations over v7 translation-only fallback.
"""
import argparse, json, struct
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
try:
    from oc_amh import parse
    from oc_amh_pose import decode_skeleton
except ImportError:
    from outcast_amh import parse
    from outcast_amh_v3 import decode_skeleton
DTYPES={5126:np.float32,5123:np.uint16,5125:np.uint32,5121:np.uint8}
NCOMP={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
def read_glb(path):
    data=path.read_bytes();magic,version,total=struct.unpack_from('<4sII',data)
    if magic!=b'glTF' or version!=2 or total!=len(data):raise ValueError('Invalid GLB')
    n,t=struct.unpack_from('<I4s',data,12)
    if t!=b'JSON':raise ValueError('Missing JSON chunk')
    doc=json.loads(data[20:20+n]);offset=20+n
    length,t=struct.unpack_from('<I4s',data,offset)
    if t!=b'BIN\x00':raise ValueError('Missing BIN chunk')
    return doc,bytearray(data[offset+8:offset+8+length])
def accessor(doc,blob,idx):
    a=doc['accessors'][idx];v=doc['bufferViews'][a['bufferView']]
    if 'byteStride' in v or 'sparse' in a:raise ValueError('Interleaved/sparse accessors unsupported')
    dt=DTYPES[a['componentType']];c=NCOMP[a['type']]
    offset=v.get('byteOffset',0)+a.get('byteOffset',0)
    return np.frombuffer(blob,dtype=dt,count=a['count']*c,offset=offset).reshape(-1,c).copy()
def append(doc,blob,arr,kind,target=None):
    a=np.ascontiguousarray(arr)
    while len(blob)%4:blob.append(0)
    start=len(blob);blob.extend(a.tobytes())
    view={'buffer':0,'byteOffset':start,'byteLength':a.nbytes}
    if target:view['target']=target
    vi=len(doc['bufferViews']);doc['bufferViews'].append(view)
    ctype={np.dtype('float32'):5126,np.dtype('uint16'):5123,np.dtype('uint32'):5125}[a.dtype]
    ac={'bufferView':vi,'componentType':ctype,'count':len(a),'type':kind}
    idx=len(doc['accessors']);doc['accessors'].append(ac)
    return idx
def fit(x,y):
    xc=x.mean(0);yc=y.mean(0)
    if len(x)==2 and np.linalg.norm(x[1]-x[0])>1e-12 and np.linalg.norm(y[1]-y[0])>1e-12:
        a=x[1]-x[0];b=y[1]-y[0]
        a=a/np.linalg.norm(a);b=b/np.linalg.norm(b)
        R,_=Rotation.align_vectors(b[None,:],a[None,:]);R=R.as_matrix()
    elif len(x)<3 or np.linalg.matrix_rank(x-xc)<2:
        R=np.eye(3)
    else:
        u,s,vt=np.linalg.svd((x-xc).T@(y-yc))
        d=np.diag([1,1,np.linalg.det(u@vt)])
        R=(u@d@vt).T
    t=yc-R@xc
    err=np.linalg.norm((R@x.T).T+t-y,axis=1)
    return R,t,float(np.sqrt(np.mean(err**2)))
def write_glb(path,doc,blob):
    while len(blob)%4:blob.append(0)
    doc['buffers']=[{'byteLength':len(blob)}]
    js=json.dumps(doc,separators=(',',':')).encode('utf8');js+=b' '*((-len(js))%4)
    size=12+8+len(js)+8+len(blob)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('wb') as f:
        f.write(struct.pack('<4sII',b'glTF',2,size))
        f.write(struct.pack('<I4s',len(js),b'JSON'));f.write(js)
        f.write(struct.pack('<I4s',len(blob),b'BIN\x00'));f.write(blob)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path,help='Original AMH')
    p.add_argument('--reference',required=True,type=Path,help='Working v6 morph-target GLB')
    p.add_argument('-o','--output',required=True,type=Path)
    p.add_argument('--fps',type=float,default=25)
    args=p.parse_args()
    if args.fps<=0:p.error('--fps must be positive')
    _,vertices,faces,uvs,slots=parse(args.source.read_bytes())
    clusters,limbs,joints=decode_skeleton(args.source.read_bytes())
    doc,blob=read_glb(args.reference);mesh=doc['meshes'][0];prims=mesh['primitives']
    nframes=len(prims[0].get('targets',[]))+1
    if nframes<2:raise ValueError('Reference has no morph-target frames')
    if len(clusters)>65535:raise ValueError('Too many clusters')
    assignments=np.full(len(vertices),-1,dtype=np.int32)
    for ci,c in enumerate(clusters):
        _,_,count,start,_=c
        for vi in range(start,start+count):
            if assignments[vi]>=0:raise ValueError('Overlapping AMH clusters')
            assignments[vi]=ci
    if (assignments<0).any():raise ValueError('Unassigned AMH vertices')
    mapping=[];base=[];deltas=[]
    used_mats=sorted({f[3] for f in faces})
    if len(used_mats)!=len(prims):raise ValueError('Material primitive mismatch')
    for prim,mat in zip(prims,used_mats):
        orig=np.array([f[k] for f in faces if f[3]==mat for k in range(3)],dtype=np.int32)
        pos=accessor(doc,blob,prim['attributes']['POSITION']).astype(float)
        if len(orig)!=len(pos):raise ValueError('Primitive vertex order/count mismatch')
        targets=[accessor(doc,blob,t['POSITION']).astype(float) for t in prim['targets']]
        if len(targets)!=nframes-1:raise ValueError('Inconsistent morph target count')
        mapping.append(orig);base.append(pos);deltas.append(targets)
    all_orig=np.concatenate(mapping);all_base=np.concatenate(base)
    original_base=np.zeros((len(vertices),3));seen=np.zeros(len(vertices),bool)
    for idx,xyz in zip(all_orig,all_base):
        if seen[idx] and np.linalg.norm(original_base[idx]-xyz)>1e-4:raise ValueError('Split vertex positions disagree')
        original_base[idx]=xyz;seen[idx]=True
    if not seen.all():raise ValueError('Reference mesh missing original vertices')
    frames=[original_base]
    for fi in range(nframes-1):
        pos=np.concatenate([b+d[fi] for b,d in zip(base,deltas)])
        frame=np.zeros_like(original_base)
        for idx,xyz in zip(all_orig,pos):frame[idx]=xyz
        frames.append(frame)
    joint_ids=[];nodes=doc.get('nodes',[]);mesh_node=0
    if 'mesh' not in nodes[mesh_node]:mesh_node=next(i for i,n in enumerate(nodes) if n.get('mesh')==0)
    for ci,c in enumerate(clusters):
        joint_ids.append(len(nodes));nodes.append({'name':f'cluster_{ci:02d}','translation':[0,0,0],'rotation':[0,0,0,1]})
    doc['nodes']=nodes
    scene=doc['scenes'][doc.get('scene',0)]
    scene['nodes']=list(dict.fromkeys(scene.get('nodes',[])+joint_ids))
    doc['skins']=[{'name':'Marion 58 cluster rig (fitted v7.1)','joints':joint_ids,
        'inverseBindMatrices':append(doc,blob,np.tile(np.eye(4,dtype=np.float32).T.reshape(1,16),(len(clusters),1)),'MAT4')}]
    nodes[mesh_node]['skin']=0;doc['animations']=[];mesh.pop('weights',None)
    maxerr=0
    for prim,orig in zip(prims,mapping):
        prim.pop('targets',None);ids=assignments[orig].astype(np.uint16)
        joints4=np.zeros((len(ids),4),dtype=np.uint16);joints4[:,0]=ids
        weights4=np.zeros((len(ids),4),dtype=np.float32);weights4[:,0]=1
        prim['attributes']['JOINTS_0']=append(doc,blob,joints4,'VEC4',34962)
        prim['attributes']['WEIGHTS_0']=append(doc,blob,weights4,'VEC4',34962)
    times=np.arange(nframes,dtype=np.float32)/args.fps;tacc=append(doc,blob,times,'SCALAR')
    animation={'name':'Marion v7.1 fitted cluster skin','samplers':[],'channels':[]}
    for ci,c in enumerate(clusters):
        _,_,count,start,_=c;x=original_base[start:start+count]
        translations=[];rotations=[]
        for frame in frames:
            R,t,err=fit(x,frame[start:start+count]);maxerr=max(maxerr,err)
            translations.append(t.astype(np.float32));rotations.append(Rotation.from_matrix(R).as_quat().astype(np.float32))
        for path,values,kind in [('translation',translations,'VEC3'),('rotation',rotations,'VEC4')]:
            output=append(doc,blob,np.asarray(values,dtype=np.float32),kind)
            si=len(animation['samplers']);animation['samplers'].append({'input':tacc,'output':output,'interpolation':'STEP'})
            animation['channels'].append({'sampler':si,'target':{'node':joint_ids[ci],'path':path}})
    doc['animations']=[animation];write_glb(args.output,doc,blob)
    print(f'Wrote {args.output}: {len(clusters)} deform joints, {nframes} frames, {len(prims)} primitives')
    print(f'Largest cluster rigid fit RMS: {maxerr:.9g} (GLB coordinate units)')
    print('EXPERIMENTAL: cluster skin, not the original anatomical hierarchy. Verify in Blender.')
if __name__=='__main__':main()
