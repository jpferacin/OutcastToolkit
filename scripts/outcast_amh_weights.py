"""Experimental v9.1: optimize up to four skin weights per vertex using v6 poses.
Keeps v9's 27 animated joints fixed. Does not optimize joint transforms.
"""
import argparse,json,struct
from pathlib import Path
import numpy as np
from scipy.optimize import nnls
from scipy.spatial.transform import Rotation
DT={5126:'<f4',5123:'<u2',5125:'<u4',5121:'u1'}
NC={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
def load(path):
    raw=path.read_bytes();magic,ver,size=struct.unpack_from('<4sII',raw)
    if magic!=b'glTF' or ver!=2 or size!=len(raw):raise ValueError('Bad GLB')
    n,t=struct.unpack_from('<I4s',raw,12)
    if t!=b'JSON':raise ValueError('Missing JSON')
    d=json.loads(raw[20:20+n]);off=20+n;m,t=struct.unpack_from('<I4s',raw,off)
    if t!=b'BIN\0':raise ValueError('Missing BIN')
    return d,bytearray(raw[off+8:off+8+m])
def get(d,b,i):
    a=d['accessors'][i];v=d['bufferViews'][a['bufferView']]
    if 'sparse' in a or 'byteStride' in v:raise ValueError('Unsupported accessor')
    off=v.get('byteOffset',0)+a.get('byteOffset',0)
    return np.frombuffer(b,dtype=DT[a['componentType']],count=a['count']*NC[a['type']],offset=off).reshape(-1,NC[a['type']]).copy()
def add(d,b,arr,typ,target=None):
    arr=np.ascontiguousarray(arr)
    while len(b)%4:b.append(0)
    off=len(b);b.extend(arr.tobytes());vi=len(d['bufferViews'])
    v={'buffer':0,'byteOffset':off,'byteLength':arr.nbytes}
    if target:v['target']=target
    d['bufferViews'].append(v)
    ai=len(d['accessors']);d['accessors'].append({'bufferView':vi,'componentType':{np.dtype('float32'):5126,np.dtype('uint16'):5123}[arr.dtype],'count':len(arr),'type':typ})
    return ai
def save(path,d,b):
    while len(b)%4:b.append(0)
    d['buffers'][0]['byteLength']=len(b)
    js=json.dumps(d,separators=(',',':')).encode();js+=b' '*((-len(js))%4)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('wb') as f:
        f.write(struct.pack('<4sII',b'glTF',2,12+8+len(js)+8+len(b)))
        f.write(struct.pack('<I4s',len(js),b'JSON'));f.write(js)
        f.write(struct.pack('<I4s',len(b),b'BIN\0'));f.write(b)
def animation_matrices(d,b,nframes):
    nodes=d['nodes'];skin=d['skins'][0];joint_nodes=skin['joints'];nj=len(joint_nodes)
    anim=d['animations'][0];channels={}
    for ch in anim['channels']:
        if ch['target']['path'] in ('rotation','translation'):
            sm=anim['samplers'][ch['sampler']]
            channels[ch['target']['node'],ch['target']['path']]=get(d,b,sm['output'])
    parent={}
    for i,node in enumerate(nodes):
        for child in node.get('children',[]):parent[child]=i
    inverse=get(d,b,skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
    out=np.empty((nframes,nj,4,4))
    mesh_node=next(i for i,node in enumerate(nodes) if node.get('mesh')==0)
    for f in range(nframes):
        cache={}
        def world(i):
            if i in cache:return cache[i]
            node=nodes[i];t=np.asarray(channels.get((i,'translation'),np.asarray([node.get('translation',[0,0,0])]*nframes))[f],float)
            q=np.asarray(channels.get((i,'rotation'),np.asarray([node.get('rotation',[0,0,0,1])]*nframes))[f],float)
            M=np.eye(4);M[:3,:3]=Rotation.from_quat(q).as_matrix();M[:3,3]=t
            cache[i]=world(parent[i])@M if i in parent else M
            return cache[i]
        mesh_inv=np.linalg.inv(world(mesh_node))
        for j,node_id in enumerate(joint_nodes):out[f,j]=mesh_inv@world(node_id)@inverse[j]
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--v6',type=Path,required=True);p.add_argument('--v9',type=Path,required=True)
    p.add_argument('-o','--output',type=Path,required=True)
    p.add_argument('--max-influences',type=int,default=4)
    p.add_argument('--sum-penalty',type=float,default=100.0)
    a=p.parse_args()
    if not 1<=a.max_influences<=4:p.error('max-influences must be 1..4')
    ref,rb=load(a.v6);d,b=load(a.v9)
    rp=ref['meshes'][0]['primitives'];pr=d['meshes'][0]['primitives']
    if len(rp)!=len(pr):raise ValueError('Primitive mismatch')
    nf=len(rp[0].get('targets',[]))+1;M=animation_matrices(d,b,nf);nj=M.shape[1]
    bases=[];targets=[];lengths=[]
    for r,q in zip(rp,pr):
        x=get(d,b,q['attributes']['POSITION']).astype(float)
        xr=get(ref,rb,r['attributes']['POSITION']).astype(float)
        if x.shape!=xr.shape or np.max(np.abs(x-xr))>1e-4:raise ValueError('Geometry mismatch')
        poses=[xr]+[xr+get(ref,rb,t['POSITION']) for t in r['targets']]
        if len(poses)!=nf:raise ValueError('Frame count mismatch')
        bases.append(x);targets.append(np.stack(poses));lengths.append(len(x))
    X=np.concatenate(bases);Y=np.concatenate(targets,axis=1);nv=len(X)
    # Candidate prediction: each joint independently transforms each vertex.
    A=np.empty((nv,nf,3,nj),dtype=np.float64)
    for f in range(nf):
        A[:,f,:,:]=np.einsum('jab,vb->vja',M[f,:,:3,:3],X).transpose(0,2,1)+M[f,:,:3,3].T[None,:,:]
    ids=np.zeros((nv,4),np.uint16);weights=np.zeros((nv,4),np.float32)
    predictions=np.empty_like(Y)
    penalty=float(a.sum_penalty)
    for v in range(nv):
        design=A[v].reshape(nf*3,nj);y=Y[:,v,:].reshape(nf*3)
        # Nonnegative least squares with a soft sum-to-one constraint.
        mat=np.vstack([design,np.ones((1,nj))*penalty]);rhs=np.append(y,penalty)
        w,_=nnls(mat,rhs,maxiter=nj*20)
        chosen=np.argsort(w)[-a.max_influences:][::-1]
        if w[chosen].sum()<1e-12:
            chosen=np.array([np.argmin(np.linalg.norm(design-y[:,None],axis=0))])
        reduced=np.vstack([design[:,chosen],np.ones((1,len(chosen)))*penalty])
        ww,_=nnls(reduced,rhs,maxiter=nj*20)
        if ww.sum()<1e-12:ww=np.ones(len(chosen))
        ww/=ww.sum()
        ids[v,:len(chosen)]=chosen;weights[v,:len(chosen)]=ww
        predictions[:,v,:]=np.einsum('fcj,j->fc',np.take(A[v],chosen,axis=2),ww)
    offset=0
    for q,length in zip(pr,lengths):
        q['attributes']['JOINTS_0']=add(d,b,ids[offset:offset+length],'VEC4',34962)
        q['attributes']['WEIGHTS_0']=add(d,b,weights[offset:offset+length],'VEC4',34962)
        offset+=length
    save(a.output,d,b)
    print(f'Wrote {a.output}: {nj} joints, {nv} vertices, {nf} frames, up to {a.max_influences} influences')
    for f in sorted(set([0,10,20,30,nf-1])):
        if f<nf:
            e=np.linalg.norm(predictions[f]-Y[f],axis=1)
            print(f'Frame {f}: RMS={np.sqrt(np.mean(e**2)):.9g} max={e.max():.9g}')
    print('Validate generated GLB using compare_v6_v7_vertices.py.')
if __name__=='__main__':main()
