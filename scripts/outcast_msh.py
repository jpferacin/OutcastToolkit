"""Outcast static MSH -> textured OBJ/MTL; optional BTM -> PNG.
Requires Pillow only when --btm is used.
"""
import argparse
import math
import struct
from pathlib import Path


def u32(d,p):
    if p < 0 or p+4>len(d): raise ValueError('Truncated binary at offset '+str(p))
    return struct.unpack_from('<I',d,p)[0]


def read_msh(path):
    d=path.read_bytes()
    if len(d)<80 or u32(d,0)!=0x6e71 or u32(d,4)!=0x00553c98:
        raise ValueError('Expected static Outcast MSH')
    p=u32(d,20)+20+8
    n=u32(d,p);p+=4
    if not 0<n<100000 or p+n*16>len(d): raise ValueError('Invalid vertex array')
    vertices=[]
    for i in range(n):
        xyz=struct.unpack_from('<3f',d,p+i*16)
        if not all(math.isfinite(v) for v in xyz): raise ValueError('Nonfinite vertex')
        vertices.append(tuple(v/8 for v in xyz))
    p+=n*16
    nf=u32(d,p);p+=4
    if not 0<nf<100000 or p+nf*8>len(d): raise ValueError('Invalid face array')
    faces=[]
    for i in range(nf):
        a,b,c,tex,flag=struct.unpack_from('<3HBB',d,p+i*8)
        if max(a,b,c)>=n: raise ValueError('Bad face vertex index')
        faces.append((a,b,c,tex))
    p+=nf*8
    ni=u32(d,p);p+=4+ni*6+4
    if ni!=nf: raise ValueError('Unexpected polygon info count')
    nn=u32(d,p);p+=4+nn*12
    if nn!=n: raise ValueError('Unexpected normal count')
    np=u32(d,p);p+=4+np*12+4
    if np!=nf: raise ValueError('Unexpected face-normal count')
    nu=u32(d,p);p+=4
    if nu!=nf or p+nu*24>len(d): raise ValueError('Invalid UV table')
    uvs=[]
    for i in range(nu*3):
        uf,ui,vf,vi=struct.unpack_from('<HhHh',d,p+i*8)
        u=ui+uf/65535.0
        v=-(vi+vf/65535.0)
        uvs.append((u,v))
    p+=nu*24
    ntex=u32(d,p);p+=4
    if ntex>256: raise ValueError('Too many materials')
    names=[]
    for i in range(ntex):
        p+=4
        slots=[]
        for j in range(4):
            length=u32(d,p);p+=4
            if length>256 or p+length>len(d): raise ValueError('Bad material name')
            slots.append(d[p:p+length].decode('ascii','replace').rstrip('\0'))
            p+=length
        p+=12
        names.append(slots)
    return vertices,faces,uvs,names


def convert_btm(path,out):
    from PIL import Image
    d=path.read_bytes()
    if len(d)<56 or u32(d,0)!=0x6e71 or u32(d,4)!=0x04023750:
        raise ValueError('Invalid BTM')
    w,h,layers,bytes_count=struct.unpack_from('<4I',d,36)
    if not 0<w<=8192 or not 0<h<=8192 or not 0<layers<=4 or bytes_count!=w*h*layers:
        raise ValueError('Unsupported BTM layout')
    pixels=d[56:56+bytes_count]
    palette_offset=56+bytes_count
    if len(d)<palette_offset+56: raise ValueError('BTM palette missing')
    count=u32(d,palette_offset+52)
    if not 0<count<=256 or palette_offset+56+count*12>len(d): raise ValueError('Invalid BTM palette')
    colors=[]
    for i in range(count):
        rgb=u32(d,palette_offset+56+i*12+8)
        colors.append((rgb&255,(rgb>>8)&255,(rgb>>16)&255))
    outpixels=bytearray(w*h*3)
    for i in range(w*h):
        idx=pixels[i*layers]
        if idx>=count: raise ValueError('Palette index outside palette')
        outpixels[3*i:3*i+3]=bytes(colors[idx])
    Image.frombytes('RGB',(w,h),bytes(outpixels)).save(out)


def main():
    ap=argparse.ArgumentParser(description='Outcast static MSH to OBJ+MTL with UV and optional BTM texture')
    ap.add_argument('source',type=Path)
    ap.add_argument('-o','--output',type=Path,help='Output OBJ path')
    ap.add_argument('--btm',type=Path,help='Original BTM texture to convert to PNG')
    args=ap.parse_args()
    try:
        vertices,faces,uvs,slots=read_msh(args.source)
        obj=args.output or args.source.with_suffix('.obj');obj.parent.mkdir(parents=True,exist_ok=True)
        mtl=obj.with_suffix('.mtl')
        texture_name=(args.btm.name.removesuffix('.docx').removesuffix('.btm')+'.png') if args.btm else None
        if args.btm: convert_btm(args.btm,obj.parent/texture_name)
        with mtl.open('w',encoding='utf-8') as f:
            for i,slot in enumerate(slots):
                f.write(f'newmtl mat_{i}\nKd 1 1 1\nKa 0.2 0.2 0.2\n')
                png=texture_name if texture_name and (len(slots)==1 or args.btm.name.split('.')[0].lower() in [v.lower() for v in slot if v]) else None
                if png: f.write(f'map_Kd {png}\n')
                f.write('\n')
        with obj.open('w',encoding='utf-8') as f:
            f.write(f'mtllib {mtl.name}\no {args.source.stem}\n')
            for v in vertices:f.write('v %.8g %.8g %.8g\n'%v)
            for u,v in uvs:f.write(f'vt {u:.8g} {v:.8g}\n')
            previous=None
            for i,(a,b,c,tex) in enumerate(faces):
                if tex!=previous:
                    f.write(f'usemtl mat_{tex}\n');previous=tex
                f.write(f'f {a+1}/{i*3+1} {b+1}/{i*3+2} {c+1}/{i*3+3}\n')
        print(f'OK: {len(vertices)} vertices, {len(faces)} triangles, {len(slots)} materials')
        print(f'Wrote {obj}, {mtl}'+(f', {texture_name}' if texture_name else ''))
    except (OSError,ValueError,struct.error) as exc:
        ap.exit(1,f'FAIL: {exc}\n')

if __name__=='__main__':main()
