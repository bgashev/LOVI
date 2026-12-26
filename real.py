import os,sys,time
sys.path[:0]=[os.path.abspath('src'),os.path.abspath('src/tests')]; os.chdir('src')
import test_pipe as T
from test_pipe import *
print('АДРЕСА',bridge.addresses())
frames=[]; hub=server.Hub("127.0.0.1",{"mode":"video"},frames.append); hub.accent="#9391ff"
t=time.monotonic(); road=pipe.Pipe(hub,bridge.addresses(),"cam"); spin(9,lambda:road.state!="wait"); print('ДОРОГА',road.state,round(time.monotonic()-t,2))
c=T.Road('test_no_internet_is_off'); t=time.monotonic(); page,view=c.phone(road.url); spin(20,lambda:c.loaded); print('САЙТ',c.loaded,round(time.monotonic()-t,2),c.js(page,"document.title+' '+typeof LOVI+' '+isSecureContext"))
t=time.monotonic(); page.runJavaScript("document.getElementById('start').click()"); print('ПРИШЁЛ',spin(20,lambda:hub.asking),road.state,round(time.monotonic()-t,2),c.js(page,"document.getElementById('state').textContent"),c.words)
hub.answer(True); print('КАДРЫ',spin(20,lambda:len(frames)>60),len(frames)); os._exit(0)
