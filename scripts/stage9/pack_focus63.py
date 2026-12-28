"""Package only five new cropped PNGs. A human still checks the selected nets."""
import hashlib
from pathlib import Path
import struct
import sys
import zipfile

NETS = ['LED_IO','LED_A','SWIO','SCL','SDA']


def pack(folder):
    files = {}
    for name in NETS:
        file = folder/(name+'.png')
        if not file.is_file():
            raise ValueError('Missing '+file.name)
        raw = file.read_bytes()
        if raw[:8]!=b'\x89PNG\r\n\x1a\n' or raw[12:16]!=b'IHDR' or raw[-8:-4]!=b'IEND':
            raise ValueError('Expected PNG: '+file.name)
        size = struct.unpack('>II',raw[16:24])
        if min(size)<120:
            raise ValueError('Too small: '+file.name)
        if raw in files.values():
            raise ValueError('Duplicate screenshot: '+file.name+' / '+next(k for k,v in files.items() if v==raw))
        files[file.name]=raw
    summary=''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in files.items())
    files['SHA256SUMS']=summary.encode()
    out=folder.parent/'Muse_return_S63_Focus.zip'
    with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for k,v in files.items():
            z.writestr(k,v)
    print(out.name,out.stat().st_size,'bytes | five distinct files, visual review pending')


if __name__=='__main__':
    pack(Path(sys.argv[1] if len(sys.argv)>1 else 'shots').resolve())
