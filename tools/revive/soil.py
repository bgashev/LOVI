"""Портим чистую страницу так, как портит её жизнь: старая бумага, плохая печать, карандаш, пятна, тёмная комната, смаз."""
import numpy as np, cv2, math
F=[cv2.FONT_HERSHEY_SCRIPT_SIMPLEX,cv2.FONT_HERSHEY_SCRIPT_COMPLEX,cv2.FONT_HERSHEY_SIMPLEX,cv2.FONT_HERSHEY_DUPLEX,cv2.FONT_ITALIC|cv2.FONT_HERSHEY_SIMPLEX]
def cloud(r,h,w,cells,lo=0,hi=1):
    a=cv2.resize(r.random((max(2,int(cells*h/w))+2,int(cells)+2)).astype(np.float32),(w,h),interpolation=cv2.INTER_CUBIC); return lo+(hi-lo)*np.clip(a,0,1)
def scrawl(r,mask,sp,ink,much):
    """Карандаш и ручка: пальцы, кружки, стрелки, вилочки, лиги от руки, слова."""
    h,w=mask.shape; ys,xs=np.nonzero(ink[::9,::9]>.5); pick=lambda:(int(xs[(k:=r.integers(len(xs)))]*9),int(ys[k]*9))
    def line(pts,t): cv2.polylines(mask,[np.array(pts,np.int32)],False,int(255*r.uniform(.55,1)),max(1,int(t)),cv2.LINE_AA)
    def curve(x,y,rx,ry,a,b,n=26):
        j=r.normal(0,.05,(n,2)).cumsum(0); return [(x+rx*math.cos(a+(b-a)*k/(n-1))*(1+j[k,0]*.5),y+ry*math.sin(a+(b-a)*k/(n-1))*(1+j[k,1]*.5)) for k in range(n)]
    for _ in range(int(r.integers(10,34)*much)):
        x,y=pick(); s=sp/22*r.uniform(1.1,2.1); t=max(1,sp*r.uniform(.10,.22)); kind=r.choice(["digit","digit","digit","ring","slur","hair","word","cross","arrow","tick"])
        dy=int(sp*r.uniform(-3.5,3.5))
        if kind=="digit":
            patch=np.zeros((int(sp*5),int(sp*5)),np.uint8); cv2.putText(patch,str(r.integers(1,6)),(int(sp),int(sp*3.4)),F[r.integers(5)],s,255,int(t),cv2.LINE_AA)
            m=cv2.getRotationMatrix2D((sp*2.5,sp*2.5),r.uniform(-22,22),1); patch=cv2.warpAffine(patch,m,patch.shape[::-1]); py,px=y+dy-int(sp*2.5),x-int(sp*2.5); 
            if 0<=py<h-patch.shape[0] and 0<=px<w-patch.shape[1]: v=mask[py:py+patch.shape[0],px:px+patch.shape[1]]; np.maximum(v,(patch*r.uniform(.6,1)).astype(np.uint8),v)
        elif kind=="ring": line(curve(x,y,sp*r.uniform(1.2,4),sp*r.uniform(1.2,3.2),0,6.9,40),t)
        elif kind=="slur": line(curve(x,y,sp*r.uniform(3,10),sp*r.uniform(.8,2.5),3.3,6.1),t)
        elif kind=="hair": L=sp*r.uniform(4,12); line([(x,y+dy),(x+L,y+dy-sp*.8)],t); line([(x,y+dy),(x+L,y+dy+sp*.8)],t)
        elif kind=="word": cv2.putText(mask,r.choice(["cresc","rit","ped","legato","piano","tiho","ne speshi","5-1","!!","2 raza","vmeste"]),(x,y+dy),F[r.integers(5)],s*1.1,int(255*r.uniform(.6,1)),int(t),cv2.LINE_AA)
        elif kind=="cross": line([(x-sp,y-sp),(x+sp,y+sp)],t); line([(x+sp,y-sp),(x-sp,y+sp)],t)
        elif kind=="arrow": L=sp*r.uniform(2,6); line([(x,y+dy),(x+L,y+dy+sp*.6)],t); line([(x+L-sp*.7,y+dy-sp*.2),(x+L,y+dy+sp*.6),(x+L-sp*.8,y+dy+sp*.9)],t)
        else: line([(x,y),(x+sp*.5,y+sp*.8),(x+sp*2,y-sp*1.5)],t)
def soil(clean,r,sp,back=None,much=1.0,long_=None,keep=None,hard=0.0):   # hard 0…1: насколько всё хуже обычного
    """clean — серая страница 0…255, sp — промежуток линеек. → (снимок BGR→RGB uint8, чистая того же размера, что стало)."""
    a=clean.astype(np.float32)/255; h,w=a.shape; ink=1-a; done=[]
    on=lambda name,p: (r.random()<p*min(1,much*1.0) if keep is None else name in keep) and (done.append(name) or True)
    # печать: где-то бледно, где-то выкрошилось, краска расплылась
    if on("печать",.85):
        ink=cv2.GaussianBlur(ink,(0,0),sp*.035); fade=cloud(r,h,w,7,.42-.17*hard,1.12-.12*hard); grit=cloud(r,h,w,w/2.6,0,1); thr=r.uniform(.04,.20)*(1.25-fade)*2
        ink=np.clip(ink*np.clip(fade,.42-.17*hard,1),0,1)*np.clip((grit-thr)*9,0,1)
    paper=np.ones((h,w,3),np.float32)*r.uniform(.76,.95)*np.array([1,(g:=r.uniform(.88,.97)),g*r.uniform(.72,.94)],np.float32)
    if on("старая бумага",.9):
        paper*=cloud(r,h,w,4,.84,1.04)[...,None]; paper*=(1+cv2.GaussianBlur(r.normal(0,1,(h,w)).astype(np.float32),(0,0),1.4)*.055)[...,None]
        fib=np.zeros((h,w),np.float32)
        for _ in range(int(500*much)): x,y=r.integers(w),r.integers(h); an=r.uniform(0,3.14); L=r.uniform(4,16); cv2.line(fib,(int(x),int(y)),(int(x+L*math.cos(an)),int(y+L*math.sin(an))),float(r.uniform(.05,.22)),1,cv2.LINE_AA)
        paper*=(1-fib)[...,None]; yy,xx=np.mgrid[:h,:w].astype(np.float32); e=np.minimum(np.minimum(xx,w-xx),np.minimum(yy,h-yy))/w; paper*=(1-.30*np.exp(-(e/.03))*cloud(r,h,w,9,.3,1))[...,None]*np.array([1,.985,.95],np.float32)
    if back is not None and on("просвечивает оборот",.6):
        b=cv2.GaussianBlur(cv2.flip(cv2.resize(back,(w,h)),1).astype(np.float32)/255,(0,0),sp*.12); paper*=(1-(1-b)*r.uniform(.08,.22)*(1+.8*hard))[...,None]
    if on("пятна",.8):
        for _ in range(int(r.integers(8,46)*much)):
            x,y,R=r.integers(w),r.integers(h),sp*r.uniform(.2,2.2)*(4 if r.random()<.08 else 1); x0,y0,x1,y1=[int(v) for v in (max(0,x-3*R),max(0,y-3*R),min(w,x+3*R),min(h,y+3*R))]
            if x1-x0<3 or y1-y0<3: continue
            yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32); d=np.hypot(xx-x,(yy-y)*r.uniform(.8,1.3))/R+cloud(r,y1-y0,x1-x0,5,-.25,.25); m=1/(1+np.exp((d-1)*r.uniform(3,14))); paper[y0:y1,x0:x1]*=1-m[...,None]*np.array([.18,.30,.46],np.float32)*r.uniform(.3,1)
        if r.random()<.5:
            x,y,R=r.integers(w),r.integers(h),sp*r.uniform(7,11); ring=np.zeros((h,w),np.float32); cv2.ellipse(ring,(int(x),int(y)),(int(R),int(R*r.uniform(.9,1.1))),0,0,int(r.uniform(200,360)),1.0,max(2,int(sp*.4)),cv2.LINE_AA); paper*=1-(cv2.GaussianBlur(ring,(0,0),sp*.12)*cloud(r,h,w,20,.2,1))[...,None]*np.array([.16,.26,.36],np.float32)
    dirt=np.zeros((h,w),np.float32)
    if on("соринки",.85):
        for _ in range(int(r.integers(60,420)*much)): cv2.circle(dirt,(int(r.integers(w)),int(r.integers(h))),int(max(1,sp*r.exponential(.05))),float(r.uniform(.3,.95)),-1,cv2.LINE_AA)
        for _ in range(int(r.integers(0,14)*much)): x,y=r.integers(w),r.integers(h); an=r.uniform(0,6.3); p=[(x,y)]; [p.append((p[-1][0]+sp*.5*math.cos(an:=an+r.normal(0,.5)),p[-1][1]+sp*.5*math.sin(an))) for _ in range(int(r.integers(3,14)))]; cv2.polylines(dirt,[np.array(p,np.int32)],False,float(r.uniform(.3,.8)),1,cv2.LINE_AA)
    if on("сгибы",.6):
        for _ in range(int(r.integers(1,4))):
            vert=r.random()<.5; at=(w if vert else h)*(r.uniform(.45,.55) if r.random()<.6 else r.uniform(.1,.9)); wob=np.cumsum(r.normal(0,.12,h if vert else w))+at+np.linspace(0,r.normal(0,sp),h if vert else w)
            g=np.zeros((h,w),np.float32); pts=np.stack([wob,np.arange(h)] if vert else [np.arange(w),wob],1).astype(np.int32); cv2.polylines(g,[pts],False,1.0,max(1,int(sp*.10)),cv2.LINE_AA); g=g*cloud(r,h,w,40,.2,1); side=np.roll(cv2.GaussianBlur(g,(0,0),sp*.35),int(sp*.35),1 if vert else 0); paper=paper*(1-.30*g[...,None])*(1-.45*side[...,None]); ink=ink*(1-.55*g)       # по сгибу краска стёрлась
    img=paper*(1-ink[...,None]*np.array([.86,.88,.88],np.float32)); img*=(1-dirt*.8)[...,None]
    if on("карандаш и ручка",.75):
        m=np.zeros((h,w),np.uint8); scrawl(r,m,sp,1-a,much); m=m.astype(np.float32)/255; pen=r.random()<.35; m*=1 if pen else cloud(r,h,w,w/3,.35,1)
        tone=np.array([.10,.16,.55] if pen else [.30,.30,.33],np.float32); img=img*(1-m[...,None]*(.85 if pen else .72))+tone*m[...,None]*(.85 if pen else .72)*img.mean()
    target=a
    # бумага волной и камера
    if on("волна",.8):
        amp=w*r.uniform(.0008,.0024); yy,xx=np.mgrid[:h,:w].astype(np.float32); g=lambda:cv2.resize(r.normal(0,1,(5,4)).astype(np.float32),(w,h),interpolation=cv2.INTER_CUBIC)*amp; mx,my=xx+g(),yy+g(); img=cv2.remap(img,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE); target=cv2.remap(target,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    k=(long_ or r.uniform(1650,2350))/h; img=cv2.resize(img,None,fx=k,fy=k,interpolation=cv2.INTER_AREA); target=cv2.resize(target,None,fx=k,fy=k,interpolation=cv2.INTER_AREA); h,w=img.shape[:2]
    if on("размытие",.85): img=cv2.GaussianBlur(img,(0,0),r.uniform(.9,1.55)*(1+.45*hard)*k*sp/12)
    if on("дрогнула рука",.4+.4*hard):
        L=max(2,int(r.uniform(2,4.2)*k*sp/12)); an=r.uniform(0,3.14); K=np.zeros((2*L+1,2*L+1),np.float32); cv2.line(K,(int(L-L*math.cos(an)/1.6),int(L-L*math.sin(an)/1.6)),(int(L+L*math.cos(an)/1.6),int(L+L*math.sin(an)/1.6)),1.0,1); img=cv2.filter2D(img,-1,K/K.sum(),borderType=cv2.BORDER_REPLICATE)
    noise=r.uniform(.008,.016)
    if on("темно",.75):
        yy,xx=np.mgrid[:h,:w].astype(np.float32); cx,cy=r.uniform(0,1),r.uniform(0,1); light=r.uniform(.22,.5)*(1-.45*hard)+r.uniform(.35,.6)*np.exp(-(((xx/w-cx)/r.uniform(.4,.8))**2+((yy/h-cy)/r.uniform(.4,.8))**2))
        if r.random()<.6: an=r.uniform(0,6.3); d=(xx/w-r.uniform(.3,.7))*math.cos(an)+(yy/h-r.uniform(.3,.7))*math.sin(an); light*=1-r.uniform(.2,.45)/(1+np.exp(-d*r.uniform(12,60)))     # тень телефона
        img*=light[...,None]; noise=r.uniform(.016,.032)*(1+.7*hard)
    img+=cv2.GaussianBlur(r.normal(0,1,img.shape).astype(np.float32),(0,0),.6)*noise*1.7; img=(img.clip(0,1)*255).astype(np.uint8)
    img=cv2.imdecode(cv2.imencode(".jpg",img[...,::-1],[1,int(r.uniform(58,84))])[1],1)[...,::-1]
    return img,(target.clip(0,1)*255).astype(np.uint8),done
