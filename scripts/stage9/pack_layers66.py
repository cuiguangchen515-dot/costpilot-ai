"""Package four PNG captures only. Does not certify native layer contents."""
from pathlib import Path
import sys,hashlib,struct,zipfile,zlib


def pack(folder):
    items={}
    pins=set()
    for name in ('top','in1','in2','bottom'):
        file=folder/(name+'.png')
        data=file.read_bytes()
        if not data.startswith(b'\x89PNG\r\n\x1a\n') or data[12:16]!=b'IHDR':
            raise ValueError('Expected PNG: '+file.name)
        width,height=struct.unpack('>II',data[16:24])
        idx=8
        image=hashlib.sha256()
        count=0
        while idx<len(data):
            length=int.from_bytes(data[idx:idx+4],'big')
            chunk=data[idx+4:idx+8+length]
            crc=data[idx+8+length:idx+12+length]
            if len(crc)!=4 or int.from_bytes(crc,'big')!=zlib.crc32(chunk):
                raise ValueError('Broken PNG: '+file.name)
            if chunk[:4]==b'IDAT':
                image.update(chunk[4:])
                count+=length
            idx+=length+12
            if chunk[:4]==b'IEND':
                break
        if not count or idx!=len(data) or chunk!=b'IEND':
            raise ValueError('Incomplete PNG: '+file.name)
        if image.digest() in pins:
            raise ValueError('Repeated PNG image data: '+file.name)
        pins.add(image.digest())
        print(file.name,width,height)
        items[file.name]=data
    items['SHA256SUMS']=''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in items.items()).encode()
    target=folder.parent/'Muse_return_S66_Layers.zip'
    with zipfile.ZipFile(target,'x',8,compresslevel=9) as z:
        for k,v in items.items():
            z.writestr(k,v)
    print(target.name,target.stat().st_size,'bytes | visual review pending')


if __name__=='__main__':
    pack(Path(sys.argv[1] if len(sys.argv)>1 else 'shots').resolve())
