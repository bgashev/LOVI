import os,sys,tempfile,time
os.environ["LOVI_DATA"]=tempfile.mkdtemp()
sys.path.insert(0,"src")
from lovi.editor import tunes
for q in ("Спокойное фортепиано","upbeat","christmas","казахская музыка","реклама"):
    try:
        t=time.time(); found,more=tunes.search(q); print(q,"->",tunes.english(q),len(found),more,round(time.time()-t,1),"s")
        for one in found[:4]: print("   ",one["kind"],round(one["length"]),one["name"].encode("ascii","replace").decode(),"|",one["who"].encode("ascii","replace").decode(),"|",one["link"][:70])
        if q in("upbeat","Спокойное фортепиано"):
            for one in found[:3]:
                t=time.time()
                try: p=tunes.fetch(one); print("   got",os.path.getsize(p),round(time.time()-t,1),"s"); print("   ",tunes.credits([p]).__repr__().encode("ascii","replace").decode()[:300])
                except tunes.Trouble as e: print("   trouble",e)
    except tunes.Trouble as e: print(q,"TROUBLE",e)
    time.sleep(1)
