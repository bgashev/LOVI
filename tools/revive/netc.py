import torch,torch.nn as nn,torch.nn.functional as F
class B(nn.Module):
    def __init__(s,c,k=7): super().__init__(); s.d=nn.Conv2d(c,c,k,padding=k//2,groups=c); s.n=nn.BatchNorm2d(c); s.a=nn.Conv2d(c,2*c,1); s.b=nn.Conv2d(2*c,c,1)
    def forward(s,x): return x+s.b(F.relu(s.a(s.n(s.d(x)))))
class Clean(nn.Module):
    """Снимок → чистая печать. Половинное разрешение внутри, поэтому лист считается за секунды."""
    def __init__(s,a=28,b=56,c=96):
        super().__init__(); s.i=nn.Conv2d(8,a,3,padding=1); s.e1=nn.Sequential(B(a),B(a)); s.d1=nn.Conv2d(a,b,2,2); s.e2=nn.Sequential(B(b),B(b)); s.d2=nn.Conv2d(b,c,2,2); s.m=nn.Sequential(B(c),B(c),B(c),B(c))
        s.u2=nn.Conv2d(c,b*4,1); s.g2=nn.Sequential(B(b),B(b)); s.u1=nn.Conv2d(b,a*4,1); s.g1=nn.Sequential(B(a),B(a)); s.o=nn.Conv2d(a,4,3,padding=1)
    def forward(s,x):
        z=F.pixel_unshuffle(x,2); p=s.e1(s.i(z)); q=s.e2(s.d1(p)); m=s.m(s.d2(q)); q=s.g2(q+F.pixel_shuffle(s.u2(m),2)); p=s.g1(p+F.pixel_shuffle(s.u1(q),2)); return F.pixel_shuffle(s.o(p),2)
if __name__=="__main__":
    import time; n=Clean(); print(sum(p.numel() for p in n.parameters())); torch.set_num_threads(2); x=torch.randn(6,2,256,256); t=time.time(); 
    for _ in range(3): n(x).mean().backward()
    print((time.time()-t)/3)
