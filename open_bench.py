import os,sys,base64,tempfile
sys.path.insert(0,os.getcwd()); os.environ['APPDATA']=tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QBuffer,QByteArray
a=QApplication([])
from lovi.dock import faces,win
from lovi.hotkey import system
win.quiet_com(); seen={}
for n,p in system.installed():
    t=win.resolve(p) if p.lower().endswith('.lnk') else p
    seen.setdefault(n,(p,t))
s=r"C:\Windows\System32"
for f in ("mspaint","calc","notepad","taskmgr","control","mstsc","charmap","SnippingTool","magnify","osk","cleanmgr","regedit","cmd","msinfo32","resmon","perfmon","wordpad","dfrgui","psr","winver","eventvwr"):
    for d in (s,r"C:\Windows"):
        p=os.path.join(d,f+".exe")
        if os.path.exists(p): seen.setdefault(f,(p,p)); break
seen["explorer"]=(r"C:\Windows\explorer.exe",)*2
n=0
for name,(p,t) in list(seen.items())[:170]:
    try: im=faces.picture({"id":"x","k":"app","path":p,"target":t,"name":name,"args":""})
    except Exception as e: continue
    q=QByteArray(); b=QBuffer(q); b.open(QBuffer.WriteOnly); im.scaled(128,128).save(b,"PNG")
    print("ICON",base64.b64encode(name.encode()).decode(),base64.b64encode(os.path.basename(t).encode()).decode(),base64.b64encode(bytes(q)).decode()); n+=1
print("ВСЕГО",n,flush=True); os._exit(0)
