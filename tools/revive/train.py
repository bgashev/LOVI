import sys,glob,numpy as np,cv2,torch,time,copy; import torch.nn.functional as F; from netc import Clean; from shares import share
torch.manual_seed(1); torch.set_num_threads(2); T=int(sys.argv[1]); N=8; S=192
data=[]
for p in sorted(glob.glob("feed/*-x.jpg")):
    g,b=share(cv2.imread(p)[...,::-1]); t=cv2.imread(p.replace("-x.jpg","-t.png"),0); h=min(t.shape[0],g.shape[0]); w=min(t.shape[1],g.shape[1]); data.append(np.stack([(g*196).clip(0,255),(b+.5)*255,255-t.astype(np.float32)[:h,:w] if t.shape==g.shape else 255-cv2.resize(t,g.shape[::-1]).astype(np.float32)]).astype(np.uint8))
print("листов",len(data),flush=True); r=np.random.default_rng(3); hold=data[-12:]; data=data[:-12]
def batch(pool,r,n=N,s=S):
    X=[]
    while len(X)<n:
        d=pool[r.integers(len(pool))]; y,x=r.integers(d.shape[1]-s),r.integers(d.shape[2]-s); c=d[:,y:y+s,x:x+s]
        if (c[2]>128).mean()<.02 and r.random()<.85: continue
        X.append(c)
    a=torch.from_numpy(np.stack(X)).float(); x=torch.stack([a[:,0]/196,a[:,1]/255-.5],1); return x,a[:,2:3]/255
net=Clean().to(memory_format=torch.channels_last); 
if len(sys.argv)>2: net.load_state_dict(torch.load(sys.argv[2]))
ema=copy.deepcopy(net); top=float(sys.argv[3]) if len(sys.argv)>3 else 3e-3; opt=torch.optim.AdamW(net.parameters(),top,weight_decay=1e-3); t0=time.time()
def loss(z,y): p=torch.sigmoid(z); return (F.binary_cross_entropy_with_logits(z,y,reduction="none")*(1+3*y)).mean()+.35*(1-(2*(p*y).sum((1,2,3))+1)/((p*p).sum((1,2,3))+(y*y).sum((1,2,3))+1)).mean()
V=[batch(hold,np.random.default_rng(9),8) for _ in range(10)]; run=0
for k in range(T):
    lr=top*min(1,k/200)*(.5+.5*np.cos(np.pi*k/T))+1e-5
    for g in opt.param_groups: g["lr"]=lr
    x,y=batch(data,r); g=torch.rand(N,1,1)*.24+.88; x[:,0]=(x[:,0]-1)*g+1; x[:,1]*=(torch.rand(N,1,1)>.3); l=loss(net(x.to(memory_format=torch.channels_last)),y); opt.zero_grad(); l.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(),1.0); opt.step(); run+=l.item()
    with torch.no_grad():
        m=min(.998,(k+1)/(k+10)); [a.mul_(m).add_(b,alpha=1-m) for a,b in zip(ema.parameters(),net.parameters())]; [a.copy_(b) for a,b in zip(ema.buffers(),net.buffers())]
    if k%250==249:
        ema.eval()
        with torch.no_grad(): v=np.mean([loss(ema(a),b).item() for a,b in V]); i=np.mean([float((2*(torch.sigmoid(ema(a))*b).sum()/((torch.sigmoid(ema(a))**2).sum()+(b*b).sum()))) for a,b in V[:4]])
        print(k+1,round(run/250,4),"проверка",round(float(v),4),"сходство",round(i,4),round(time.time()-t0),"c",flush=True); run=0; torch.save(ema.state_dict(),"best.pt")
