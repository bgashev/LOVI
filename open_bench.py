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
for k in keys:
    w.tools.back(False); spin(.4); z0=w.size(); T0=time.perf_counter()
    try: w.tools.open(k)
    except Exception as e: print(k,'ОШИБКА',e); continue
    t=(time.perf_counter()-T0)*1000; rec=[]; spin(1.3,rec)
    print(f"{k:12} нажатие {t:5.0f} мс, дальше >20мс: {rec[:10]} окно {z0.width()}x{z0.height()}→{w.width()}x{w.height()}",flush=True)

import cProfile,pstats,io
for k in ('dock','widget','hotkey'):
    w.tools.back(False); spin(.3); old=w.tools.pages.pop(k,None)
    pr=cProfile.Profile(); pr.enable(); w.tools.open(k); spin(1.5); pr.disable()
    o=io.StringIO(); pstats.Stats(pr,stream=o).sort_stats('cumtime').print_stats(45); print('ПРОФИЛЬ',k); print(chr(10).join(l[:150] for l in o.getvalue().splitlines() if 'lovi' in l)[:4500],flush=True)
os._exit(0)
