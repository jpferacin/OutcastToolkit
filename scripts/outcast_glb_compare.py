"""Compare v6 morph-target GLB vs v7 skinned GLB at sampled frames.

Supports the specific OutcastTools v6/v7 exporters: non-interleaved accessors,
STEP bone animation, and same per-primitive vertex ordering. No Blender needed.
"""
import argparse, csv, json, struct
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

DT={5126:np.float32,5123:np.uint16,5125:np.uint32,5121:np.uint8}
NC={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}

def load(path):
    raw=path.read_bytes()
    magic,version,size=struct.unpack_from('<4sII',raw)
    if magic!=b'glTF' or version!=2 or size!=len(raw):raise ValueError(f'Invalid GLB: {path}')
    n,tag=struct.unpack_from('<I4s',raw,12)
    if tag!=b'JSON':raise ValueError('JSON chunk missing')
    doc=json.loads(raw[20:20+n]);offset=20+n
    m,tag=struct.unpack_from('<I4s',raw,offset)
    if tag!=b'BIN\0':raise ValueError('BIN chunk missing')
    return doc,raw[offset+8:offset+8+m]

def get(d,b,index):
    a=d['accessors'][index];v=d['bufferViews'][a['bufferView']]
    if 'byteStride' in v or 'sparse' in a:raise ValueError('Sparse/interleaved accessor unsupported')
    off=v.get('byteOffset',0)+a.get('byteOffset',0)
    return np.frombuffer(b,dtype=DT[a['componentType']],count=a['count']*NC[a['type']],offset=off).reshape(-1,NC[a['type']]).copy()

def transform(node,values):
    t=np.array(values.get('translation',node.get('translation',[0,0,0])),float)
    q=np.array(values.get('rotation',node.get('rotation',[0,0,0,1])),float)
    scale=np.array(values.get('scale',node.get('scale',[1,1,1])),float)
    m=np.eye(4);m[:3,:3]=Rotation.from_quat(q).as_matrix()@np.diag(scale);m[:3,3]=t
    return m

def world_matrices(d,b,frame):
    values={}
    for anim in d.get('animations',[]):
        for ch in anim.get('channels',[]):
            target=ch['target'];path=target['path']
            if path not in ('translation','rotation','scale'):continue
            sm=anim['samplers'][ch['sampler']]
            if sm.get('interpolation','LINEAR')!='STEP':raise ValueError('Expected STEP animation')
            v=get(d,b,sm['output'])
            if frame>=len(v):raise ValueError('Animation shorter than frame count')
            values.setdefault(target['node'],{})[path]=v[frame]
    local=[transform(n,values.get(i,{})) for i,n in enumerate(d['nodes'])]
    parent={}
    for i,n in enumerate(d['nodes']):
        for child in n.get('children',[]):
            if child in parent:raise ValueError('Multiple node parents')
            parent[child]=i
    cache={}
    def world(i):
        if i not in cache:cache[i]=world(parent[i])@local[i] if i in parent else local[i]
        return cache[i]
    return [world(i) for i in range(len(local))]

def poses_v6(d,b,frame):
    out=[]
    for p in d['meshes'][0]['primitives']:
        base=get(d,b,p['attributes']['POSITION']).astype(float)
        if frame:
            targets=p.get('targets',[])
            if frame-1>=len(targets):raise ValueError('v6 frame out of range')
            base+=get(d,b,targets[frame-1]['POSITION'])
        out.append(base)
    return out

def poses_v7(d,b,frame):
    wm=world_matrices(d,b,frame)
    node_id=next(i for i,n in enumerate(d['nodes']) if n.get('mesh')==0 and 'skin' in n)
    skin=d['skins'][d['nodes'][node_id]['skin']]
    inv=get(d,b,skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
    # glTF skinning is in mesh-local coordinates.
    mesh_inverse=np.linalg.inv(wm[node_id])
    matrices=[mesh_inverse@wm[j]@ib for j,ib in zip(skin['joints'],inv)]
    out=[]
    for p in d['meshes'][0]['primitives']:
        pos=get(d,b,p['attributes']['POSITION']).astype(float)
        ids=get(d,b,p['attributes']['JOINTS_0']).astype(int)
        weights=get(d,b,p['attributes']['WEIGHTS_0']).astype(float)
        homogeneous=np.column_stack((pos,np.ones(len(pos))))
        deformed=np.zeros((len(pos),3))
        for k in range(4):
            active=weights[:,k]>0
            if not active.any():continue
            for joint in np.unique(ids[active,k]):
                sel=active & (ids[:,k]==joint)
                moved=(matrices[joint]@homogeneous[sel].T).T[:,:3]
                deformed[sel]+=weights[sel,k,None]*moved
        out.append(deformed)
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--v6',type=Path,required=True)
    ap.add_argument('--v7',type=Path,required=True)
    ap.add_argument('--frames',type=int,nargs='+',default=[0,10,20,30,39])
    ap.add_argument('-o','--output',type=Path,default=Path('models/v6_v7_vertex_comparison.csv'))
    a=ap.parse_args()
    d6,b6=load(a.v6);d7,b7=load(a.v7)
    if len(d6['meshes'][0]['primitives'])!=len(d7['meshes'][0]['primitives']):raise ValueError('Primitive count mismatch')
    rows=[]
    for frame in a.frames:
        if frame<0:ap.error('Negative frame')
        v6=poses_v6(d6,b6,frame);v7=poses_v7(d7,b7,frame)
        if any(x.shape!=y.shape for x,y in zip(v6,v7)):raise ValueError('Vertex count/order mismatch')
        distances=np.concatenate([np.linalg.norm(x-y,axis=1) for x,y in zip(v6,v7)])
        row={'frame':frame,'vertices':len(distances),'rms':float(np.sqrt(np.mean(distances**2))),
             'mean':float(distances.mean()),'p95':float(np.percentile(distances,95)),
             'max':float(distances.max())}
        rows.append(row)
        print(f"Frame {frame}: vertices={row['vertices']} RMS={row['rms']:.9g} mean={row['mean']:.9g} p95={row['p95']:.9g} max={row['max']:.9g}")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    print('Summary:',a.output)
    print('Distances are in GLB coordinate units; repeated UV-split vertices are counted separately.')

if __name__=='__main__':main()
