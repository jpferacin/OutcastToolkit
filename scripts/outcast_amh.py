"""Outcast AMH first-LOD OBJ/MTL exporter; texture manifest and optional PNG linking."""
import argparse, csv, math, struct
from pathlib import Path

def parse(data):
    def u32(p):
        if p < 0 or p+4 > len(data): raise ValueError(f'Truncated at {p}')
        return struct.unpack_from('<I',data,p)[0]
    if u32(0)!=0x6e71 or u32(4)!=0x05463c98: raise ValueError('Not an Outcast AMH')
    p=u32(20)
    if p+20>len(data): raise ValueError('Bad object offset')
    lods=u32(p+16);p+=20+8
    def array(count_size, unit, limit=100000):
        nonlocal p
        n=u32(p);p+=4
        if n>limit or p+n*unit>len(data): raise ValueError(f'Invalid array at {p-4}: {n} x {unit}')
        start=p;p+=n*unit
        return n,start
    nv,vp=array(4,16)
    vertices=[struct.unpack_from('<3f',data,vp+i*16) for i in range(nv)]
    nf,fp=array(4,8)
    faces=[struct.unpack_from('<3HBB',data,fp+i*8) for i in range(nf)]
    if any(max(f[:3])>=nv for f in faces): raise ValueError('Invalid polygon vertex index')
    ni,_=array(4,6)
    if ni!=nf: raise ValueError('Polyinfo count mismatch')
    p+=4
    nn,_=array(4,12)
    if nn!=nv: raise ValueError('Normal count mismatch')
    np,_=array(4,12)
    if np!=nf: raise ValueError('Face normal count mismatch')
    p+=4
    nu,up=array(4,24)
    if nu!=nf: raise ValueError('UV count mismatch')
    uvs=[]
    for i in range(nf*3):
        uf,ui,vf,vi=struct.unpack_from('<HhHh',data,up+i*8)
        uvs.append((ui+uf/65535., -(vi+vf/65535.)))
    ntex=u32(p);p+=4
    if ntex>256: raise ValueError('Too many texture groups')
    slots=[]
    for i in range(ntex):
        p+=4; names=[]
        for j in range(4):
            length=u32(p);p+=4
            if length>1024 or p+length>len(data): raise ValueError('Bad texture string')
            names.append(data[p:p+length].split(b'\0')[0].decode('latin1').strip());p+=length
        p+=12;slots.append(names)
    if p>len(data): raise ValueError('Truncated materials')
    return lods,vertices,faces,uvs,slots

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source',type=Path)
    ap.add_argument('-o','--output',type=Path)
    ap.add_argument('--png-dir',type=Path,help='Directory containing converted PNG textures')
    args=ap.parse_args()
    lods,verts,faces,uvs,slots=parse(args.source.read_bytes())
    out=args.output or args.source.with_suffix('.obj');out.parent.mkdir(parents=True,exist_ok=True)
    mtl=out.with_suffix('.mtl');manifest=out.with_name(out.stem+'_textures.csv')
    rows=[]
    with mtl.open('w',encoding='utf8') as f:
        for i,names in enumerate(slots):
            f.write(f'newmtl mat_{i}\nKd 1 1 1\nKa 0.2 0.2 0.2\n')
            for j,name in enumerate(names):
                if name:
                    stem=Path(name.replace('\\','/')).name
                    stem=stem.rsplit('.',1)[0] if stem.lower().endswith(('.btm','.png')) else stem
                    png=stem+'.png'
                    rows.append((i,j,name,png))
                    if j==0:
                        candidate=out.parent/png
                        if args.png_dir and (args.png_dir/png).is_file():
                            candidate=args.png_dir/png
                        if candidate.is_file(): f.write(f'map_Kd {candidate.resolve().as_posix()}\n')
            f.write('\n')
    with manifest.open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['material','slot','original_reference','expected_png']);w.writerows(rows)
    with out.open('w',encoding='utf8') as f:
        f.write(f'mtllib {mtl.name}\no {args.source.stem}_LOD0\n')
        for v in verts:
            if not all(math.isfinite(x) for x in v): raise ValueError('Invalid vertex')
            f.write('v %.9g %.9g %.9g\n'%tuple(x/8 for x in v))
        for u,v in uvs:f.write(f'vt {u:.9g} {v:.9g}\n')
        last=None
        for i,(a,b,c,tex,flag) in enumerate(faces):
            if tex>=len(slots): raise ValueError(f'Face {i} invalid texture group {tex}')
            if tex!=last:f.write(f'usemtl mat_{tex}\n');last=tex
            f.write(f'f {a+1}/{3*i+1} {b+1}/{3*i+2} {c+1}/{3*i+3}\n')
    print(f'LOD count: {lods}; exported LOD 0: {len(verts)} vertices, {len(faces)} triangles; {len(slots)} material groups')
    print('Texture references:',len(rows))
    print('OBJ:',out,'\nMTL:',mtl,'\nManifest:',manifest)
if __name__=='__main__':main()
