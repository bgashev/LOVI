import numpy as np, cv2
LONG=2200
def share(rgb):
    """Снимок → (насколько точка темнее бумаги рядом, насколько она синее), float 0…1.3."""
    a=rgb.astype(np.float32); h,w=a.shape[:2]; k=max(1,max(h,w)//260)
    small=cv2.resize(a,(max(1,w//k),max(1,h//k)),interpolation=cv2.INTER_AREA); n=max(5,small.shape[1]//32|1)
    paper=cv2.GaussianBlur(cv2.dilate(small,np.ones((n,n),np.uint8)),(0,0),n/2); paper=cv2.resize(paper,(w,h),interpolation=cv2.INTER_LINEAR); s=a/np.maximum(paper,1)
    g=s@np.array([.299,.587,.114],np.float32); return np.clip(g,0,1.3),np.clip(s[...,2]-s[...,0],-.5,.5)
def sized(img,long_=LONG):
    k=long_/max(img.shape[:2]); return cv2.resize(img,(round(img.shape[1]*k),round(img.shape[0]*k)),interpolation=cv2.INTER_AREA if k<1 else cv2.INTER_CUBIC)
