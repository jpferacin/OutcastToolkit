"""Outcast v6 OCLF-style AMH + ANM to animated GLB (baked morph targets).

Requires: numpy, scipy, and outcast_amh.py + outcast_amh_v3.py beside this file.
This exports sampled, posed geometry as shape-key animation, NOT a skinned armature.
"""
import argparse, json, struct, mimetypes
from pathlib import Path
import numpy as np
from outcast_amh import parse
from outcast_amh_v3 import decode_skeleton, anim
from outcast_v6_skinning_corrected import pose

class GLB:
    def __init__(self):
        self.data=bytearray()
        self.views=[]
        self.accessors=[]
    def add(self, array, kind, target=None, bounds=False):
        a=np.ascontiguousarray(array)
        while len(self.data)%4:self.data.append(0)
        start=len(self.data)
        self.data.extend(a.tobytes())
        view={'buffer':0,'byteOffset':start,'byteLength':a.nbytes}
        if target:view['target']=target
        vid=len(self.views);self.views.append(view)
        ct={np.dtype('float32'):5126,np.dtype('uint16'):5123,np.dtype('uint32'):5125}[a.dtype]
        acc={'bufferView':vid,'componentType':ct,'count':len(a),'type':kind}
        if bounds:
            acc['min']=a.min(axis=0).astype(float).tolist() if a.ndim>1 else [float(a.min())]
            acc['max']=a.max(axis=0).astype(float).tolist() if a.ndim>1 else [float(a.max())]
        idx=len(self.accessors);self.accessors.append(acc)
        return idx
    def image(self,path):
        while len(self.data)%4:self.data.append(0)
        start=len(self.data);raw=path.read_bytes();self.data.extend(raw)
        idx=len(self.views);self.views.append({'buffer':0,'byteOffset':start,'byteLength':len(raw)})
        return idx
    def write(self,path,doc):
        doc['buffers']=[{'byteLength':len(self.data)}]
        doc['bufferViews']=self.views;doc['accessors']=self.accessors
        js=json.dumps(doc,separators=(',',':'),ensure_ascii=False).encode('utf8')
        js+=b' ' * ((-len(js))%4)
        data=bytes(self.data);data+=b'\0'*((-len(data))%4)
        total=12+8+len(js)+8+len(data)
        with path.open('wb') as f:
            f.write(struct.pack('<4sII',b'glTF',2,total))
            f.write(struct.pack('<I4s',len(js),b'JSON'));f.write(js)
            f.write(struct.pack('<I4s',len(data),b'BIN\0'));f.write(data)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path,help='Original .amh')
    p.add_argument('--animation',type=Path,required=True,help='Original .anm')
    p.add_argument('-o','--output',type=Path,required=True,help='Output .glb')
    p.add_argument('--textures',type=Path,help='Directory with converted PNGs (defaults to output directory)')
    p.add_argument('--fps',type=float,default=25.0,help='Playback FPS, default 25 (assumed, not established game rate)')
    p.add_argument('--step',type=int,default=2,help='Sample every Nth frame (default 2)')
    p.add_argument('--max-frames',type=int,default=200)
    args=p.parse_args()
    if args.fps<=0 or args.step<=0 or args.max_frames<2:p.error('Invalid fps/step/max-frames')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if args.output.suffix.lower()!='.glb':p.error('Output must end in .glb')
    d=args.source.read_bytes();lods,verts,faces,uvs,slots=parse(d)
    clusters,limbs,joints=decode_skeleton(d)
    count,channels=anim(args.animation.read_bytes())
    frame_ids=list(range(0,count,args.step))[:args.max_frames]
    if len(frame_ids)<2:p.error('Need at least two sampled frames')
    base=np.asarray(verts,dtype=np.float64)
    posed=[]
    for f in frame_ids:
        xyz,touched=pose(verts,clusters,limbs,joints,channels,f)
        if touched!=len(verts) or not np.isfinite(xyz).all():raise ValueError(f'Invalid posed frame {f}')
        posed.append((xyz/8).astype(np.float32))
    nkeys=len(posed)-1
    glb=GLB()
    doc={'asset':{'version':'2.0','generator':'Outcast AMH v4 baked morph exporter'},
         'scene':0,'scenes':[{'nodes':[0]}], 'nodes':[{'mesh':0,'name':args.source.stem}],
         'meshes':[{'name':args.source.stem,'primitives':[],'weights':[0.0]*nkeys,
                    'extras':{'targetNames':[f'frame_{f}' for f in frame_ids[1:]]}}],
         'materials':[],'images':[],'textures':[],'samplers':[{'magFilter':9729,'minFilter':9987,'wrapS':10497,'wrapT':10497}]}
    texdir=args.textures or args.output.parent
    for i,names in enumerate(slots):
        mat={'name':f'mat_{i}_{names[0]}','doubleSided':True,
             'pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':1}}
        name=names[0].strip()
        if name and not name.lower().startswith('color '):
            png=texdir/(Path(name).stem+'.png')
            if not png.is_file():
                # Windows filesystem case-insensitive, Linux sandbox isn't.
                png=next((x for x in texdir.glob('*.png') if x.stem.casefold()==Path(name).stem.casefold()),png)
            if png.is_file():
                view=glb.image(png)
                image_id=len(doc['images']);doc['images'].append({'bufferView':view,'mimeType':'image/png','name':png.name})
                tex_id=len(doc['textures']);doc['textures'].append({'sampler':0,'source':image_id})
                mat['pbrMetallicRoughness']['baseColorTexture']={'index':tex_id}
            else:print('MISSING texture:',png.name)
        doc['materials'].append(mat)
    # Preserve each triangle corner as a separate vertex for exact per-face UVs.
    for material in range(len(slots)):
        selected=[i for i,f in enumerate(faces) if f[3]==material]
        if not selected:continue
        original=np.asarray([faces[i][j] for i in selected for j in range(3)],dtype=np.int64)
        uv=np.asarray([(uvs[i*3+j][0], -uvs[i*3+j][1]) for i in selected for j in range(3)],dtype=np.float32)
        # OCLF UVs use negative V; glTF convention maps texture top to v=0.
        # The original exporter preserved these values, so preserve them here too.
        pos=posed[0][original]
        primitive={'attributes':{'POSITION':glb.add(pos,'VEC3',34962,True),
                                 'TEXCOORD_0':glb.add(uv,'VEC2',34962)},
                   'indices':glb.add(np.arange(len(original),dtype=np.uint16),'SCALAR',34963),
                   'material':material,'mode':4,'targets':[]}
        for frame in posed[1:]:
            delta=np.ascontiguousarray(frame[original]-pos,dtype=np.float32)
            primitive['targets'].append({'POSITION':glb.add(delta,'VEC3',34962)})
        doc['meshes'][0]['primitives'].append(primitive)
    times=np.asarray(frame_ids,dtype=np.float32)/args.fps
    weights=np.zeros((len(frame_ids),nkeys),dtype=np.float32)
    for i in range(1,len(frame_ids)):weights[i,i-1]=1
    tin=glb.add(times,'SCALAR',bounds=True)
    tout=glb.add(weights.reshape(-1),'SCALAR')
    doc['animations']=[{'name':args.animation.stem,'samplers':[{'input':tin,'output':tout,'interpolation':'STEP'}],
                        'channels':[{'sampler':0,'target':{'node':0,'path':'weights'}}]}]
    glb.write(args.output,doc)
    print(f'OK: {args.output} ({args.output.stat().st_size:,} bytes)')
    print(f'{len(frame_ids)} sampled frames from {count}; {len(faces)} triangles; {len(slots)} materials; {len(doc["images"])} embedded PNGs')
    print('OCLF-style v6 poses; morph targets (shape keys), not an editable skeleton.')

if __name__=='__main__':main()
