/* Рой точек: одна масса перетекает из инструмента в инструмент, пока листаешь. Нужны qr.js и словарь T из index.html */
(()=>{
const MASKT="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAaQAAAEfAQAAAAAmOo8uAAAFjklEQVR4Xu1bQYscRRT+qrodVzPutCC6wupMNAcPQVcUFAzsLIh6yCEHT4KwnvQQcI9LFLdDwOTmxVNAWP9BDh48rNgTMDmJe/QQ2NGNmkPQURac3cz0k6rqme2qruruWRYUU99hiunur96rV+9VVb+qZq0BZgYLIzYzqRXzJ2cm4a8uf3V2FnXQn52FNW5nrWZ1TUoDHJFNWCe7uK3dfFCKYIMkxIf86as3oFtS/Fu4A1j0bwQX5oCYLtE+kS6QBRtb0cYO3dYvN9aA7lywFfHseqzdJ8RdoIOFova9YbgKjq5OmMLlMxEG4EgcLAtYLDREBA6k4r5BHf9yFnvJN3d1A88BOLk36gNxC0sgycxBVhIASwXLL4ZsGIX4E9uG3SeixzA6cwTgNnBHaFgGXfGx6vxOFatrr7JClgOelYe3hreGj5Q68JHiI8VHSh34SPGR4iOlDnyk+EjxkVIHPlL+D5HCbmWtcKRG7L08ucpERsMCh288Sy36iHZ+De0sM4miEBDtkIDIaBQxzRE5YGc5NExF6kNgOEu7KC3P2jms4cihTOBg9bevlSjosKHA39cCl41KbHj+3NjFcmkI4Asnp4xVBoc1KmBhtRYlpyw5a3PPXWLAYJrOs6SRrRqK56xJ1opehjNVKeG0hpLlyGNaWNLPk/O4O0xpDBjpWQVbbZME6yRXbCJy6VCKqlh24Nh8owa8rDy8Ne4/axAlotHTQgwPrB8URgnNN1iPi6GC9eRV1gvF5Mf7aWEO1MZenpB8LqFNUXQhCmSF2/KxHAYpljtYAbCdyqIATRZNt65a6sEfVCEb65YFvECxHAUH4tFlMVymwMKZDYOYtw/H4jLRkANrRMMGNugmDUKgTaQtw8zxcK/HVk4BLHqKCZErycXnAPwUs7d0FXVZ4tEmB2/fQLOBdfZb3AzBEoqbeZZl7O0cAPyd03KS4OfEw5+cvG70mDkCqD25h95/U9z5GiNBfm/pW2NBZbJCiHVac3NXaD6nVkZ9Hm/qizeTpfr04DNls3RNdldhRWqybivrPHxBSqHpDKbP+iZrLPdQgydUr0pRiAtrZvt42KGOlKka1g1jI1bM9QaTbj7qvyKK8O17qptWjD1eU9YjstYw2xS9d0WxntE9o8Cal/e392XBtj4XRSdaNONS96ilRaxyjvby70mjIbw2CUO8uHNLb4npUa1dOVYgeTSn03xi7P3q6w3VSK6KRkP8IFT20qymyyquzoQnG5aQFeevWRc/Nmgscw9XwnbRPVceKFLm7OU+n0NGq9SwNtwalsGz8jhua2Rebn1j1mSpP5PnslvKl0pGNuXzBypg5rJCtadsPFTDQeblqfyXua3+sqPHl2KpEfe0GuQ/ULKMkxxV5zBsb87V7w6FmVzguPvrPxopwXWpWKBswNRU0i7aWb8SqBMq00K+LbbNQzwOy7uSPBNUWN5BL2WlNbM940iaYx9XpUN+Jz3+515hjWj3QzX5T2A+4998Ndwn8VUT3hp5eGt4a7jgfcP7hveNOvCR4iPFR0od+EjxkeIjpQ7+1Uhpy9MeOsp3lw5TGjrWzbaa7eIXWRGPVbFO2PICWZb+EKYslWk3UDidYrKsx1dUxq1EluXLKEDupZWx6sHUcNDEx5qh122nKyweFVz+g0h8EzbaIKLLlL5eSKaYrP5LhzpmO441TmJ0JvWK/YMsU3mpcl8P3+es7M5IGneWmnjg0+BL6rz745k32GDtyjwefy02hBVyRNkHX2ez1q2K7FdkJiwLeTbxuR2ArzLWpnCWATMbdjyxvGdzDl7lh4WgEDhRFV8jW6b2+SpW9umajpcLart70o3q3LIVR7R8xbkwKzpHlFXSaCe6cit/duh503roc8cJwzIw8Jv1qs9jvs+O9E3xP6qxXAi4bNJKAAAAAElFTkSuQmCC"
// Движок точек: один рой, который перетекает из фигуры в фигуру (WebGL без библиотек)
const CALM=matchMedia('(prefers-reduced-motion:reduce)').matches
// та же математика, что в шейдере ниже, для браузера без WebGL
function Soft(cv,rnd,N){
  const c=cv.getContext('2d'),{sin,cos,exp,abs,min,max,sqrt}=Math,st=(a,b,x)=>{x=min(1,max(0,(x-a)/(b-a)));return x*x*(3-2*x)},fr=x=>x-Math.floor(x),mix=(a,b,k)=>a+(b-a)*k
  let x,y,z,hot,vis,skip=2,slow=0;const L=[244,240,233],K=[255,92,57]
  const css=[...Array(6)].map((_,i)=>'rgb('+L.map((v,j)=>Math.round(mix(v,K[j],i/5)))+')'),bins=[...Array(24)].map(()=>[])
  const pos=(S,i,k,o,t,D)=>{const F=S.f,w=F[i*4+3],rx=rnd[i*2],ry=rnd[i*2+1];x=F[i*4];y=F[i*4+1];z=F[i*4+2];hot=w==1?1:0;vis=1;let u,a,s,e;const four=w==4,sx=x
    if(k==4){u=fr(t*.42);if(four){y+=mix(.75,-.62,u*u);hot=1;vis=st(0,.18,u)*(1-st(.86,1,u))}else{e=exp(-u*7);y-=e*.05;hot=w==1?1:e*.8}}
    else if((k==5||k==11)&&four){u=k==11?D.g[0]:st(.1,.75,sin(t*.75)*.5+.5);a=ry*6.283;const X=x,Y=y;x+=u*(X*.7+cos(a)*.35);y+=u*(Y*.5+sin(a)*.35);z+=u*(rx-.6)*1.8;vis=.62*(1-st(.35,1,u))}
    else if(k==6){u=st(.2,.8,sin(t*1.05)*.5+.5);s=mix(1,.36,u);x*=s;y*=s;z*=s;a=t*.5+u*1.6;e=x;x=cos(a)*e+sin(a)*z;z=-sin(a)*e+cos(a)*z;e=y;y=cos(.55)*e+sin(.55)*z;z=-sin(.55)*e+cos(.55)*z;hot=max(hot,u)}
    else if(k==7){if(w==1){s=.12+.1*sin(t*1.4);x+=s*.72;y+=s*.69;z*=1.35}a=t*.28;e=x;x=cos(a)*e+sin(a)*y;y=-sin(a)*e+cos(a)*y;e=y;y=cos(1.02)*e+sin(1.02)*z;z=-sin(1.02)*e+cos(1.02)*z}
    else if(k==8&&four){u=fr(rx+t*.32);x=mix(-.45,1.02,u);y=.12+sin(u*3.1416)*.42+(ry-.5)*(.05+.16*sin(u*3.1416));z=(fr(ry*7)-.5)*.3;hot=1;vis=st(0,.08,u)*(1-st(.92,1,u))}
    else if(k==9){e=1-st(-.5,.12,x);y*=mix(1,.7+.55*sin(x*9+t*3.4)*sin(x*4.1-t*2.2),e);s=1-st(0,.2,abs(x-(fr(t*.2)*3.6-1.8)));hot=max(hot,s);z+=s*.22}
    else if(k==1){const row=w>=2?w-2:0,cy=w>=2?.42-row*.84:0,amp=w>=2?D.g[row<.5?0:1]:.8;e=.55+.45*sin(x*9+t*3.1+z*4)*sin(x*3.7-t*2.3);y=cy+(y-cy)*(.05+amp*e*1.25);if(w>=2)hot=row<.5?1:0}
    else if(k==3){a=t*.45;e=x;x=cos(a)*e+sin(a)*z;z=-sin(a)*e+cos(a)*z;s=1+.018*sin(t*1.8+y*7);x*=s;y*=s;z*=s}
    x=x*o[2]+o[0];y=y*o[2]+o[1];z*=o[2]}
  return(D,A,B,m,pa,pb,t,vel)=>{const t0=performance.now(),W=cv.width,H=cv.height,h2=H/2,asp=W/H,big=sqrt(skip)*.94*(asp<1.05?1.3:1),M=D.mouse,R=D.rip,rip=max(0,1-R[2]*.75)
    c.clearRect(0,0,W,H);for(const b of bins)b.length=0
    for(let i=0;i<N;i+=skip){const rx=rnd[i*2],ry=rnd[i*2+1],an=ry*6.283;let k=min(1,max(0,m*1.5-rx*.5));k=k*k*(3-2*k)
      let X,Y,Z,h,v;if(k<1){pos(A,i,A.k,pa,t,D);X=x;Y=y;Z=z;h=hot;v=A.al*vis;if(k>0){pos(B,i,B.k,pb,t,D);X=mix(X,x,k);Y=mix(Y,y,k);Z=mix(Z,z,k);h=mix(h,hot,k);v=mix(v,B.al*vis,k)}}else{pos(B,i,B.k,pb,t,D);X=x;Y=y;Z=z;h=hot;v=B.al*vis}
      const mid=4*k*(1-k);if(mid>0){const X0=X;X+=mid*sin(Y*3.1+an+t*.4)*.34;Y+=mid*cos(X0*2.6+an*1.3-t*.3)*.3;Z+=mid*sin(an*3)*1.1}
      Z+=vel*(ry-.5)*1.6;const wb=.004*(1-.8*(k<.5?A.k>9:B.k>9));X+=wb*sin(t*1.3+an*7);Y+=wb*cos(t*1.1+an*5)
      let q=0,w=0;if(M[2]>.01){const dx=X-M[0],dy=Y-M[1],d=dx*dx+dy*dy;if(d<.2){q=exp(-d*28)*M[2];const l=sqrt(d)+1e-4;X+=dx/l*q*.13;Y+=dy/l*q*.13;Z+=q*.5*ry}}
      if(rip>0){const dx=X-R[0],dy=Y-R[1],l=sqrt(dx*dx+dy*dy)+1e-4,g=(l-R[2]*1.9)*7;w=exp(-g*g)*rip;X+=dx/l*w*.16;Y+=dy/l*w*.16;Z+=w*.5}
      v*=(1-.12*mid)*min(1,max(.18,1+Z*.55))*D.dim;if(v<.03)continue
      const f=1/max(.25,1-Z*.42),s=max(1,mix(A.size*pa[2],B.size*pb[2],k)*h2*f*(1+mid*.55+w*.8)*big)
      bins[(min(3,v*4)|0)*6+Math.round(min(1,h+w*.9+q*.5)*5)].push(W/2+X*f*h2-s/2,h2-Y*f*h2-s/2,s)}
    for(let b=0;b<24;b++){const l=bins[b];if(!l.length)continue;c.globalAlpha=((b/6|0)+1)/4;c.fillStyle=css[b%6];for(let i=0;i<l.length;i+=3)c.fillRect(l[i],l[i+1],l[i+2],l[i+2])}
    slow+=((performance.now()-t0>13?1:0)-slow)*.05;if(slow>.7&&skip<5){skip++;slow=0}}}
function Dots(cv){
  const opt={antialias:false,alpha:true,premultipliedAlpha:false};let gl=null,soft=null
  try{gl=cv.getContext('webgl',opt)||cv.getContext('experimental-webgl',opt)}catch(e){}
  const N=innerWidth<700?9000:17000,dpr=Math.min(devicePixelRatio||1,2)
  const VS=`attribute vec4 a,b;attribute vec2 r;
uniform float m,t,asp,px,vel,za,zb,dim;uniform vec3 oa,ob,ms,rp;uniform vec2 wv,sz;uniform vec2 g;uniform vec3 hd;
varying vec4 c;varying float al;
const vec3 L=vec3(.957,.941,.914),A=vec3(1.,.361,.224);
// s.w: 0 светлая, 1 акцент, 2 и 3 дорожки звука; k: 0 спокойная фигура, 1 звук, 2 лента нот, 3 шар
mat2 rt(float a){return mat2(cos(a),-sin(a),sin(a),cos(a));}
// 4 падающая стрелка, 5 фон отлетает от кота, 6 куб сжимается, 7 кольцо диска, 8 поток между устройствами, 9 волна втекает в ноты
vec3 pos(vec4 s,float k,vec3 o,out float hot,out float vis){
  vec3 p=s.xyz;hot=s.w==1.?1.:0.;vis=1.;bool four=s.w==4.;
  if(k==4.){float u=fract(t*.42);if(four){p.y+=mix(.75,-.62,u*u);hot=1.;vis=smoothstep(0.,.18,u)*smoothstep(1.,.86,u);}
    else{float z=exp(-u*7.);p.y-=z*.05;hot=s.w==1.?1.:z*.8;}}
  if((k==5.||k==11.)&&four){float u=k==11.?g.x:smoothstep(.1,.75,sin(t*.75)*.5+.5);float a=r.y*6.283;p+=u*vec3(p.x*.7+cos(a)*.35,p.y*.5+sin(a)*.35,(r.x-.6)*1.8);vis=mix(.62,.0,smoothstep(.35,1.,u));}
  if(k==6.){float u=smoothstep(.2,.8,sin(t*1.05)*.5+.5);p*=mix(1.,.36,u);p.xz=rt(t*.5+u*1.6)*p.xz;p.yz=rt(.55)*p.yz;hot=max(hot,u);}
  if(k==7.){if(s.w==1.){float q=.12+.1*sin(t*1.4);p.x+=q*.72;p.y+=q*.69;p.z*=1.35;}p.xy=rt(t*.28)*p.xy;p.yz=rt(1.02)*p.yz;}
  if(k==8.&&four){float u=fract(r.x+t*.32);p=vec3(mix(-.45,1.02,u),.12+sin(u*3.1416)*.42+(r.y-.5)*(.05+.16*sin(u*3.1416)),(fract(r.y*7.)-.5)*.3);hot=1.;vis=smoothstep(0.,.08,u)*smoothstep(1.,.92,u);}
  if(k==9.){float e=smoothstep(.12,-.5,p.x);p.y*=mix(1.,.45+.55*sin(p.x*9.+t*3.4)*sin(p.x*4.1-t*2.2)+.25,e);float q=smoothstep(.2,.0,abs(p.x-(fract(t*.2)*3.6-1.8)));hot=max(hot,q);p.z+=q*.22;}
  if(k==1.){float row=s.w>=2.?s.w-2.:0.;float cy=s.w>=2.?.42-row*.84:0.;float amp=s.w>=2.?(row<.5?g.x:g.y):.8;
    float beat=.55+.45*sin(p.x*9.+t*3.1+p.z*4.)*sin(p.x*3.7-t*2.3);p.y=cy+(p.y-cy)*(.05+amp*beat*1.25);if(s.w>=2.)hot=row<.5?1.:0.;}
  if(k==2.){p.y+=sin(p.x*2.2+t*1.1)*.05;p.z+=sin(p.x*1.7+t*.8)*.28;
    if(hd.z>0.){float d=length((s.xy-hd.xy)*vec2(1.,.45));float q=smoothstep(.15,.03,d);hot=max(hot,q);p.z+=q*.35;}}
  if(k==3.){float a=t*.45;p.xz=mat2(cos(a),-sin(a),sin(a),cos(a))*p.xz;p*=1.+.018*sin(t*1.8+p.y*7.);}
  p.xy=p.xy*o.z+o.xy;p.z*=o.z;return p;}
void main(){
  float ha,hb,ea,eb;vec3 A3=pos(a,wv.x,oa,ha,ea),B3=pos(b,wv.y,ob,hb,eb);
  float k=clamp(m*1.5-r.x*.5,0.,1.);k=k*k*(3.-2.*k);
  vec3 p=mix(A3,B3,k);float mid=4.*k*(1.-k);
  float an=r.y*6.283;
  p+=mid*vec3(sin(p.y*3.1+an+t*.4)*.34,cos(p.x*2.6+an*1.3-t*.3)*.3,sin(an*3.)*1.1);
  p.z+=vel*(r.y-.5)*1.6;
  p.xy+=.004*(1.-.8*mix(step(9.5,wv.x),step(9.5,wv.y),k))*vec2(sin(t*1.3+an*7.),cos(t*1.1+an*5.));
  vec2 dm=p.xy-ms.xy;float q=exp(-dot(dm,dm)*28.)*ms.z;p.xy+=normalize(dm+1e-4)*q*.13;p.z+=q*.5*r.y;
  vec2 dr=p.xy-rp.xy;float R=length(dr),w=exp(-pow((R-rp.z*1.9)*7.,2.))*max(0.,1.-rp.z*.75);p.xy+=normalize(dr+1e-4)*w*.16;p.z+=w*.5;
  float f=1./max(.25,1.-p.z*.42);
  gl_Position=vec4(p.x*f/asp,p.y*f,0.,1.);
  gl_PointSize=max(1.,mix(sz.x,sz.y,k)*px*f*(1.+mid*.55+w*.8));
  float h=clamp(mix(ha,hb,k)+w*.9+q*.5,0.,1.);
  al=(1.-.12*mid)*clamp(1.+p.z*.55,.18,1.)*mix(za*ea,zb*eb,k)*dim;c=vec4(mix(L,A,h),1.);}`
  const FS=`precision mediump float;varying vec4 c;varying float al;void main(){float d=length(gl_PointCoord-.5);float e=smoothstep(.5,.36,d);if(e<.02)discard;gl_FragColor=vec4(c.rgb,e*al);}`
  const rnd=new Float32Array(N*2).map(Math.random);let U,LA,LB
  const initGL=()=>{
  const P=gl.createProgram()
  for(const[k,s]of[[gl.VERTEX_SHADER,VS],[gl.FRAGMENT_SHADER,FS]]){const h=gl.createShader(k);gl.shaderSource(h,s.replace(/^attribute/,'precision highp float;attribute'));gl.compileShader(h);if(!gl.getShaderParameter(h,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(h));gl.attachShader(P,h)}
  gl.linkProgram(P);if(!gl.getProgramParameter(P,gl.LINK_STATUS))throw Error('link');gl.useProgram(P)
  U={};for(const n of['m','t','asp','px','vel','za','zb','dim','oa','ob','ms','rp','wv','sz','g','hd'])U[n]=gl.getUniformLocation(P,n)
  LA=gl.getAttribLocation(P,'a');LB=gl.getAttribLocation(P,'b');const LR=gl.getAttribLocation(P,'r')
  const rb=gl.createBuffer()
  gl.bindBuffer(gl.ARRAY_BUFFER,rb);gl.bufferData(gl.ARRAY_BUFFER,rnd,gl.STATIC_DRAW);gl.enableVertexAttribArray(LR);gl.vertexAttribPointer(LR,2,gl.FLOAT,false,0,0)
  gl.enableVertexAttribArray(LA);gl.enableVertexAttribArray(LB);gl.enable(gl.BLEND);gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
  }
  const D={N,asp:1,mouse:[9,9,0],rip:[0,0,9],g:[.5,.5],head:[0,0,0],dim:1,vel:0}
  let mt=[9,9],mf=0
  // без видеокарты рисует обычный холст: те же сцены, точек поменьше
  const goSoft=()=>{gl=null;const c=document.createElement('canvas');c.id=cv.id;c.setAttribute('aria-hidden','true');cv.replaceWith(c);cv=c;ro.disconnect();ro.observe(cv);soft=Soft(cv,rnd,N);D.size()}
  const ro=new ResizeObserver(()=>D.size())
  D.size=()=>{if(!cv.clientWidth)return;cv.width=cv.clientWidth*dpr;cv.height=cv.clientHeight*dpr;if(gl)gl.viewport(0,0,cv.width,cv.height);D.asp=cv.width/cv.height;D.h=cv.clientHeight}
  ro.observe(cv);if(gl)try{initGL();cv.addEventListener('webglcontextlost',goSoft,{once:true})}catch(e){console.warn(e);gl=null}
  if(gl)D.size();else goSoft()
  D.xy=e=>{const b=cv.getBoundingClientRect();return[((e.clientX-b.left)/b.width*2-1)*D.asp,1-(e.clientY-b.top)/b.height*2]}
  addEventListener('pointermove',e=>{if(e.pointerType==='touch')return;mt=D.xy(e);if(!mf)D.mouse=[...mt,0];mf=1;clearTimeout(D.idle);D.idle=setTimeout(()=>mf=0,900)})
  document.documentElement.addEventListener('pointerleave',()=>mf=0)
  D.shock=(x,y)=>{if(!CALM)D.rip=[x,y,0]}
  // фигура: points = массив [x,y,z,цвет], size = точка в долях высоты, k = характер движения
  D.shape=(pts,o={})=>{
    pts.sort((p,q)=>p[0]-q[0]+(Math.random()-.5)*.5)
    const f=new Float32Array(N*4);for(let i=0;i<N;i++){const p=pts[Math.floor(i*pts.length/N)];f.set(p,i*4)}
    let buf=null;if(gl){buf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,f,gl.STATIC_DRAW)}
    let w=0,h=0;for(const p of pts){w=Math.max(w,Math.abs(p[0]));h=Math.max(h,Math.abs(p[1]))}
    return{buf,f,w:o.w||w,h:o.h||h,k:o.k||0,size:o.size||.0052,al:o.al??1,free:()=>gl&&gl.deleteBuffer(buf)}}
  let last=performance.now(),T=0
  D.draw=(A,B,m,pa,pb)=>{
    const n=performance.now(),dt=Math.min(.05,(n-last)/1000);last=n;if(!CALM)T+=dt
    D.rip[2]+=dt*1.15;const M=D.mouse;M[2]+=((mf?1:0)-M[2])*.08;M[0]+=(mt[0]-M[0])*.16;M[1]+=(mt[1]-M[1])*.16
    if(soft){soft(D,A,B,m,pa,pb,T,CALM?0:D.vel);return}
    gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT)
    gl.bindBuffer(gl.ARRAY_BUFFER,A.buf);gl.vertexAttribPointer(LA,4,gl.FLOAT,false,0,0)
    gl.bindBuffer(gl.ARRAY_BUFFER,B.buf);gl.vertexAttribPointer(LB,4,gl.FLOAT,false,0,0)
    gl.uniform1f(U.m,m);gl.uniform1f(U.t,T);gl.uniform1f(U.asp,D.asp);gl.uniform1f(U.px,cv.height/2*(D.asp<1.05?1.3:1));gl.uniform1f(U.vel,CALM?0:D.vel)
    gl.uniform1f(U.za,A.al);gl.uniform1f(U.zb,B.al);gl.uniform1f(U.dim,D.dim);gl.uniform3fv(U.oa,pa);gl.uniform3fv(U.ob,pb);gl.uniform3fv(U.ms,M);gl.uniform3fv(U.rp,D.rip)
    gl.uniform2f(U.wv,A.k,B.k);gl.uniform2f(U.sz,A.size*pa[2],B.size*pb[2]);gl.uniform2fv(U.g,D.g);gl.uniform3fv(U.hd,D.head)
    gl.drawArrays(gl.POINTS,0,N)}
  // вписать фигуру в прямоугольник экрана
  D.fit=(s,x,y,w,h)=>[x,y,Math.min(w/s.w,h/s.h)]
  return D}

// --- фигуры ---
const pick=(a,n)=>{const o=[];for(let i=0;i<n;i++)o.push(a[Math.random()*a.length|0]);return o}
function fromCanvas(W,H,draw,n,sc,z=.02){
  const c=document.createElement('canvas');c.width=W;c.height=H;const x=c.getContext('2d',{willReadFrequently:true});draw(x,W,H)
  const d=x.getImageData(0,0,W,H).data,o=[];for(let i=0;i<W*H;i++)if(d[i*4+3]>120&&Math.max(d[i*4],d[i*4+1])>90)o.push(i)
  return pick(o,n).map(i=>[((i%W)+Math.random()-W/2)*sc,(H/2-(i/W|0)-Math.random())*sc,(Math.random()-.5)*z,d[i*4]>d[i*4+1]*1.6?1:d[i*4+1]>d[i*4]*1.6?4:0])}
const word=n=>fromCanvas(1200,420,(x,W,H)=>{x.fillStyle='#fff';x.font='900 300px LoviWord';x.textAlign='center';x.textBaseline='middle';x.fillText('LOVI',W/2,H/2)},n,1/420,.16)
const env=x=>.18+.82*Math.abs(Math.sin(x*5.3)*Math.cos(x*2.1+.6))*(.45+.55*Math.abs(Math.sin(x*17)))
function stems(n){const o=[],B=70;for(let i=0;i<n;i++){const r=i%2,b=Math.random()*B|0,x=(b/(B-1)*2-1)*1.5;o.push([x+(Math.random()-.5)*.016,(r?-.42:.42)+(Math.random()*2-1)*env(x+r*1.3)*.52,0,2+r])}return o}
// мелодия: [начало в восьмых, midi, ступень от нижней линейки, длина]
const MEL=[[0,69,3,2],[2,72,5,1],[3,71,4,1],[4,69,3,2],[6,64,0,2],[8,69,3,2],[10,72,5,1],[11,74,6,1],[12,72,5,2],[14,69,3,2],[16,67,2,2],[18,76,7,1],[19,74,6,1],[20,72,5,2],[22,67,2,2],[24,71,4,2],[26,74,6,1],[27,72,5,1],[28,71,4,4]]
// QR собран из светлых клеток: тёмные остаются фоном, поэтому код читается камерой
function qrShape(D,text){const q=qrcode(0,'M');q.addData(unescape(encodeURIComponent(text)),'Byte');q.make();const c=q.getModuleCount(),W=c+4,cells=[]
  for(let y=-2;y<c+2;y++)for(let x=-2;x<c+2;x++)if(x<0||y<0||x>=c||y>=c||!q.isDark(y,x))cells.push([x+2,y+2])
  const k=Math.max(2,Math.floor(Math.sqrt(D.N/cells.length))),p=[],u=2/W
  for(const[x,y]of cells)for(let i=0;i<k*k;i++)p.push([-1+(x+((i%k)+.5)/k)*u,1-(y+((i/k|0)+.5)/k)*u,0,0])
  return D.shape(p,{k:10,size:u/k*(D.asp<1.05?1.12:1.38)})}
// цвет в рисунке: #fff светлая, #f00 акцент, #0f0 живая часть (своё движение в шейдере)
const download=n=>{const k=n*.3|0;return fromCanvas(900,900,x=>{x.lineWidth=16;x.strokeStyle='#fff';x.beginPath();x.roundRect(90,400,720,430,70);x.stroke();
  x.fillStyle='#fff';x.beginPath();x.moveTo(385,520);x.lineTo(385,710);x.lineTo(550,615);x.closePath();x.fill()
  x.fillRect(170,772,560,8);x.fillStyle='#f00';x.fillRect(170,768,240,16);x.beginPath();x.arc(410,776,17,0,7);x.fill()},n-k,2/900,.06).concat(fromCanvas(900,900,x=>{x.fillStyle='#0f0';x.fillRect(405,300,90,150);x.beginPath();x.moveTo(330,435);x.lineTo(570,435);x.lineTo(450,560);x.closePath();x.fill()},k,2/900,.06))}
const cat=n=>{const bg=fromCanvas(900,900,x=>{x.fillStyle=x.strokeStyle='#0f0';x.beginPath();x.arc(660,235,105,0,7);x.fill();x.lineWidth=5
    for(let k=0;k<9;k++){x.beginPath();for(let X=30;X<=870;X+=10)x.lineTo(X,560+k*36+Math.sin(X/95+k*.7)*26*(1-k/12));x.stroke()}
    for(const[X,Y,R]of[[120,130,7],[230,260,5],[330,90,6],[480,170,5],[820,420,6],[90,380,5],[800,90,6],[540,60,5]]){x.beginPath();x.arc(X,Y,R*1.6,0,7);x.fill()}
    x.lineWidth=12;x.beginPath();x.roundRect(24,24,852,852,60);x.stroke()},n*.42|0,2/900,.1)
  return bg.concat(fromCanvas(900,900,x=>{x.fillStyle='#f00';x.beginPath();x.moveTo(300,800);x.bezierCurveTo(262,640,300,520,352,452);x.bezierCurveTo(312,410,304,350,318,214);x.quadraticCurveTo(372,240,404,290);x.quadraticCurveTo(450,276,496,290);x.quadraticCurveTo(528,240,582,214);x.bezierCurveTo(596,350,588,410,548,452);x.bezierCurveTo(600,520,638,640,600,800);x.closePath();x.fill()
    x.strokeStyle='#f00';x.lineWidth=46;x.lineCap='round';x.beginPath();x.moveTo(585,775);x.bezierCurveTo(740,800,770,660,690,610);x.stroke()
    x.globalCompositeOperation='destination-out';for(const X of[396,504]){x.beginPath();x.ellipse(X,362,21,27,0,0,7);x.fill()}x.lineWidth=9;x.beginPath();x.moveTo(450,640);x.lineTo(450,800);x.moveTo(432,408);x.lineTo(450,424);x.lineTo(468,408);x.stroke()},n*.58|0,2/900,.12))}
const song=n=>{const o=[],w=n*.42|0;for(let i=0;i<w;i++){const b=Math.random()*46|0,x=-1.55+b/45*1.45;o.push([x+(Math.random()-.5)*.014,(Math.random()*2-1)*env(x*1.4+.4)*.62*Math.min(1,(-x+.12)*3),(Math.random()-.5)*.05,x<-.9?1:0])}
  return o.concat(fromCanvas(1000,640,x=>{x.strokeStyle=x.fillStyle='#fff';const y=430,G=52;x.lineWidth=4;for(let i=0;i<5;i++){x.beginPath();x.moveTo(0,y-i*G);x.lineTo(960,y-i*G);x.stroke()}
    x.lineWidth=9;x.beginPath();x.moveTo(958,y);x.lineTo(958,y-4*G);x.stroke();x.font='250px Clef';x.fillText('\u{1D11E}',50,y-G)
    const N=[[300,1],[440,3],[560,5],[700,4],[840,2]].map(([X,s])=>[X,y-s*G/2]);for(const[X,Y]of N){x.save();x.translate(X,Y);x.rotate(-.35);x.beginPath();x.ellipse(0,0,34,24,0,0,7);x.fill();x.restore()}
    x.lineWidth=9;const st=(i,Y2)=>{x.beginPath();x.moveTo(N[i][0]+30,N[i][1]-6);x.lineTo(N[i][0]+30,Y2);x.stroke()};st(0,N[0][1]-170);st(1,170);st(2,120);st(3,N[3][1]-170);st(4,N[4][1]-170);x.lineWidth=24;x.beginPath();x.moveTo(N[1][0]+30,176);x.lineTo(N[2][0]+30,126);x.stroke()},n-w,1.62/1000,.02).map(p=>[p[0]+.76,p[1]+.06,p[2],p[3]]))}
// куб из отдельных кубиков, чтобы читались грани
const cube=n=>{const o=[];for(let i=0;i<n;i++){const f=i%6,u=Math.random()*8,v=Math.random()*8,g=.12,A=(Math.floor(u)+g+(u%1)*(1-2*g))/4-1,B=(Math.floor(v)+g+(v%1)*(1-2*g))/4-1,s=f%2?.62:-.62,P=[A*.62,B*.62];o.push(f<2?[s,P[0],P[1],0]:f<4?[P[0],s,P[1],0]:[P[0],P[1],s,0])}return o}
const ring=n=>{const o=[],S=[[0,1.55,1],[1.55,2.75,0],[2.75,3.6,0],[3.6,4.9,0],[4.9,6.283,0]],H=[.34,.2,.12,.26,.16];for(let i=0;i<n;i++){const k=Math.random()<.34?0:1+(Math.random()*4|0),[a,b,c]=S[k],q=a+.05+Math.random()*(b-a-.1),t=Math.random(),R=t<.5?.52+.46*Math.sqrt(Math.random()):t<.8?.98:.52;o.push([Math.cos(q)*R,Math.sin(q)*R,t<.5?H[k]:Math.random()*H[k],c])}return o}
const devices=n=>{const f=n*.2|0,o=fromCanvas(1500,800,x=>{x.strokeStyle=x.fillStyle='#fff';x.lineWidth=14;x.beginPath();x.roundRect(90,170,760,460,40);x.stroke();x.beginPath();x.roundRect(20,655,900,42,21);x.fill();x.lineWidth=12;x.beginPath();x.roundRect(1150,190,260,510,52);x.stroke();x.beginPath();x.roundRect(1236,220,88,20,10);x.fill()
    for(let i=0;i<3;i++){x.beginPath();x.roundRect(170+i*210,280,170,130,24);i==1?(x.fillStyle='#f00',x.fill(),x.fillStyle='#fff'):x.stroke()}x.beginPath();x.roundRect(170,480,590,26,13);x.fill();x.fillStyle='#f00';x.beginPath();x.roundRect(1195,300,170,130,24);x.fill()},n-f,2.3/1500,.04);for(let i=0;i<f;i++)o.push([(Math.random()*2-1)*1.1,0,0,4]);return o}
const ball=n=>{const o=[];for(let i=0;i<n;i++){const y=1-2*(i+.5)/n,r=Math.sqrt(1-y*y),a=i*2.39996,k=i%9==0?1:0;const s=k?1.14:1;o.push([Math.cos(a)*r*s,y*s,Math.sin(a)*r*s,k])}return o}
const mask=(n,src=MASK)=>new Promise(r=>{const i=new Image;i.onload=()=>r(fromCanvas(i.width,i.height,x=>x.drawImage(i,0,0),n,2/i.height,.02));i.src=src})

// ---------- страница ----------
const $=i=>document.getElementById(i),root=$('flow'),stage=root.firstElementChild,D=Dots($('gl')),mob=()=>D.asp<1.05
const ts=[...root.querySelectorAll('.ft')],L=ts.length-1,ALL=L-1,TRY=L-2,win=$('fwin'),rail=$('rail'),bot=$('trybot')
const tr=k=>T[lang][k]||T.ru[k]||'',put=(e,k)=>{e.dataset.i=k;e.textContent=tr(k)}
root.style.height=`calc(${L*90}vh + 100vh)`
const top0=()=>root.getBoundingClientRect().top,span=()=>root.offsetHeight-stage.offsetHeight
const orb='audiolab video record viewplayer audio voice analysis dictate metro tuner viewphoto:lphoto vector screentext qr viewcdr viewpdf viewarchive viewtorrent convert compress bridge touchpad webcam disk timer'.split(' ').map((n,k,l)=>{
  const[i,t]=n.split(':'),e=document.createElement('b');e.innerHTML=`<img src="img/t_${i}.png" alt=""><span></span>`;put(e.lastChild,'k_'+(t||i));$('orb').append(e);const y=1-2*(k+.5)/l.length;return{e,y,r:Math.sqrt(1-y*y),a:k*2.39996}})
const rb=ts.map((t,k)=>{const b=document.createElement('button');b.type='button';b.innerHTML='<i></i>';b.setAttribute('aria-label',(t.querySelector('h1,h2')||t).textContent.trim());b.onclick=()=>scrollTo({top:scrollY+top0()+span()*k/L,behavior:CALM?'auto':'smooth'});rail.append(b);return b})

// --- звук сцены «Попробуй»: маленькая петля, голос и музыка на разных шинах
let ac,bus,an,next=0,step=0,play=false,tm;const E=60/104/2,buf=new Uint8Array(512),on=[1,1]
const CH=[[45,57,60,64],[41,57,60,65],[48,55,60,64],[43,55,59,62]],hz=m=>440*2**((m-69)/12)
function init(){if(ac){ac.resume();return}ac=new(window.AudioContext||webkitAudioContext)();const out=ac.createDynamicsCompressor();out.connect(ac.destination);bus=[0,1].map(()=>{const g=ac.createGain();g.connect(out);return g});an=bus.map(g=>{const a=ac.createAnalyser();a.fftSize=512;g.connect(a);return a})}
function tone(b,type,m,t,d,v,cut,vib){const o=ac.createOscillator(),g=ac.createGain(),f=ac.createBiquadFilter();o.type=type;o.frequency.value=hz(m);f.type='lowpass';f.frequency.value=cut;g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(v,t+.02);g.gain.setValueAtTime(v*.8,t+d*.6);g.gain.linearRampToValueAtTime(0,t+d);o.connect(f).connect(g).connect(bus[b]);if(vib){const l=ac.createOscillator(),lg=ac.createGain();l.frequency.value=5.6;lg.gain.setValueAtTime(0,t);lg.gain.linearRampToValueAtTime(hz(m)*.011,t+.25);l.connect(lg).connect(o.frequency);l.start(t);l.stop(t+d)}o.start(t);o.stop(t+d+.02)}
function hit(t,k){if(k){const o=ac.createOscillator(),g=ac.createGain();o.frequency.setValueAtTime(140,t);o.frequency.exponentialRampToValueAtTime(42,t+.12);g.gain.setValueAtTime(.55,t);g.gain.exponentialRampToValueAtTime(.001,t+.24);o.connect(g).connect(bus[1]);o.start(t);o.stop(t+.25);return}
  const b=ac.createBuffer(1,2200,ac.sampleRate),d=b.getChannelData(0);for(let i=0;i<2200;i++)d[i]=(Math.random()*2-1)*(1-i/2200)**3;const s=ac.createBufferSource(),f=ac.createBiquadFilter(),g=ac.createGain();s.buffer=b;f.type='highpass';f.frequency.value=6000;g.gain.value=.12;s.connect(f).connect(g).connect(bus[1]);s.start(t)}
function sched(){if(next<ac.currentTime-.5)next=ac.currentTime+.05;while(next<ac.currentTime+.18){const e=step%32,c=CH[e>>3],n=MEL.find(n=>n[0]==e);if(n)tone(0,'sawtooth',n[1],next,n[3]*E*.95,.2,1500,1)
  if(e%4==0)hit(next,1);if(e%2)hit(next,0);if(e%4==0||e%8==3)tone(1,'triangle',c[0]-12+12*(c[0]<43),next,E*1.6,.34,700);if(e%2==0)for(const m of c.slice(1))tone(1,'triangle',m,next,E*1.8,.07,2600);next+=E;step++}}
const mute=()=>{if(ac&&play)bus.forEach((g,i)=>g.gain.setTargetAtTime(on[i],ac.currentTime,.03))}
const start=()=>{init();step=0;next=ac.currentTime+.08;play=true;clearInterval(tm);tm=setInterval(sched,40);sched();mute()},stop=()=>{play=false;clearInterval(tm);if(ac)bus.forEach(g=>g.gain.setTargetAtTime(0,ac.currentTime,.03))}
document.addEventListener('visibilitychange',()=>{if(document.hidden&&play){stop();const b=bot.querySelector('.play');if(b)put(b,'w_play')}})
const level=i=>{if(!play)return on[i]?.75:0;an[i].getByteTimeDomainData(buf);let s=0;for(const v of buf)s+=(v-128)**2;return Math.min(1,Math.sqrt(s/512)/(i?24:15))}

const ready=Promise.race([Promise.all([document.fonts.load('900 80px LoviWord','LOVI'),document.fonts.load('80px Clef','\u{1D11E}')]).catch(()=>{}),new Promise(r=>setTimeout(r,2500))])
Promise.all([ready,mask(17000,MASKT)]).then(([,mk])=>{
  const n=D.N,core=D.shape(ball(n),{k:3,size:.013,w:1.16,h:1.16}),kitty=D.shape(cat(n),{k:5,size:.0095,w:1,h:1}),voices=D.shape(stems(n),{k:1,size:.0085,w:1.52,h:.86})
  const S=[D.shape(word(n),{size:.0058}),D.shape(download(n),{k:4,size:.0085,w:.85,h:1}),kitty,D.shape(cube(n),{k:6,size:.0085,w:1,h:1}),D.shape(song(n),{k:9,size:.0085,w:1.6,h:.75}),D.shape(ring(n),{k:7,size:.0098,w:1.15,h:1}),D.shape(devices(n),{k:8,size:.008,w:1.18,h:.7}),qrShape(D,'https://lovi.voob.kz'),core,core,core,D.shape(mk,{size:.005,w:1.4625,h:1})]
  // рисунок стоит у середины экрана рядом с текстом, а не у края
  const side=(i,hw)=>{const p=D.fit(S[i],0,0,hw,i==7?.6:.68);p[0]=(p[2]*S[i].w+.1)*(i%2?1:-1);return p}
  const place=i=>{const a=D.asp,ph=mob()
    if(i==0)return D.fit(S[0],0,ph?.3:.27,Math.min(a*.86,1.32),.62)
    if(i==TRY)return D.fit(core,0,ph?.17:.07,a*.6,ph?.34:.4)
    if(i==ALL)return D.fit(core,0,ph?.12:.2,a*.4,ph?.26:.27)
    if(i==L)return D.fit(S[L],0,ph?.2:.25,a*.9,.56)
    return ph?D.fit(S[i],0,.27,a*.86,.46):side(i,Math.min(a*.45-.08,.7))}

  // --- «Попробуй»: файл бросают в ядро, рой превращается в результат
  let A=core,B=core,m=1,mode='ball',near=0,cut=0,old=null
  const box=s=>{if(s==core){const p=place(TRY);p[2]*=1+near*.16;return p}return D.fit(s,0,mob()?.05:-.04,Math.min(D.asp*.88,1.7),s==voices?.48:s.k==11?.56:.43)}
  const to=s=>{if(old&&old!=s&&old!=B)old.free();old=A.k==10?A:null;A=B;B=s;m=0}
  const say=(h,p)=>{put($('tryh'),h);put($('tryp'),p)}
  const btn=(k,c,f)=>{const b=document.createElement('button');b.type='button';b.className='fp '+c;put(b,k);b.onclick=()=>f(b);bot.append(b);return b}
  const again=()=>btn('w_again','',()=>home())
  const tools={
    voice(){say('w_vh','w_vp');to(voices);on[0]=on[1]=1;const p=btn('w_play','on play',b=>{play?stop():start();put(b,play?'w_pause':'w_play')});['w_voice','w_music'].forEach((k,i)=>btn(k,i?'on':'hot on',b=>{on[i]^=1;b.classList.toggle('on',!!on[i]);b.setAttribute('aria-pressed',!!on[i]);mute();if(!play){start();put(p,'w_pause')}}));again()},
    photo(){const cap=()=>{if(cut)say('w_ch','w_cp');else{put($('tryh'),'w_f_photo');delete $('tryp').dataset.i;$('tryp').textContent=''}};cut=0;cap();g[0]=0;to({...kitty,k:11});const ct=setTimeout(()=>{if(mode=='photo'){cut=1;cap();put(cb,'w_back')}},1500);const cb=btn('w_cut','on',b=>{clearTimeout(ct);cut^=1;cap();put(b,cut?'w_back':'w_cut')});again()},
    qr(){say('w_wh','w_wp');const i=document.createElement('input');i.value='https://lovi.voob.kz';i.maxLength=90;i.setAttribute('aria-label',tr('w_wh'));bot.append(i);let w;const mk=()=>to(qrShape(D,i.value||' '));i.oninput=()=>{clearTimeout(w);w=setTimeout(()=>{if(mode=='qr')mk()},300)};mk();again()}}
  const run=(id,x,y)=>{D.shock(x,y);near=0;bot.replaceChildren();mode=id;tools[id]()}
  function home(){stop();mode='ball';bot.replaceChildren();say('w_th','w_tp');if(B!=core)to(core)
    for(const[id,ic]of[['voice','voice'],['photo','viewphoto'],['qr','qr']]){
      const b=document.createElement('button');b.type='button';b.className='ff';b.innerHTML=`<img src="img/t_${ic}.png" alt=""><span><b></b><small></small></span>`;put(b.querySelector('b'),'w_f_'+id);put(b.querySelector('small'),'w_d_'+id);bot.append(b);let sx,sy,dr=0,X=0,Y=0
      const mv=(x,y)=>{X=x;Y=y;b.style.setProperty('--x',x+'px');b.style.setProperty('--y',y+'px')}
      const go=()=>{const r=b.getBoundingClientRect(),g=$('gl').getBoundingClientRect(),P=place(TRY),cx=g.left+(P[0]/D.asp+1)/2*g.width,cy=g.top+(1-P[1])/2*g.height;b.classList.remove('drag');mv(X+cx-r.left-r.width/2,Y+cy-r.top-r.height/2);b.style.setProperty('--s',.05);b.style.opacity=0;near=1;[...bot.children].forEach(e=>{e.style.pointerEvents='none';if(e!=b)e.style.opacity=0});setTimeout(()=>run(id,P[0],P[1]),CALM?0:430)}
      const over=e=>{const P=place(TRY),[x,y]=D.xy(e);return Math.hypot(x-P[0],y-P[1])}
      b.onpointerdown=e=>{if(e.pointerType=='touch')return;sx=e.clientX;sy=e.clientY;dr=1;b.setPointerCapture(e.pointerId)}
      b.onpointermove=e=>{if(!dr)return;const x=e.clientX-sx,y=e.clientY-sy;if(dr==1&&Math.hypot(x,y)<6)return;dr=2;b.classList.add('drag');mv(x,y);near=Math.max(0,Math.min(1,1.5-over(e)))}
      b.onpointerup=e=>{if(dr==2){if(over(e)<.62)go();else{b.classList.remove('drag');mv(0,0);near=0}setTimeout(()=>dr=0)}else dr=0}
      b.onpointercancel=()=>{dr=0;near=0;b.classList.remove('drag');mv(0,0)}
      b.onclick=()=>{if(!dr)go()}}}
  home()

  const cl=x=>Math.max(0,Math.min(1,x)),ss=x=>x*x*(3-2*x),g=[.75,.75]
  // прокрутка только выбирает сцену, а переход доигрывает сам: замереть на полпути нельзя
  let mark=L*cl(-top0()/span()),dir=1,sc=Math.round(mark),t0=performance.now()
  const choose=q=>{if((q-mark)*dir>0)mark=q;else if(Math.abs(q-mark)>.08){dir=-dir;mark=q}
    if(dir>0)sc=Math.max(sc,Math.ceil(q-.2));else sc=Math.min(sc,Math.floor(q+.2))}
  let pos=sc,prev=pos,intro=CALM||pos>.3?1:0,spin=0,was=null
  const dust=D.shape(Array.from({length:n},()=>[(Math.random()*2-1)*3.2,(Math.random()*2-1)*1.6,(Math.random()-.5)*2,Math.random()<.12?1:0]),{size:.005,al:.5})
  root.addEventListener('pointerdown',e=>{if(!e.target.closest('a,button,input,.mac'))D.shock(...D.xy(e))})
  const loop=()=>{requestAnimationFrame(loop);const now=performance.now(),dt=Math.min(.05,(now-t0)/1000),F=dt*60;t0=now
    const r=root.getBoundingClientRect(),h0=stage.offsetHeight,inside=r.bottom>h0*.45
    if(inside!==was){was=inside;document.body.classList.toggle('inflow',inside)}
    if(r.bottom<-50){if(mode!='ball')home();return}
    choose(L*cl(-r.top/span()));const away=sc!=TRY
    if(away&&mode!='ball')home()
    const busy=mode!='ball'||m<1,aim=busy?TRY:sc,gap=aim-pos,step=dt*.9*Math.max(1,Math.abs(gap)*1.6)
    pos=CALM||Math.abs(gap)<=step?aim:pos+Math.sign(gap)*step;D.vel+=((pos-prev)/Math.max(.2,F)*7-D.vel)*.15;D.vel=Math.max(-.5,Math.min(.5,D.vel));prev=pos;if(!CALM)spin+=.0042*F
    const i=Math.max(0,Math.min(L-1,Math.floor(pos))),mm=cl((pos-i-.1)/.8)
    const w=cl((pos-L+.2)/.17);D.dim=1-w*.96
    const P=place(L),h=P[2]*h0;Object.assign(win.style,{opacity:w,height:h+'px',left:stage.clientWidth/2-h*1.4625/2+'px',top:(1-P[1])*h0/2-h/2+'px',transform:`scale(${1+.04*(1-w)})`})
    if(mode=='photo'){g[0]+=(cut-g[0])*.045;D.g[0]=g[0]}else for(const j of[0,1]){g[j]+=((mode=='voice'?level(j):.75)-g[j])*.3;if(mode=='voice'||m>=1)D.g[j]=g[j]}
    if(intro<1){intro=Math.min(1,intro+.009*F);D.draw(dust,S[0],intro,[0,0,1],place(0))}
    else if(busy){m=Math.min(1,m+(CALM?1:(away?.035:.0135)*F));D.draw(A,B,m,box(A),box(B))}
    else if(Math.abs(pos-TRY)<.26&&near)D.draw(core,core,1,box(core),box(core))
    else D.draw(S[i],S[i+1],mm,place(i),place(i+1))
    // настоящие значки вылетают из ядра на орбиту, а к финалу втягиваются в окно
    const d=pos-ALL,k=ss(cl((d+.5)/.42)),z=ss(cl((d-.3)/.45)),C=place(ALL),ph=mob(),R=k*(1-z)
    for(const o of orb){if(R<.02){if(o.v!==0){o.e.style.visibility='hidden';o.v=0}continue}o.v=1
      const a=o.a+spin*1.6+(1-k)*2.4,x=Math.cos(a)*o.r,Z=Math.sin(a)*o.r,q=1/(1-Z*.32),rx=ph?stage.clientWidth*.4:Math.min(stage.clientWidth*.36,h0*.78),ry=h0*(ph?.27:.25)
      o.e.style.visibility='visible';o.e.style.zIndex=Z>0?5:1;o.e.style.opacity=R*(.35+.65*(Z*.5+.5));o.e.style.transform=`translate(${x*rx*R*q}px,${-C[1]*h0/2-o.y*ry*R}px) scale(${q*(.3+.7*R)})`}
    ts.forEach((t,j)=>{const d0=j-pos,d=Math.sign(d0)*Math.max(0,Math.abs(d0)-.13),o=cl((j==L?1.2:1.35)-Math.abs(d0)*4.4);t.style.setProperty('--d',d*1.6);t.style.setProperty('--o',j==0?o*Math.max(0,intro*2-1):o);t.style.visibility=o>0?'visible':'hidden'})
    if(rail.n!==sc){rail.n=sc;rb.forEach((b,j)=>j==sc?b.setAttribute('aria-current','true'):b.removeAttribute('aria-current'))}}
  loop()})
})()
