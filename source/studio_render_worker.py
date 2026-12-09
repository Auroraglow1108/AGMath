"""Single-process PDF renderer used by the continuous reader."""
import base64, json, os, sys
import pymupdf

def main():
    def pipe(stream, handle, mode):
        if stream is not None:return stream.buffer
        # PyInstaller's Windows GUI bootloader has no Python stdio streams.
        import ctypes,msvcrt
        get=ctypes.windll.kernel32.GetStdHandle
        get.argtypes=[ctypes.c_uint32];get.restype=ctypes.c_void_p
        fd=msvcrt.open_osfhandle(get(handle & 0xffffffff),os.O_BINARY | (os.O_RDONLY if mode=='rb' else os.O_WRONLY))
        return os.fdopen(fd,mode)
    incoming=pipe(sys.stdin,-10,'rb');outgoing=pipe(sys.stdout,-11,'wb')
    opened=None;doc=None
    try:
        for line in incoming:
            request=None
            try:
                request=json.loads(line)
                path=request['path']
                if path!=opened:
                    if doc is not None:doc.close()
                    doc=None;opened=None;doc=pymupdf.open(path);opened=path
                p=doc[request['page']]
                scale=min(request['width']/p.rect.width,2000/max(p.rect.width,p.rect.height))
                pix=p.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False)
                payload=base64.b64encode(pix.tobytes('png')).decode('ascii')
            except Exception:payload=''
            if isinstance(request,dict):
                response=dict(token=request['token'],page=request['page'],png=payload)
                outgoing.write(json.dumps(response).encode('ascii')+b'\n');outgoing.flush()
    finally:
        if doc is not None:doc.close()
