"""Experimental v9.2: alternate 27-joint rigid transforms and skin weights.
Uses v9.1 GLB as initial rig and v6 morph GLB as ground truth.
Assumes the mesh node has identity world transform (as in our exporters).
"""
import argparse
from pathlib import Path
import numpy as np
from scipy.optimize import nnls
from scipy.spatial.transform import Rotation
from outcast_amh_weights import load,get,add,save,animation_matrices

def rigid_fit(x,y,w):
    sw=w.sum()
    if sw<1e-10:return None
    xc=np.sum(x*w[:,None],axis=0)/sw
    yc=np.sum(y*w[:,None],axis=0)/sw
    H=((x-xc)*w[:,None]).T@(y-yc)
    u,s,vt=np.linalg.svd(H)
    R=(u@np.diag([1,1,np.linalg.det(u@vt)])@vt).T
    return R,yc-R@xc

def poses(d,b):
    result=[]
    for p in d['meshes'][0]['primitives']:
        x=get(d,b,p['attributes']['POSITION']).astype(float)
        result.append(np.stack([x]+[x+get(d,b,t['POSITION']) for t in p['targets']]))
    return np.concatenate(result,axis=1)

def prediction(X,M,W):
    # M is (frames,joints,4,4), W is (vertices,joints).
    rot=np.einsum('fjab,vb->fvja',M[:,:,:3,:3],X)
    moved=rot+M[:,:,:3,3][:,None,:,:]
    return np.einsum('fvja,vj->fva',moved,W)

def error(X,Y,M,W):
    e=np.linalg.norm(prediction(X,M,W)-Y,axis=2)
    return float(np.sqrt(np.mean(e*e)))

def optimize_transforms(X,Y,M,W,passes):
    nf,nj=M.shape[:2]
    for f in range(1,nf):
        moved=np.einsum('jab,vb->vja',M[f,:,:3,:3],X)+M[f,:,:3,3][None,:,:]
        pred=np.einsum('vja,vj->va',moved,W)
        for _ in range(passes):
            for j in range(nj):
                w=W[:,j];mask=w>1e-5
                if mask.sum()<3:continue
                # Remove this joint's contribution and solve for its target.
                residual=Y[f,mask]-pred[mask]+w[mask,None]*moved[mask,j]
                desired=residual/w[mask,None]
                fit=rigid_fit(X[mask],desired,w[mask]**2)
                if fit is None:continue
                R,t=fit
                new=(R@X[mask].T).T+t
                pred[mask]+=w[mask,None]*(new-moved[mask,j])
                moved[mask,j]=new
                M[f,j,:3,:3]=R;M[f,j,:3,3]=t
    return M

def optimize_weights(X,Y,M,previous,max_influences,penalty):
    nf,nj=M.shape[:2];nv=len(X)
    A=np.empty((nv,nf,3,nj))
    for f in range(nf):
        A[:,f]=np.einsum('jab,vb->vja',M[f,:,:3,:3],X).transpose(0,2,1)+M[f,:,:3,3].T[None,:,:]
    W=np.zeros((nv,nj))
    for v in range(nv):
        design=A[v].reshape(nf*3,nj)
        target=Y[:,v,:].reshape(-1)
        mat=np.vstack([design,np.ones((1,nj))*penalty]);rhs=np.append(target,penalty)
        try:w,_=nnls(mat,rhs,maxiter=nj*20)
        except RuntimeError:w=previous[v].copy()
        selected=np.argsort(w)[-max_influences:]
        if w[selected].sum()<1e-12:selected=np.array([np.argmax(previous[v])])
        try:small,_=nnls(mat[:,selected],rhs,maxiter=nj*20)
        except RuntimeError:small=w[selected]
        if small.sum()<1e-12:small=np.ones(len(selected))
        W[v,selected]=small/small.sum()
    return W

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--v6',type=Path,required=True)
    p.add_argument('--v9',type=Path,required=True,help='v9.1 weighted GLB')
    p.add_argument('-o','--output',type=Path,required=True)
    p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--joint-passes',type=int,default=3)
    p.add_argument('--max-influences',type=int,default=4)
    a=p.parse_args()
    if a.rounds<1 or a.joint_passes<1 or not 1<=a.max_influences<=4:p.error('Invalid iteration counts')
    ref,rb=load(a.v6);d,b=load(a.v9)
    Y=poses(ref,rb)
    prims=d['meshes'][0]['primitives']
    X=np.concatenate([get(d,b,q['attributes']['POSITION']).astype(float) for q in prims])
    if len(X)!=Y.shape[1]:raise ValueError('Vertex count mismatch')
    nf=len(Y);M=animation_matrices(d,b,nf);nj=M.shape[1]
    W=np.zeros((len(X),nj));lengths=[];offset=0
    for q in prims:
        ids=get(d,b,q['attributes']['JOINTS_0']).astype(int)
        ws=get(d,b,q['attributes']['WEIGHTS_0']).astype(float)
        if ids.max()>=nj:raise ValueError('Invalid joint ID')
        np.add.at(W,(np.arange(offset,offset+len(ids))[:,None],ids),ws)
        lengths.append(len(ids));offset+=len(ids)
    if np.max(np.abs(W.sum(1)-1))>1e-3:raise ValueError('Weights not normalized')
    print('Initial RMS:',error(X,Y,M,W),flush=True)
    for r in range(a.rounds):
        oldM=M.copy();oldW=W.copy();old=error(X,Y,M,W)
        M=optimize_transforms(X,Y,M,W,a.joint_passes)
        W=optimize_weights(X,Y,M,W,a.max_influences,100.0)
        now=error(X,Y,M,W)
        if now>old:
            M=oldM;W=oldW
            print(f'Round {r+1}: rejected (RMS {now:.9g} > {old:.9g})',flush=True)
            break
        print(f'Round {r+1}: RMS {now:.9g}',flush=True)
    # Convert optimized skin matrices back into hierarchical local joint TRS.
    skin=d['skins'][0];joint_nodes=skin['joints'];nodes=d['nodes']
    ib=get(d,b,skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1)
    parent={}
    for i,node in enumerate(nodes):
        for child in node.get('children',[]):parent[child]=i
    joint_index={node:i for i,node in enumerate(joint_nodes)}
    local_t=np.zeros((nf,nj,3),np.float32);local_q=np.zeros((nf,nj,4),np.float32)
    for f in range(nf):
        world=np.array([M[f,j]@np.linalg.inv(ib[j]) for j in range(nj)])
        for j,node in enumerate(joint_nodes):
            pn=parent.get(node)
            L=world[j] if pn not in joint_index else np.linalg.inv(world[joint_index[pn]])@world[j]
            local_t[f,j]=L[:3,3]
            local_q[f,j]=Rotation.from_matrix(L[:3,:3]).as_quat()
    anim=d['animations'][0]
    for ch in anim['channels']:
        node=ch['target']['node'];kind=ch['target']['path']
        if node not in joint_index or kind not in ('translation','rotation'):continue
        j=joint_index[node];values=local_t[:,j] if kind=='translation' else local_q[:,j]
        sampler=anim['samplers'][ch['sampler']]
        sampler['output']=add(d,b,np.asarray(values,dtype=np.float32),'VEC3' if kind=='translation' else 'VEC4')
    # Update default pose to frame zero for importers that don't start animation.
    for j,node in enumerate(joint_nodes):
        nodes[node]['translation']=local_t[0,j].astype(float).tolist()
        nodes[node]['rotation']=local_q[0,j].astype(float).tolist()
    offset=0
    for q,length in zip(prims,lengths):
        ids=np.zeros((length,4),np.uint16);ws=np.zeros((length,4),np.float32)
        for k,v in enumerate(range(offset,offset+length)):
            selected=np.argsort(W[v])[-a.max_influences:][::-1]
            ids[k,:len(selected)]=selected
            ws[k,:len(selected)]=W[v,selected]
        q['attributes']['JOINTS_0']=add(d,b,ids,'VEC4',34962)
        q['attributes']['WEIGHTS_0']=add(d,b,ws,'VEC4',34962)
        offset+=length
    save(a.output,d,b)
    print('Wrote:',a.output)
    for f in [0,10,20,30,nf-1]:
        if f<nf:
            e=np.linalg.norm(prediction(X,M,W)[f]-Y[f],axis=1)
            print(f'Frame {f}: RMS={np.sqrt(np.mean(e*e)):.9g} max={e.max():.9g}')
    print('Validate the GLB with compare_v6_v7_vertices.py.')
if __name__=='__main__':main()
