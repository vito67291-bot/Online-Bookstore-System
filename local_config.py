"""Protect the app's generated database credential with Windows DPAPI."""
import ctypes, json, base64, os
from pathlib import Path
class DATA_BLOB(ctypes.Structure):
    _fields_=[("cbData",ctypes.c_uint32),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
def _dpapi(data,encrypt):
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    inp=DATA_BLOB(len(data),buf);out=DATA_BLOB()
    crypt=ctypes.windll.crypt32
    if encrypt:
        ok=crypt.CryptProtectData(ctypes.byref(inp),None,None,None,None,1,ctypes.byref(out))
    else:
        ok=crypt.CryptUnprotectData(ctypes.byref(inp),None,None,None,None,1,ctypes.byref(out))
    if not ok: raise ctypes.WinError()
    try: return ctypes.string_at(out.pbData,out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.pbData,ctypes.c_void_p))
def save(path,config):
    data=json.dumps(config,ensure_ascii=False).encode('utf-8')
    if os.name=='nt':
        path.write_text(json.dumps({"windows_dpapi":base64.b64encode(_dpapi(data,True)).decode("ascii")}),encoding='utf-8')
    else:
        with os.fdopen(os.open(str(path),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",encoding='utf-8') as f:
            f.write(data.decode('utf-8'))
def load(path):
    if not path.exists():return {}
    obj=json.loads(path.read_text(encoding='utf-8'))
    if "windows_dpapi" in obj:return json.loads(_dpapi(base64.b64decode(obj['windows_dpapi']),False))
    return obj
