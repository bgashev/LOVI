import base64,ctypes,os,sys,tempfile,time
sys.path.insert(0,os.getcwd()); os.environ["APPDATA"]=tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication,QWidget
app=QApplication([])
from lovi import widgets; widgets._still=False
from lovi.dock import service as ds,win,bar
from lovi.hotkey import morph
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtCore import QBuffer,QByteArray
u=ctypes.WinDLL("user32")
def png(a):
    a=np.ascontiguousarray(a); im=QImage(a.tobytes(),a.shape[1],a.shape[0],a.shape[1]*3,QImage.Format_BGR888); q=QByteArray(); b=QBuffer(q); b.open(QBuffer.WriteOnly); im.save(b,"PNG"); return base64.b64encode(bytes(q)).decode()
def spin(s):
    e=time.time()+s
    while time.time()<e: app.processEvents(); time.sleep(.001)
class Host(QWidget):
    settings={}
    def wake(s): pass
    def notice(s,w): print("notice",w)
host=Host(); d=ds.shared(host)
d.pin_paths([r"C:\Windows\explorer.exe",r"C:\Program Files\Google\Chrome\Application\chrome.exe",r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",r"C:\Windows\System32\mspaint.exe"])
u.SetCursorPos(500,200); d.set(on=True); spin(3); b=d.bar
print("панель",b.panel,"экран",app.primaryScreen().geometry())
def at(x,y,s=1.2): u.SetCursorPos(x,y); spin(s); return round(b.row.shown,2)
d.set(hide=True)
print("спрятан",at(500,200,2)); print("край 767:",at(520,767)); print("ушёл",at(500,200,2)); print("над панелью 716:",at(520,716)); print("ушёл",at(500,200,2)); print("в стороне:",at(330,716)); print("ушёл",at(500,200,2)); print("на панели 745:",at(520,745)); at(500,200,1)
d.set(hide=False)
n=[0]; real=bar.Bar.paintEvent
def count(self,e): n[0]+=1; real(self,e)
bar.Bar.paintEvent=count
for k,pos in (("lava","b"),("lava","t"),("rope","t"),("lens","b")):
    d.set(wild=k,pos=pos); spin(1.5); n[0]=0; c=time.process_time(); spin(2); c=time.process_time()-c
    print(k,pos,"кадров/с",n[0]/2,"процессор",round(c/2*100),"% одного ядра"); y=0 if pos=="t" else 548
    print("SHOTd_"+k+pos,png(morph.snap((0,y,1024,220))),flush=True)
at(560,690); print("SHOTd_lensm",png(morph.snap((0,548,1024,220)))); sys.stdout.flush(); os._exit(0)
