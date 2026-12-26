import os,sys,time,tempfile
sys.path.insert(0,os.getcwd())
os.environ.update(APPDATA=tempfile.mkdtemp(),QTWEBENGINE_DISABLE_SANDBOX='1',LOVI_DATA=tempfile.mkdtemp())
from PySide6.QtCore import QCoreApplication,Qt
QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication
a=QApplication([])
from lovi import widgets; widgets._still=False
from lovi import toolbox,ui,warmup
w=ui.Window(); w.show()
T0=0
def spin(s,rec=None):
    e=time.perf_counter()+s
    while time.perf_counter()<e:
        t=time.perf_counter(); a.processEvents(); d=(time.perf_counter()-t)*1000
        if rec is not None and d>20: rec.append((round((t-T0)*1000),round(d)))
        time.sleep(.001)
spin(1.5); w.set_section(ui.TOOLS); spin(1)
print('экран',a.primaryScreen().geometry(),'окно',w.size(),flush=True)
from lovi.dock import service as _ds
keys=[k for k in (*toolbox.FULL,*toolbox.PAGES) if k not in ("llm","editor","eraser")]
if len(sys.argv)>1: keys=sys.argv[1].split(',')
for k in keys:
    if k in toolbox.FULL: warmup.read(k)
print('модули прочитаны',flush=True)
from lovi import curtain
marks=[]
real=curtain.Curtain.paintEvent
def paint(self,e): marks.append((time.perf_counter(),self.t)); real(self,e)
curtain.Curtain.paintEvent=paint
for k in keys:
    w.tools.back(False); spin(.6); w.tools.awoken.add(k); z0=w.size(); marks.clear(); T0=time.perf_counter()
    try: w.tools.open(k)
    except Exception as e: print(k,'ОШИБКА',e); continue
    spin(1.4)
    m=[t for t,v in marks if v>0]; g=[(b-a)*1000 for a,b in zip(m,m[1:])]
    cost=(m[0]-T0)*1000 if m else -1
    print(f"ОТК {k:12} до движения {cost:4.0f} мс, кадров {len(m)}, самый долгий {max(g,default=0):3.0f} мс, средний {sum(g)/max(1,len(g)):3.0f} мс, окно {z0.width()}x{z0.height()}→{w.width()}x{w.height()}",flush=True)
os._exit(0)
