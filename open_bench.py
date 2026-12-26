import os,sys,time,tempfile,cProfile,pstats,io
sys.path.insert(0,os.getcwd()); os.environ['APPDATA']=tempfile.mkdtemp()
from lovi import ui,widgets
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QObject,QEvent
app=QApplication.instance() or QApplication([])
w=ui.Window(); w.resize(1880,1000); w.show()
def spin(t):
    e=time.time()+t
    while time.time()<e: app.processEvents(); time.sleep(.001)
spin(2); w.open_target('widget'); spin(5)
widgets._still=False
from lovi.widget.page import WidgetPage
from lovi import pageturn
pg=w.findChild(WidgetPage)
print('ЭКРАН',app.primaryScreen().size(),w.size(),w.devicePixelRatio())
class Eye(QObject):
    def eventFilter(s,o,e): 
        if e.type()==QEvent.Paint and isinstance(o,pageturn.Glide): F.append(time.perf_counter())
        return False
F=[]; eye=Eye(); 
for r in range(3):
    for to in ('pet','own','ready'):
        for a in ('catch','go'): pass
        pr=cProfile.Profile() if r==2 else None
        F.clear(); t=time.perf_counter()
        if pr: pr.enable()
        pg.tabs.select(to); pg.turn(to)
        if pr: pr.disable()
        a=time.perf_counter()
        if pg.gliding: pg.gliding.installEventFilter(eye)
        L=[]; e=time.time()+.9
        while time.time()<e:
            q=time.perf_counter(); app.processEvents(); q=time.perf_counter()-q
            if q>.012: L.append((round((time.perf_counter()-a)*1000),round(q*1000)))
        d=[(y-x)*1000 for x,y in zip(F,F[1:])]
        print('ВКЛАДКА',to,'сборка мс',round((a-t)*1000),'кадров',len(F),'средний',round(sum(d)/max(1,len(d)),1),'худшие',sorted(map(round,d))[-4:],'первый через',round((F[0]-a)*1000) if F else None,'тяжёлые события (когда, сколько)',L[:8],flush=True)
        if pr:
            s=io.StringIO(); pstats.Stats(pr,stream=s).sort_stats('cumulative').print_stats(14); print(s.getvalue()[:2600],flush=True)
        spin(.6)
os._exit(0)
