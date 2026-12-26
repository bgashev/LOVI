import base64,ctypes,io,os,subprocess,sys,tempfile,threading,time
sys.path.insert(0,os.getcwd())
os.environ.setdefault("APPDATA",tempfile.mkdtemp())
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
app=QApplication([])
from lovi import widgets; widgets._still=False
import numpy as np
from lovi.hotkey import guard,morph,system
user=system.user; u2=ctypes.WinDLL("user32")
print("still",widgets.reduced_motion(),"dpr",app.primaryScreen().devicePixelRatio(),flush=True)
settings={"layout_show":"wave"}
veil=morph.Veil(lambda:settings)
g=guard.Guard(); g.board=guard.Board(); g.veil=veil; g.on=True; g.known=(True,True); g.kazakh=False
g.leave=set(); bare=[]; g.bare.connect(lambda a,b:bare.append((a,b)))
fixed=[]; g.fixed.connect(lambda a,b:fixed.append((a,b)))
threading.Thread(target=g.fix,daemon=True).start()
def spin(s):
    e=time.time()+s
    while time.time()<e: app.processEvents(); time.sleep(.002)
def find(title,sec=25):
    e=time.time()+sec
    while time.time()<e:
        out=[]
        kind=ctypes.WINFUNCTYPE(ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p)
        def f(h,_):
            b=ctypes.create_unicode_buffer(300); u2.GetWindowTextW(ctypes.c_void_p(h),b,300)
            if u2.IsWindowVisible(ctypes.c_void_p(h)) and any(t.lower() in b.value.lower() for t in title): out.append((h,b.value))
            return 1
        u2.EnumWindows(kind(f),0)
        if out: return out[0]
        spin(.3)
    return None
def png(a):
    a=np.ascontiguousarray(a); im=QImage(a.tobytes(),a.shape[1],a.shape[0],a.shape[1]*3,QImage.Format_BGR888)
    from PySide6.QtCore import QBuffer,QByteArray
    q=QByteArray(); b=QBuffer(q); b.open(QBuffer.WriteOnly); im.save(b,"PNG"); return base64.b64encode(bytes(q)).decode()
def run(name,title,kinds):
    w=find(title)
    if not w: print(name,"НЕТ ОКНА",flush=True); return
    h=w[0]
    user.SetForegroundWindow(ctypes.c_void_p(h)); system.focus(h); spin(1.2)
    if name in ("edge","chrome"):
        x,y,ww,hh=system.rect(h); u2.SetCursorPos(x+300,y+290); u2.mouse_event(2,0,0,0,0); u2.mouse_event(4,0,0,0,0); spin(.6); guard.field(); spin(1.5)
    cls=ctypes.create_unicode_buffer(99); u2.GetClassNameW(ctypes.c_void_p(g.board.focus()),cls,99); print("класс",cls.value,"поле",guard.field())
    print(name,w[1],"front",user.GetForegroundWindow()==h,flush=True)
    full=morph.snap((0,0,1024,768)); print("SHOT"+name+"_full",png(full[::2,::2]),flush=True)
    for word,made,kind,film in kinds:
        settings["layout_show"]=kind; morph.Veil.FILM=film; veil.told=""
        g.board.put(word); spin(.35)
        t=time.perf_counter(); box=veil.where(word); dt=(time.perf_counter()-t)*1000
        front=user.GetForegroundWindow(); g.window=front
        g.held=[(0x20,57,False,False,())]; g.hold=True; g.since=time.monotonic()
        n=len(bare); start=time.monotonic(); frames=[]; shown=False
        g.jobs.put(("fix",word,(made,False),[]," ",front))
        while time.monotonic()-start<1.9:
            app.processEvents()
            shown|=veil.show_ is not None
            if film and box and veil.began is not None:
                x,y,bw,bh=box; frames.append((time.monotonic()-veil.began,morph.snap((x-10,max(0,y-bh),bw+50,bh*3))))
            time.sleep(.004)
        good=veil.where(made+" ") or veil.where(made+chr(160))
        print(f"{name}|{word}>{made}|{kind}|где {box} {dt:.1f} мс|{veil.told}|{veil.finder.one.why}|показал {shown}|капля {len(bare)>n}|текст верный {bool(good)}|кадров {len(frames)} невидим {getattr(veil,'unseen',None)}",flush=True)
        if frames:
            pick=[min(frames,key=lambda f:abs(f[0]-t)) for t in (.03,.12,.22,.32,.42,.55,.7,.85,1.0)]
            print(f"SHOT{name}_{kind}",png(np.hstack([f[1] for f in pick])),flush=True)
L=("ghbdtn","привет"); O=("првиет","привет"); W=("цщкв","word")
all_=[(*L,k,True) for k in morph.LONG]+[(*O,"swap",True)]
quick=[(*L,"wave",True),(*O,"swap",True),(*W,"drum",True),(*L,"wave",False),(*O,"dust",False),(*W,"ink",False)]
subprocess.Popen(["notepad.exe"]); run("notepad",["Notepad","Untitled"],quick)
page=os.path.join(tempfile.gettempdir(),"p.html")
open(page,"w",encoding="utf-8").write('<meta charset=utf-8><title>LOVITEST</title><body style="margin:0;background:#17212b"><div id=a contenteditable style="margin:150px 60px;padding:14px 18px;border-radius:18px;background:#242f3d;color:#fff;font:19px Segoe UI;outline:0;min-height:80px">&nbsp;</div><script>a.focus();getSelection().collapse(a,1);setInterval(()=>document.hasFocus()&&document.activeElement!==a&&a.focus(),200)</script>')
for nm,exe in (("edge",r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),("chrome",r"C:\Program Files\Google\Chrome\Application\chrome.exe")):
    if os.path.exists(exe):
        subprocess.Popen([exe,"--no-first-run","--no-default-browser-check","--new-window","--user-data-dir="+tempfile.mkdtemp(),"file:///"+page.replace("\\","/")]); spin(4); run(nm,["LOVITEST"],quick); subprocess.run(["taskkill","/f","/im",os.path.basename(exe)],capture_output=True); spin(1)
qt=os.path.join(tempfile.gettempdir(),"q.py")
open(qt,"w").write('from PySide6.QtWidgets import *\na=QApplication([]);w=QTextEdit();w.setWindowTitle("QTTEST");w.resize(600,300);w.setStyleSheet("font-size:22px");w.show();a.exec()')
subprocess.Popen([sys.executable,qt]); run("qt",["QTTEST"],quick[:2])
ps='Add-Type -AssemblyName PresentationFramework;$w=New-Object Windows.Window;$w.Title="WPFTEST";$w.Width=600;$w.Height=300;$t=New-Object Windows.Controls.TextBox;$t.FontSize=20;$t.AcceptsReturn=$true;$w.Content=$t;$w.Add_ContentRendered({$t.Focus()});$w.ShowDialog()'
subprocess.Popen(["powershell","-STA","-NoProfile","-Command",ps]); run("wpf",["WPFTEST"],quick)
code=r"C:\Program Files\Microsoft VS Code\Code.exe"
user.SetProcessDPIAware
import json
# Dock на настоящей Windows: картинки всех доков и мест
try:
    from lovi.dock import service as ds, wild, win, shelf
    from PySide6.QtWidgets import QWidget
    class Host(QWidget):
        settings={}
        def wake(self): pass
        def notice(self,w): print("notice",w)
    host=Host(); d=ds.Dock(host) if hasattr(ds,"Dock") else ds.shared(host)
    d.set(bar=False,room=False)
    d.pin_paths([r"C:\\Windows\\explorer.exe",r"C:\\Windows\\System32\\notepad.exe",r"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",r"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",r"C:\\Windows\\System32\\mspaint.exe",r"C:\\Windows\\System32\\calc.exe",r"C:\\Program Files\\Git\\git-bash.exe"])
    d.set(on=True); subprocess.run(["taskkill","/f","/im","notepad.exe"],capture_output=True); spin(3)
    print("панель",win.panel(app.primaryScreen()),"что на экране",d.bar.sight,"экран",app.primaryScreen().geometry())
    sw=app.primaryScreen().geometry()
    for k in ["",*wild.SCENES]:
        d.set(wild=k); u2.SetCursorPos(sw.width()//2+60,sw.height()-win.panel(app.primaryScreen())-60); spin(1.6)
        a=morph.snap((0,sw.height()-330,sw.width(),330)); print("SHOTdock_"+(k or "plain"),png(a),flush=True)
        t=time.perf_counter(); n=0
        while time.perf_counter()-t<1: d.bar.repaint(); n+=1
        print("dock",k,"кадр",round(1000/n,2),"мс",flush=True)
    d.set(wild="",theme="light",tint="",clear=20,round=100); spin(1); print("SHOTdock_light",png(morph.snap((0,sw.height()-330,sw.width(),330))))
    d.set(on=False)
except Exception:
    import traceback; traceback.print_exc()
sys.stdout.flush(); sys.stderr.flush()
g.jobs.put(None)
os._exit(0)
