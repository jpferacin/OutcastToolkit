"""Build experimental v8 GLB: 27 hierarchy controls + 58 v7.1 deform joints.

Inputs: v7.1 skinned GLB and inspect_amh_hierarchy.py JSON.
Control nodes have fixed rest positions. Existing deform animation is rebased to
its parent control, preserving the exact world-space deformation of v7.1.
This does NOT reduce skin influences to 27 joints or reconstruct joint animation.
"""
import argparse
import json
import struct
from pathlib import Path
import numpy as np


def load(path):
    raw=path.read_bytes()
    magic,version,total=struct.unpack_from('<4sII',raw)
    if magic!=b'glTF' or version!=2 or total!=len(raw):
        raise ValueError('Invalid GLB')
    n,tag=struct.unpack_from('<I4s',raw,12)
    if tag!=b'JSON':raise ValueError('JSON chunk missing')
    doc=json.loads(raw[20:20+n]);pos=20+n
    length,tag=struct.unpack_from('<I4s',raw,pos)
    if tag!=b'BIN\0':raise ValueError('BIN chunk missing')
    return doc,bytearray(raw[pos+8:pos+8+length])


def read_accessor(doc,blob,idx):
    a=doc['accessors'][idx];v=doc['bufferViews'][a['bufferView']]
    if a['componentType']!=5126 or a['type']!='VEC3' or 'sparse' in a or 'byteStride' in v:
        raise ValueError('Expected dense float32 VEC3 animation translation')
    off=v.get('byteOffset',0)+a.get('byteOffset',0)
    return np.frombuffer(blob,dtype='<f4',offset=off,count=a['count']*3).reshape(-1,3).copy()


def add_vec3(doc,blob,values):
    while len(blob)%4:blob.append(0)
    arr=np.asarray(values,dtype='<f4');off=len(blob);blob.extend(arr.tobytes())
    vi=len(doc['bufferViews']);doc['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':arr.nbytes})
    ai=len(doc['accessors']);doc['accessors'].append({'bufferView':vi,'componentType':5126,'count':len(arr),'type':'VEC3'})
    return ai


def save(path,doc,blob):
    while len(blob)%4:blob.append(0)
    doc['buffers'][0]['byteLength']=len(blob)
    js=json.dumps(doc,separators=(',',':')).encode('utf-8')
    js+=b' '*((-len(js))%4)
    size=12+8+len(js)+8+len(blob)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('wb') as f:
        f.write(struct.pack('<4sII',b'glTF',2,size))
        f.write(struct.pack('<I4s',len(js),b'JSON'));f.write(js)
        f.write(struct.pack('<I4s',len(blob),b'BIN\0'));f.write(blob)


def hierarchy(joints):
    parents=[];stack=[]
    for i,j in enumerate(joints):
        name,depth=j['record'][:2];depth=int(depth)
        if depth<1 or depth>len(stack)+1:raise ValueError(f'Invalid depth at joint {i}')
        stack=stack[:depth-1]
        parent=stack[-1] if stack else None
        if i and parent is None:raise ValueError(f'Unexpected extra root at {i}')
        parents.append(parent);stack.append(i)
    return parents


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--v7',required=True,type=Path,help='v7.1 skinned GLB')
    p.add_argument('--hierarchy',required=True,type=Path,help='Raw JSON from inspect_amh_hierarchy.py')
    p.add_argument('-o','--output',required=True,type=Path)
    args=p.parse_args()
    report=json.loads(args.hierarchy.read_text(encoding='utf-8'))
    joints=report['joints'];limbs=report['limbs'];clusters=report['clusters']
    if len(joints)!=27 or len(limbs)!=27 or len(clusters)!=58:
        raise ValueError('Expected Marion: 27 joints, 27 limbs, 58 clusters')
    parents=hierarchy(joints)
    doc,blob=load(args.v7)
    nodes=doc['nodes'];scene=doc['scenes'][doc.get('scene',0)]
    skin=doc['skins'][0];deforms=list(skin['joints'])
    if len(deforms)!=58:raise ValueError('Expected 58 v7.1 deformation joints')
    for node in deforms:
        if 'children' in nodes[node]:raise ValueError('Deformation joint already has children')
    # Original limb records: [flags, cluster_count, first_cluster, pivot, matrix, offset].
    pivots=np.array([l['record'][3] for l in limbs],dtype=np.float64)
    if pivots.shape!=(27,3):raise ValueError('Unexpected pivot data')
    owner=[None]*58
    for i,l in enumerate(limbs):
        rec=l['record'];count=int(rec[1]);first=int(rec[2])
        if first<0 or count<0 or first+count>58:raise ValueError('Invalid cluster range')
        for c in range(first,first+count):
            if owner[c] is not None:raise ValueError(f'Overlapping cluster ownership: {c}')
            owner[c]=i
    # The BIPED and HEAD records have zero clusters, so all 58 should be assigned.
    if any(o is None for o in owner):
        raise ValueError('Unassigned clusters: '+str([i for i,o in enumerate(owner) if o is None]))
    controls=[]
    for i,j in enumerate(joints):
        parent=parents[i]
        local=pivots[i]-(pivots[parent] if parent is not None else 0)
        controls.append(len(nodes))
        nodes.append({'name':f"CTRL_{i:02d}_{j['record'][0]}",
                      'translation':local.astype(float).tolist(),'children':[]})
    for i,parent in enumerate(parents):
        if parent is not None:nodes[controls[parent]]['children'].append(controls[i])
    for c,owner_i in enumerate(owner):
        nodes[controls[owner_i]]['children'].append(deforms[c])
    # Previously deform joints were scene roots. Now they are children of controls.
    scene['nodes']=[n for n in scene.get('nodes',[]) if n not in deforms]
    scene['nodes'].append(controls[0])
    # Rebase animated translation: world = pivot + (old_world_translation - pivot).
    changed=set()
    for animation in doc.get('animations',[]):
        for channel in animation.get('channels',[]):
            target=channel['target'];node=target.get('node')
            if node not in deforms or target.get('path')!='translation':continue
            c=deforms.index(node);offset=pivots[owner[c]]
            sampler=animation['samplers'][channel['sampler']]
            old=read_accessor(doc,blob,sampler['output'])
            # Duplicate accessor, so other samplers cannot be changed accidentally.
            sampler['output']=add_vec3(doc,blob,old-offset)
            changed.add(c)
    if len(changed)!=58:raise ValueError(f'Expected 58 animated translations, found {len(changed)}')
    # Also rebase default transforms for viewers that do not play animations.
    for c,node_id in enumerate(deforms):
        old=np.asarray(nodes[node_id].get('translation',[0,0,0]),dtype=float)
        nodes[node_id]['translation']=(old-pivots[owner[c]]).tolist()
    doc.setdefault('extras',{})['outcastV8']={
        'description':'27 static controls, 58 animated deformation joints; preserves v7.1 deformation',
        'parents':parents,'clusterOwners':owner}
    save(args.output,doc,blob)
    print(f'Wrote {args.output}: 27 control nodes, 58 deform joints, {len(changed)} rebased translation channels')
    print('Joint parents:',parents)
    print('Compare against v6 with compare_v6_v7_vertices.py before accepting v8.')

if __name__=='__main__':main()
