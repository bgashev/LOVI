"""Настоящий файл со стола тащим над значком свёрнутого окна: поднимется ли само и поднимет ли наш помощник."""
import ctypes,os,sys,time,subprocess
from ctypes import wintypes
sys.path.insert(0,os.path.abspath("src"))
os.environ.pop("QT_QPA_PLATFORM",None)
sys.modules.pop("lovi.comeback",None)
import importlib.util
import lovi
spec=importlib.util.spec_from_file_location("lovi.comeback","comeback_new.py"); cb=importlib.util.module_from_spec(spec); sys.modules["lovi.comeback"]=cb; spec.loader.exec_module(cb)
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("bgashev.lovi")
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import Qt,QTimer
u=ctypes.windll.user32
desk=os.path.join(os.path.expanduser("~"),"Desktop"); os.makedirs(desk,exist_ok=True)
pub=r"C:\Users\Public\Desktop"
app=QApplication(sys.argv)
def spin(s):
    e=time.monotonic()+s
    while time.monotonic()<e: app.processEvents(); time.sleep(.01)
class W(QWidget):
    got=None
    def __init__(s,frame):
        super().__init__(); s.setWindowTitle("LOVI Studio"); s.setAcceptDrops(True); s.resize(500,400); s.move(300,150)
        if not frame: s.setWindowFlags(Qt.Window|Qt.FramelessWindowHint|Qt.WindowMinMaxButtonsHint)
    def dragEnterEvent(s,e): e.acceptProposedAction()
    def dropEvent(s,e): s.got=[x.toLocalFile() for x in e.mimeData().urls()]; e.acceptProposedAction()
print("экран",u.GetSystemMetrics(0),u.GetSystemMetrics(1),"панель",bool(u.FindWindowW("Shell_TrayWnd",None)),sys.getwindowsversion())
ask=cb.Asker()
r=wintypes.RECT(); u.GetWindowRect(u.FindWindowW("Shell_TrayWnd",None),ctypes.byref(r)); print("панель",r.left,r.top,r.right,r.bottom)
def button():
    y=(r.top+r.bottom)//2; seen=[]
    for x in range(r.left+4,r.right,10):
        name,key=ask.said(x,y)
        if (name,key) not in seen: seen.append((name,key))
        if ask.ours(x,y,"LOVI Studio"): return x+12,y
    print("видно",seen[:14]); return None
# значок файла на столе: ищем через UIA
open(os.path.join(desk,"AAA.txt"),"w").write("x")
u.keybd_event(0x5B,0,0,0);u.keybd_event(0x44,0,0,0);u.keybd_event(0x44,0,2,0);u.keybd_event(0x5B,0,2,0); spin(3)
def icon():
    for x in range(20,700,30):
        for y in range(20,r.top-20,30):
            if ask.said(x,y)[0].startswith("AAA"): return x,y
def glide(a,b,s=.5):
    for n in range(26):
        u.SetCursorPos(int(a[0]+(b[0]-a[0])*n/25),int(a[1]+(b[1]-a[1])*n/25)); spin(s/25)
spot=icon(); print("файл",spot)
for name,frame,help_ in (("обычное окно с рамкой",True,False),("без рамки, как у LOVI",False,False),("без рамки с помощником",False,True)):
    w=W(frame); w.show(); spin(1); w.showMinimized(); spin(1.5)
    one=cb.Comeback(w) if help_ else None
    if one: one.aside=True
    place=button(); print(name,"кнопка",place, ask.said(*place) if place else "")
    if not place or not spot: w.close(); spin(.5); continue
    glide(ask.hand(),spot,.3); u.mouse_event(2,0,0,0,0); spin(.3)
    glide(spot,(spot[0]+60,spot[1]+30),.3); glide((spot[0]+60,spot[1]+30),place,.6)
    t=time.monotonic(); up=None
    while time.monotonic()-t<5:
        u.mouse_event(1,1 if int(time.monotonic()*10)%2 else -1,0,0,0); spin(.05)
        if not u.IsIconic(int(w.winId())): up=time.monotonic()-t; break
    print("  развернулось:",None if up is None else round(up,2))
    c=(w.x()+250,w.y()+200); glide(place,c,.6); spin(.3)
    h=u.WindowFromPoint(wintypes.POINT(*c)); print("  под мышью наше окно:",u.GetAncestor(h,2)==int(w.winId()))
    u.mouse_event(4,0,0,0,0); spin(1.2); print("  файл упал:",w.got)
    if one: one.stop()
    w.close(); spin(.8)
print("конец",flush=True); os._exit(0)
