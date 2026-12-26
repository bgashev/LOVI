import ctypes.wintypes,os,sys,tempfile,time,subprocess,ctypes,traceback
os.environ["LOVI_DATA"]=tempfile.mkdtemp(); os.environ["QT_QPA_PLATFORM"]="windows"
sys.path[:0]=["src","src/tests"]
def part(f):
    try: print("==",f.__name__); f()
    except Exception: traceback.print_exc(file=sys.stdout)
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import QPoint,QPointF,Qt
app=QApplication.instance() or QApplication([])
from lovi import widgets; widgets._still=False
from lovi.hotkey import system,steps,programs
def spin(s,until=lambda:False):
    e=time.time()+s
    while time.time()<e and not until(): app.processEvents(); time.sleep(.004)
def closing():
    for n in ("charmap","notepad","mspaint"): 
        try: subprocess.Popen([n])
        except OSError as e: print("нет",n,e)
    hid=subprocess.Popen(["ping","-t","127.0.0.1"],creationflags=0x08000000,stdout=subprocess.DEVNULL)
    time.sleep(5); names=[w[2] for w in system.windows()]; print("окна",names); r=system.roads(); print("пути",{k:r.get(k) for k in("charmap","notepad","mspaint","ping")},len(r))
    t=time.time(); print("закрыл",system.shut(["charmap","notepad","mspaint","ping"]),round(time.time()-t,1),"с; остались",{"charmap","notepad","mspaint","ping"}&system.processes())
    print("разбудил",system.wake(r["charmap"])); time.sleep(3); print("жив","charmap" in system.processes(),[ (w[1],bool(system.user.IsIconic(w[0]))) for w in system.windows() if w[2]=="charmap"])
    import threading; threading.Timer(4,lambda:system.kill("charmap")).start(); t=time.time(); steps.until_closed("charmap",time.sleep); print("дождался",round(time.time()-t,1),"с")
def lists():
    t=time.time(); a=programs.installed(); print("установлено",len(a),round(time.time()-t,1),"с",[ (x["title"],x["who"]) for x in a[:12]]); t=time.time(); b=programs.running(); print("открыты",[x["title"] for x in b],round(time.time()-t,2)); h=programs.hidden({x["who"] for x in b}); print("фон",[x["title"] for x in h])
    w=QWidget(); w.resize(1100,700); w.show(); p=programs.Picker(w,print,True,[],False); spin(4); s=w.grab().toImage(); print("значков",len(programs.album().kept),"строк",len(p.rows.rows)); w.close()
def tiles():
    from test_widget import Host
    from lovi.widget import desk,shelf
    d=desk.Desk(Host()); d.add("clock","S"); d.add("note","M"); t=next(iter(d.tiles.values())); spin(1.5); g=t.geometry(); print("часы",g.getRect(),"dpr",t.devicePixelRatioF())
    u=ctypes.windll.user32
    [u.ShowWindow(w[0],6) for w in system.windows()]; spin(1)
    rim=next(r for r in t.rims if r.edges=="lb"); k=t.devicePixelRatioF(); c=rim.mapToGlobal(QPoint(12,12)); u.SetCursorPos(int(c.x()*k),int(c.y()*k)); spin(.8); print("под мышью",type(app.widgetAt(c)).__name__,system.owner(u.WindowFromPoint(ctypes.wintypes.POINT(int(c.x()*k),int(c.y()*k)))),"капсула",t.handles.isVisible(),"скоба",round(rim.t,2))
    cost=[]; import lovi.widget.stretch as st; old=st.Stretch.paintEvent; last=[0]
    def pe(s,e): a=time.perf_counter(); old(s,e); cost.append((time.perf_counter()-a,a-last[0])); last[0]=a
    st.Stretch.paintEvent=pe
    u.mouse_event(2,0,0,0,0); spin(.05); lag=[]
    for n in range(1,81):
        u.SetCursorPos(int((c.x()-3*n)*k),int((c.y()+.6*n)*k)); spin(.012)
        if d.effect: lag.append(abs(d.effect.box().left()+d.effect.x()-(g.left()-3*n)))
    print("тянет",d.effect is not None,"видна сетка",bool(d.field and d.field.isVisible()),"прозрачность",t.windowOpacity(),"отставание макс",max(lag or [-1]))
    b=d.effect.screen_box() if d.effect else g; scr=app.primaryScreen(); s=scr.grabWindow(0).toImage(); q=s.pixelColor(int((b.left()+30)*k),int((b.center().y())*k)); print("на экране в новом месте",q.name(),"рядом",s.pixelColor(int((b.left()-40)*k),int(b.center().y()*k)).name())
    u.mouse_event(4,0,0,0,0); spin(2.5,lambda:d.effect is None); print("сел",t.geometry().getRect(),t.preset(),t.windowOpacity(),shelf.shape(t.one)); f=[x for x in cost[3:]]; print("кадров",len(f),"рисование мс",round(1000*sum(x[0] for x in f)/max(1,len(f)),2),"между кадрами мс",round(1000*sorted(x[1] for x in f)[len(f)//2],1) if f else "")
    spin(.3); print("капсула вернулась",t.handles.isVisible(),t.handles.on)
    h=t.handles; h.appear(True); spin(.4); c=h.mapToGlobal(h.cells()["size"].center().toPoint()); u.SetCursorPos(int(c.x()*k),int(c.y()*k)); spin(.9); print("список",h.list.isVisible(),h.list.geometry().getRect(),h.list.rows,h.list.can)
    c=h.list.mapToGlobal(QPoint(60,int(h.list.PAD+h.list.ROW*.5))); u.SetCursorPos(int(c.x()*k),int(c.y()*k)); spin(.6); print("ещё открыт",h.list.isVisible(),"под мышью строка",h.list.hot); cost.clear(); u.mouse_event(2,0,0,0,0); u.mouse_event(4,0,0,0,0); spin(.1); print("перетекает",d.effect is not None); spin(2.5,lambda:d.effect is None); print("стал",t.preset(),t.geometry().getRect(),"кадров",len(cost)); d.shutdown()
for f in (lists,tiles): part(f)
print("КОНЕЦ"); os._exit(0)
