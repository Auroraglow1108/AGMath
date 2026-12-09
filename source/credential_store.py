"""Per-Windows-user DPAPI storage. Never bundle a private provider key."""
import base64,ctypes,json,sys
from pathlib import Path
from ctypes import wintypes
class Blob(ctypes.Structure):
 _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_ubyte))]
def _crypt(raw,decrypt=False):
 if sys.platform!='win32':raise ValueError('API 密钥加密保存需要 Windows。')
 buffer=ctypes.create_string_buffer(raw);source=Blob(len(raw),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)));target=Blob()
 crypt=ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
 crypt.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)];crypt.restype=wintypes.BOOL
 if not crypt(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target)):raise ValueError('无法读取已保存密钥，请重新输入 API Key。' if decrypt else '无法加密保存 API Key。')
 try:return ctypes.string_at(target.pbData,target.cbData)
 finally:
  ctypes.windll.kernel32.LocalFree.argtypes=[ctypes.c_void_p];ctypes.windll.kernel32.LocalFree.restype=ctypes.c_void_p;ctypes.windll.kernel32.LocalFree(target.pbData)
def path():
 from core import ROOT
 return ROOT/'data'/'api-secret.json'
def save_key(key,host=""):
 key=key.strip()
 if not key:raise ValueError('请输入 API Key。')
 encrypted=base64.b64encode(_crypt(key.encode('utf8'))).decode();p=path();temp=p.with_suffix('.tmp');temp.write_text(json.dumps({'version':1,'host':host,'protected_key':encrypted}),encoding='utf8');temp.replace(p)
def load_key(host=None):
 p=path()
 if not p.exists():return ''
 try:
  data=json.loads(p.read_text(encoding='utf8'))
  if host is not None and data.get('host','')!=host:return ''
  return _crypt(base64.b64decode(data['protected_key']),True).decode('utf8')
 except Exception as e:raise ValueError('密钥无法解密，请在 AI 接入中重新输入。') from e
def has_key():return path().exists()
def clear_key():path().unlink(missing_ok=True)

