import os,sys,time,tempfile
root=sys.argv[1]; os.makedirs('x_'+root,exist_ok=True)
if root=='old':
    import shutil; shutil.rmtree('oldroot',ignore_errors=True); os.makedirs('oldroot'); shutil.copytree('lovi_old','oldroot/lovi'); sys.path.insert(0,os.path.abspath('oldroot'))
else: sys.path.insert(0,os.getcwd())
os.environ['APPDATA']=tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
app=QApplication([])
from lovi.viewers import player as P
def spin(t):
    e=time.time()+t
    while time.time()<e: app.processEvents(); time.sleep(.001)
v=P.Viewer(); v.resize(1300,820); v.show(); v.load(os.path.abspath('a.mp3')); spin(3)
print('ПЛЕЕР',root,'рамка',v.corner_way,'тень',bool(getattr(v,'halo',None)),'звук своим путём',v.pipe.on,flush=True)
for page in (None,'tone'):
    v.show_page(page); spin(.8); T=[]
    for n in range(80):
        k=n if n<40 else 80-n
        a=time.perf_counter(); v.resize(1300+k*9,820+k*3); app.processEvents(); app.processEvents(); T.append((time.perf_counter()-a)*1000); time.sleep(.002)
    T.sort(); print('ТЯНУТЬ',root,page,'средний %.1f мс'%(sum(T)/len(T)),'худшие',[round(t) for t in T[-5:]],flush=True)
v.shutdown(); spin(.3); os._exit(0)
