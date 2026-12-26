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
import cProfile,pstats,io
real=curtain.Curtain.begin
def begin(self): real(self); pr.disable()
curtain.Curtain.begin=begin
for k in ('timer','qr','touchpad','scanner','notes','record'):
    w.tools.back(False); spin(.8); w.tools.awoken.add(k); T0=time.perf_counter()
    pr=cProfile.Profile(); pr.enable(); w.tools.open(k); e=time.perf_counter()+9
    while time.perf_counter()<e and (w.tools.curtain is None or w.tools.curtain.anim is None): a.processEvents()
    pr.disable(); t=time.perf_counter()-T0; spin(.8)
    o=io.StringIO(); pstats.Stats(pr,stream=o).sort_stats('cumtime').print_stats(38); print('ПРОФИЛЬ',k,round(t*1000)); print(chr(10).join(l[20:170] for l in o.getvalue().splitlines()[5:]),flush=True)
os._exit(0)
