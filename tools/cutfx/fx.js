// Общая часть шейдеров. u: точка кадра 0..1 (снизу вверх), p: ход 0..1.
// a() прошлый кадр, b() новый, o() объект с прозрачностью (цвет умножен на неё), g() фон под объектом.
const HEAD = `#version 300 es
precision highp float;
uniform sampler2D A,B,O; uniform float P,K,S,N; uniform vec2 R; out vec4 C;
#define PI 3.14159265
float K2;
vec3 a(vec2 u){return texture(A,u).rgb;}
vec3 b(vec2 u){return texture(B,u).rgb;}
vec3 g(vec2 u){return textureLod(B,u,3.).rgb*.42;}
vec4 o(vec2 u){vec2 e=step(vec2(0),u)*step(u,vec2(1));return texture(O,u)*e.x*e.y;}
vec4 ol(vec2 u,float l){vec2 e=step(vec2(0),u)*step(u,vec2(1));return textureLod(O,u,l)*e.x*e.y;}
float h1(vec2 v){vec3 q=fract(vec3(v.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
vec2 h2(vec2 v){return vec2(h1(v),h1(v+71.7));}
float ns(vec2 v){vec2 i=floor(v),f=fract(v);f=f*f*(3.-2.*f);return mix(mix(h1(i),h1(i+vec2(1,0)),f.x),mix(h1(i+vec2(0,1)),h1(i+1.),f.x),f.y);}
float fb(vec2 v){float s=0.,k=.5;for(int i=0;i<5;i++){s+=k*ns(v);v=mat2(1.6,1.2,-1.2,1.6)*v;k*=.5;}return s;}
float sq(float x){return clamp(x,0.,1.);}
float io(float x){x=sq(x);return x*x*(3.-2.*x);}
float q4(float x){x=sq(x);return x<.5?8.*x*x*x*x:1.-8.*pow(1.-x,4.);}
float ou(float x){return 1.-pow(1.-sq(x),3.);}
mat2 ro(float t){float c=cos(t),s=sin(t);return mat2(c,-s,s,c);}
float lu(vec3 c){return dot(c,vec3(.3,.59,.11));}
float bx(vec2 v,vec2 s,float r){vec2 d=abs(v)-s+r;return length(max(d,0.))+min(max(d.x,d.y),0.)-r;}
vec3 on(vec2 u,vec4 c){return g(u)*(1.-c.a)+c.rgb;}
`
// Настоящая смазка движения: кадр усредняется по «выдержке» S из N мгновений.
const TAIL = `
void main(){vec2 u=gl_FragCoord.xy/R;float j=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));K2=j;
vec3 s=vec3(0);for(float i=0.;i<N;i++){float t=N>1.?clamp(P+((i+j)/N-.5)*S*smoothstep(0.,.08,P)*smoothstep(1.,.92,P),0.,1.):P;s+=fx(u,t);}C=vec4(s/N,1);}`

const FX = [
// ── Камера
{k:'whip',g:'cam',n:'Рывок камеры',d:'Камера резко уходит вбок и ловит новый кадр. Оба клипа едут одной лентой.',t:.6,s:.07,m:20,p:.32,c:`
vec3 fx(vec2 u,float p){float s=q4(p)*3.;s+=.07*sin(p*PI*2.)*-1.*step(.5,p)*(1.-p)*2.;float x=u.x+s;u.y+=.035*sin(s*2.1);return x<2.?a(vec2(x,u.y)):b(vec2(x-3.,u.y));}`},
{k:'pull',g:'cam',n:'Пролёт насквозь',d:'Влетаем в центр кадра и вылетаем в следующем. Классика трэвел-роликов.',t:.7,s:.08,m:20,p:.6,c:`
vec3 fx(vec2 u,float p){float z=q4(p)*2.;vec2 c=u-.5;return z<1.?a(.5+c*exp(-z*1.9)):b(.5+c*exp((2.-z)*1.4));}`},
{k:'spin',g:'cam',n:'Закрут',d:'Кадр прокручивается вокруг центра, стык спрятан в смазе.',t:.7,s:.07,m:20,c:`
vec3 fx(vec2 u,float p){float z=q4(p);vec2 w=vec2(R.x/R.y,1);vec2 c=(u-.5)*w*(1.-.35*sin(z*PI));c=ro(z<.5?z*PI:(z-1.)*PI)*c;c=c/w+.5;return z<.5?a(c):b(c);}`},
{k:'beat',g:'cam',n:'Удар бита',d:'Замах, удар, отдача. Ставить ровно на бочку.',t:.6,s:.03,m:6,p:.4,c:`
vec3 fx(vec2 u,float p){vec2 c=u-.5;if(p<.3){float t=p/.3;return a(.5+c*(1.-.14*t*t*t));}
float t=(p-.3)/.7,k=exp(-5.*t)*(1.-t);vec2 o=k*.035*vec2(sin(t*60.),cos(t*47.));float z=1./(1.+.5*k*cos(t*13.));
vec3 r=vec3(b(.5+c*z*(1.-k*.07)+o).r,b(.5+c*z+o).g,b(.5+c*z*(1.+k*.07)+o).b);return r+k*k*.55;}`},
// ── Свет
{k:'prism',g:'light',n:'Призма',d:'Кадр раскладывается на спектр и собирается уже новым.',t:.8,p:.42,c:`
vec3 fx(vec2 u,float p){float m=sin(p*PI);m*=m;vec2 d=(u-.5)*(.9+.5*fb(u*3.))+vec2(.18,.05);vec3 s=vec3(0),w=vec3(0);
for(float i=0.;i<24.;i++){float x=(i+K2)/24.;vec3 c=clamp(1.5-abs(4.*x-vec3(3.,2.,1.)),0.,1.);vec2 v=u+d*(x-.5)*m*.75;float q=smoothstep(.3,.7,p+(x-.5)*.35*m);s+=c*mix(a(v),b(v),q);w+=c;}return s/w*(1.+.35*m);}`},
{k:'beam',g:'light',n:'Луч',d:'Анаморфный блик проходит по кадру и проявляет новый план.',t:.9,c:`
vec3 fx(vec2 u,float p){float x=mix(-.35,1.35,io(p)),d=u.x-x+(u.y-.5)*.16;float n=exp(-d*d*60.);vec2 v=u+vec2(n*.07*sign(d),0);
vec3 c=mix(b(v),a(v),smoothstep(-.05,.05,d));float y=abs(u.y-.52);
c+=vec3(1.,.86,.66)*exp(-abs(d)*26.)*1.1+vec3(1.,.55,.28)*exp(-abs(d)*7.)*.5;c+=vec3(.45,.7,1.)*exp(-y*55.)*exp(-abs(d)*2.6)*.9;return c;}`},
{k:'burn',g:'light',n:'Прожог плёнки',d:'Плёнка тлеет от середины: угольная кромка, искры, новый кадр.',t:1,c:`
vec3 fx(vec2 u,float p){vec2 w=u*vec2(R.x/R.y,1);float n=fb(w*3.4+4.)*.75+length((u-vec2(.56,.46))*vec2(R.x/R.y,1))*.62+fb(w*17.)*.07;
float x=n-mix(.1,1.55,pow(p,1.25));vec3 c=x<0.?b(u):a(u);if(x>0.){c=mix(vec3(.05,.02,.01),c*mix(vec3(1.,.6,.35),vec3(1),smoothstep(.05,.3,x)),smoothstep(.02,.13,x));}
float e=exp(-abs(x)*(x>0.?55.:26.));c+=vec3(1.,.42,.08)*e*1.5+vec3(1.,.9,.5)*exp(-abs(x)*150.);
c+=vec3(1.,.5,.15)*step(.988,h1(floor(w*150.)+floor(p*26.)))*exp(-abs(x)*9.)*1.2;return c;}`},
{k:'bokeh',g:'light',n:'Боке',d:'Объектив теряет фокус, огни распускаются кругами, фокус ловит новый кадр.',t:.9,p:.6,c:`
vec3 fx(vec2 u,float p){float r=.085*pow(sin(p*PI),1.4);vec3 s=vec3(0);float w=0.,q=smoothstep(.38,.62,p);
for(float i=0.;i<72.;i++){float t=(i+K2*.9)*2.3999632,l=sqrt((i+.5)/72.)*r;vec2 v=u+vec2(cos(t)*R.y/R.x,sin(t))*l;vec3 c=mix(a(v),b(v),q);float k=1.+pow(lu(c),4.)*60.*smoothstep(0.,.03,r);s+=c*k;w+=k;}return s/w;}`},
// ── Материя
{k:'liquid',g:'mat',n:'Жидкость',d:'Картинка плавится и перетекает в следующую, по волне бежит блик.',t:1,c:`
float hh(vec2 u,float p){vec2 v=u*vec2(R.x/R.y,1)*2.4+vec2(p*1.1,-p*.7);v+=1.1*ns(v*.9+p);return ns(v)*.62+ns(v*2.1+5.)*.26+ns(v*4.3+9.)*.05;}
vec3 fx(vec2 u,float p){float e=.006,h=hh(u,p);vec2 n=vec2(hh(u+vec2(e,0),p)-h,hh(u+vec2(0,e),p)-h)/e;float m=sin(p*PI);
vec3 x=a(u+n*.16*io(p*1.3)),y=b(u-n*.16*io((1.-p)*1.3));float q=smoothstep(-.06,.06,mix(-.25,1.2,p)-h);
vec3 c=mix(x,y,q);float l=pow(max(0.,dot(normalize(vec3(-n*.5,1)),normalize(vec3(.5,.6,.65)))),26.);return c+l*m*.55;}`},
{k:'drop',g:'mat',n:'Капля',d:'От центра расходится волна и преломляет кадр, за ней уже другой план.',t:1,c:`
vec3 fx(vec2 u,float p){vec2 w=vec2(R.x/R.y,1),c=(u-.5)*w;float r=length(c),f=io(p)*(length(w)*.5+.2),d=r-f;float k=(1.-p*.7)*smoothstep(0.,.1,p);
float v=sin(d*46.)*exp(-abs(d)*9.)*k;vec2 o=normalize(c+1e-5)/w*v*.06;vec3 s=mix(b(u-o),a(u-o),smoothstep(-.012,.012,d));return s*(1.+v*.35)+pow(max(0.,v),3.)*.55;}`},
{k:'ink',g:'mat',n:'Тушь',d:'Тушь расползается по мокрой бумаге, в пятнах проступает новый кадр.',t:1.1,c:`
vec3 fx(vec2 u,float p){vec2 w=vec2(R.x/R.y,1),v=u*w;float n=fb(v*4.)*.5+fb(v*13.)*.13,f=9.;
for(float i=0.;i<6.;i++){vec2 c=(vec2(fract(i*.618+.12),fract(i*.381+.3))*.8+.1)*w;f=min(f,length(v-c)-max(0.,p*1.25-i*.07)*.95);}f+=n*.62-.3+.3*(1.-p)-.3*p*p;
vec3 x=a(u),y=b(u);float q=smoothstep(.05,-.05,f),e=exp(-f*f*190.);return mix(x,y,q)*(1.-.86*e)+vec3(.02,.02,.05)*e;}`},
{k:'dust',g:'mat',n:'В пыль',d:'Кадр рассыпается на частицы, их уносит ветром.',t:1.2,c:`
float rl(vec2 v){return v.x*.55+fb(v*vec2(R.x/R.y,1)*4.)*.45;}
vec3 fx(vec2 u,float p){float T=p*1.75-.08;vec3 c=b(u);float z=R.y>R.x?100.:190.;
for(float i=0.;i<28.;i++){float t=(i+K2)/28.*.85;vec2 f=vec2(.42,.2)*t*(.6+t)+.16*t*vec2(ns(u*7.+t*2.)-.5,ns(u*7.+9.-t*2.)-.5)*2.;vec2 v=u-f;if(v.x<0.||v.y<0.||v.y>1.)continue;
vec2 id=floor(v*vec2(R.x/R.y,1)*z);float l=T-rl(v)-h1(id)*.12;if(abs(l-t)<.85/28.&&h1(id+3.)>t*1.15){c=mix(c,a(v)*(1.+t*.3),1.-t*.9);break;}}
return rl(u)+h1(floor(u*vec2(R.x/R.y,1)*z))*.12>T?a(u):c;}`},
{k:'paper',g:'mat',n:'Рваная бумага',d:'Кадр рвут пополам: белое волокно по краю, тень на новом плане.',t:.9,s:.02,m:3,c:`
float ln(float y){return .5+(fb(vec2(y*3.,2.))-.5)*.3+(ns(vec2(y*46.,1.))-.5)*.014+(ns(vec2(y*130.,5.))-.5)*.008;}
vec3 fx(vec2 u,float p){float e=pow(p,2.2),y=e*.72;vec2 w=vec2(R.x/R.y,1);vec2 l=ro(.22*e)*((u-vec2(.5,0))*w)/w+vec2(.5+y,0),r=ro(-.22*e)*((u-vec2(.5,0))*w)/w+vec2(.5-y,0);
float op=smoothstep(0.,.05,p),dl=l.x-ln(l.y),dr=ln(r.y)-r.x,f=(.012+.02*ns(vec2(u.y*19.,3.)))*op;vec3 c=b(u);c*=1.-.6*exp(-max(0.,min(dl,dr))*16.)*(1.-p);
vec3 wh=vec3(.95,.94,.91)*(.86+.2*ns(u*w*210.));if(dl<f)c=dl<0.?a(l):wh;if(dr<0.)c=a(r);else if(dr<f*.35&&dl>=f)c=wh*.93;return c;}`},
{k:'flute',g:'mat',n:'Рифлёное стекло',d:'По кадру проезжает ребристое стекло и подменяет картинку за собой.',t:1,c:`
vec3 fx(vec2 u,float p){float n=R.x>R.y?26.:13.,i=floor(u.x*n)/n,l=fract(u.x*n)-.5,x=mix(-.55,1.,io(p));float z=smoothstep(x,x+.1,i)*smoothstep(x+.55,x+.45,i);
vec2 v=u+vec2(-l*.16*z,0);vec3 s=vec3(0);for(float k=0.;k<8.;k++){vec2 t=v+vec2((k+K2)/8.-.5,0)*.022*z;float q=smoothstep(x+.38,x+.18,i+l*.05);s+=mix(a(t),b(t),q);}s/=8.;
return s*(1.+z*(l*.5))+z*pow(.5+l,10.)*.42;}`},
// ── Объём
{k:'cube',g:'vol',n:'Куб',d:'Клипы на гранях куба, с перспективой, светом и отражением в полу.',t:.9,s:.03,m:5,c:`
vec3 fx(vec2 u,float p){float w=R.x/R.y,h=w*.5,t=q4(p)*PI*.5,D=1.7;vec2 c=(u-.5)*vec2(w,1);vec3 s=vec3(0),bg=vec3(.035,.035,.04)*(1.2-length(c));float back=.75*sin(sq(p)*PI);
vec3 ro_=vec3(0,0,D+h+back),rd=vec3(c,-D);mat2 m=ro(t);ro_.xz=m*ro_.xz;rd.xz=m*rd.xz;s=bg;float best=1e5;
for(int i=0;i<2;i++){float T;vec2 q;if(i==0){T=(h-ro_.z)/rd.z;q=(ro_+rd*T).xy;}else{T=(h-ro_.x)/rd.x;vec3 k=ro_+rd*T;q=vec2(-k.z,k.y);}
if(T<=0.||T>=best||abs(q.x)>h)continue;if(i==0&&rd.z>0.||i==1&&rd.x>0.)continue;float li=i==0?mix(1.,.25,sin(t)):mix(.25,1.,sin(t));vec2 v=vec2(q.x/w+.5,q.y+.5);
if(v.y>1.)continue;float fl=1.;if(v.y<0.){if(v.y<-.5)continue;v.y=-v.y;fl=.28*(1.-v.y*2.);}best=T;s=mix(bg,(i==0?a(v):b(v))*li,fl);}return s;}`},
{k:'cards',g:'vol',n:'Карточки',d:'Кадр сжимается в карточку, уезжает, следующая разворачивается. Как в iOS.',t:.9,s:.03,m:6,c:`
vec3 cd(vec2 c,float x,float k,vec3 bg,int w){float s=R.x/R.y;vec2 v=(c-vec2(x*s,0))/k;float d=bx(v,vec2(s,1)*.5,.07*smoothstep(1.,.9,k))*k;bg*=1.-.55*exp(-max(d,0.)*16.)*smoothstep(1.,.95,k);vec2 t=v/vec2(s,1)+.5;return mix(w==0?a(t):b(t),bg,smoothstep(-.001,.002,d)*smoothstep(1.,.999,k));}
vec3 fx(vec2 u,float p){float k=1.-.26*ou(p/.3)*(1.-io((p-.68)/.32)),s=q4((p-.14)/.7);vec2 c=(u-.5)*vec2(R.x/R.y,1);vec3 bg=mix(textureLod(A,u,6.).rgb,textureLod(B,u,6.).rgb,s)*.38;
bg=cd(c,-s*.98,k,bg,0);return cd(c,(1.-s)*.98,k,bg,1);}`},
{k:'shards',g:'vol',n:'Осколки',d:'Трещины бегут от удара, стекло разлетается, за ним новый кадр.',t:1,c:`
vec4 vo(vec2 x){vec2 n=floor(x),f=fract(x),bc;float d=9.,e=9.;for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){vec2 g_=vec2(i,j),r=g_+h2(n+g_)*.9+.05;float l=length(r-f);if(l<d){e=d;d=l;bc=n+r;}else e=min(e,l);}return vec4(bc,d,e-d);}
vec3 fx(vec2 u,float p){vec2 w=vec2(R.x/R.y,1);float z=6.;vec3 c=b(u);vec2 x=u*w*z;vec2 hit=vec2(.5,.52)*w*z;vec4 v0=vo(x);float far=length(x-hit)/z;
float cr=smoothstep(.05,0.,v0.w)*step(far,p*5.);for(float q=1.;q>=0.;q--){vec4 v=vo(x+vec2(0,q*.12*p));float r=length(v.xy-hit)/z,t=sq((p-.18-r*.28)/(.62-.1*h1(v.xy)));if(t<=0.){c=a(u);c=mix(c,vec3(.95),cr*.75);break;}
float s=1.-t*t;if(s<.02)continue;vec2 l=x-v.xy;float an=(h1(v.xy+2.)-.5)*3.*t;vec2 m=ro(an)*l/vec2(s*max(.1,cos(t*2.2*(h1(v.xy+5.)-.2))),s);vec4 k=vo(v.xy+m);if(distance(k.xy,v.xy)<.01){vec2 uv=(v.xy+m)/(w*z);float gl=pow(sq(1.-abs(t-.3-h1(v.xy)*.25)*5.),2.);c=a(uv)*(1.-t*.45)+gl*.6+smoothstep(.06,0.,k.w)*.45;break;}else c*=.82;}return c;}`},
// ── Цифра
{k:'sort',g:'dig',n:'Стекающие пиксели',d:'Строка пикселей залипает и стекает длинными нитями. Глитч-арт, pixel sorting.',t:1,c:`
vec3 fx(vec2 u,float p){float n=R.x>R.y?260.:150.,i=floor(u.x*n),k=ns(vec2(i*.05,1.))*.55+h1(vec2(i,4.))*.22,L=.62*sin(sq(p)*PI)*(.35+h1(vec2(i,8.)));float f=1.15-p*2.05+k*.72;
if(u.y<f)return a(u);if(u.y<f+L){float y=(u.y-f)/L;vec2 v=vec2((i+.5)/n,max(f,0.)+y*.02);return a(v)*(1.25-y*.5)+.05;}return b(u);}`},
{k:'crt',g:'dig',n:'Выключить телевизор',d:'Кинескоп схлопывается в линию и точку, потом включается на другом канале.',t:.9,p:.15,c:`
vec3 fx(vec2 u,float p){vec2 c=u-.5;float f=p<.5?1.:0.,t=p<.5?p/.5:(1.-p)/.5;float y=max(.004,pow(1.-io(t/.62),1.6)),x=max(.003,1.-io((t-.58)/.42));vec2 v=c/vec2(x,y);float e=step(abs(v.x),.5)*step(abs(v.y),.5);
float s=.012*t/max(y,.08)*.3;vec3 k=f>.5?vec3(a(v+.5+vec2(s,0)).r,a(v+.5).g,a(v+.5-vec2(s,0)).b):vec3(b(v+.5+vec2(s,0)).r,b(v+.5).g,b(v+.5-vec2(s,0)).b);
k=mix(k,vec3(.85,.95,1.),io(t*1.25)*.85);k*=1.-.28*smoothstep(0.,.2,t)*step(.5,fract(u.y*R.y/4.));float gl=exp(-max(0.,abs(c.y)-y*.5)*34.)*exp(-max(0.,abs(c.x)-x*.5)*12.);return k*e*(1.+t*.5)+vec3(.45,.65,1.)*gl*t*t*.6*(1.-e);}`},
{k:'print',g:'dig',n:'Растр',d:'Кадр печатается точками, краски ложатся под своими углами, как в офсете.',t:1,c:`
float ch(vec2 u,float an,float p,int i){vec2 w=vec2(R.x/R.y,1);float z=R.x>R.y?34.:26.;mat2 m=ro(an);vec2 x=m*(u*w)*z,c=floor(x)+.5;vec2 cu=(transpose(m)*c)/z/w;float t=sq(p*2.1-(cu.x+1.-cu.y)*.55);float r=ou(t)*.78,d=length(x-c);
float q=smoothstep(r+.05,r-.05,d)*step(.001,t);vec3 B_=mix(textureLod(B,cu,4.).rgb,b(u),io(t*1.6-.6));return mix(a(u)[i],B_[i],q);}
vec3 fx(vec2 u,float p){return vec3(ch(u,.26,p,0),ch(u,1.31,p*.97,1),ch(u,.785,p*1.03,2));}`},
// ── Появление и исчезание: p=1 объект стоит, исчезание то же назад
{k:'i_dust',g:'inn',n:'Сборка из пыли',d:'Частицы слетаются и собирают объект. Назад: рассыпается.',t:1.1,p:.55,c:`
vec3 fx(vec2 u,float p){float T=(1.-p)*1.5-.02;vec4 c=vec4(0);float z=210.;vec2 w=vec2(R.x/R.y,1);
for(float i=0.;i<30.;i++){float t=(i+K2)/30.*.8;vec2 v=u-vec2(.34,.22)*t*(.5+t)-.2*t*(vec2(ns(u*8.+t*2.),ns(u*8.+9.-t*2.))-.5);vec2 id=floor(v*w*z);float l=T-(v.x*.45+fb(v*w*4.)*.35)-h1(id)*.1;
if(abs(l-t)<.8/30.&&h1(id+3.)>t*1.2){vec4 k=o(v);if(k.a>.1){c=k*(1.-t);break;}}}
if((u.x*.45+fb(u*w*4.)*.35)+h1(floor(u*w*z))*.1>T)c=o(u);return on(u,c);}`},
{k:'i_neon',g:'inn',n:'Неоновый контур',d:'Сначала загорается обводка, потом вспыхивает заливка.',t:1,p:.5,c:`
vec3 fx(vec2 u,float p){vec2 x=vec2(R.y/R.x,1);float e=0.,gl=0.;float m=o(u).a;for(float i=0.;i<16.;i++){float t=i*PI/8.;vec2 d=vec2(cos(t),sin(t))*x;e=max(e,abs(o(u+d*.005).a-m));gl+=abs(ol(u+d*.022,3.).a-ol(u+d*.011,3.).a);}
float w=smoothstep(0.,.06,p*1.9-u.x-.12*fb(u*9.)),f=io((p-.62)/.3),fl=p<.62?.75+.25*step(.3,h1(vec2(floor(p*40.),2.))):1.;vec3 n=vec3(.35,.85,1.);vec3 c=on(u,o(u)*f);return c+(n*e*1.1+e*.5+n*gl*.13)*w*fl*(1.-io((p-.72)/.28))+m*.8*exp(-pow((p-.68)*14.,2.))*n;}`},
{k:'i_holo',g:'inn',n:'Голограмма',d:'Строчная развёртка, срывы, голубой луч проектора, потом живой цвет.',t:1,p:.5,c:`
vec3 fx(vec2 u,float p){float q=1.-io((p-.55)/.45),r=floor(u.y*36.),j=(h1(vec2(r,floor(p*22.)))-.5)*.16*q*step(.62,h1(vec2(r,floor(p*15.)+4.)));vec2 v=u+vec2(j,0);float s=.008*q;vec4 c=vec4(o(v+vec2(s,0)).r,o(v).g,o(v-vec2(s,0)).b,max(o(v+vec2(s,0)).a,o(v-vec2(s,0)).a));
float up=smoothstep(0.,.03,p*2.1-u.y),ln=.55+.45*sin(u.y*R.y*1.1);vec3 h=vec3(.3,.85,1.)*(.35+lu(c.rgb));c.rgb=mix(c.rgb,h*c.a*mix(1.,ln,.75),q);c*=up*mix(1.,.72+.28*h1(vec2(floor(p*30.),1.)),q);
return on(u,c)+vec3(.3,.85,1.)*exp(-abs(u.y-p*2.1)*60.)*.7*step(p*2.1,1.05)*smoothstep(.55,.1,abs(u.x-.5));}`},
{k:'i_scan',g:'inn',n:'Луч-сканер',d:'Полоса света проходит по объекту, перед ней бежит сетка.',t:.9,p:.5,c:`
vec3 fx(vec2 u,float p){float x=mix(-.15,1.25,io(p)),d=u.x-x;vec4 k=o(u);vec2 gq=abs(fract(u*vec2(R.x/R.y,1)*34.)-.5);float gr=smoothstep(.4,.47,max(gq.x,gq.y));float ah=smoothstep(.24,0.,d)*step(0.,d);vec4 c=k*step(d,0.);vec3 r=on(u,c);r+=vec3(1.,.72,.38)*k.a*gr*ah;
float soft=ol(u,4.).a;r+=vec3(1.,.8,.5)*exp(-abs(d)*70.)*(.12+1.*soft)+vec3(1.,.5,.2)*exp(-abs(d)*12.)*soft*.5;return r;}`},
{k:'i_goo',g:'inn',n:'Из капли',d:'Капли стягиваются и слипаются в чёткую форму.',t:.9,p:.48,c:`
vec3 fx(vec2 u,float p){float k=1.-ou(p*1.05);vec2 x=vec2(R.y/R.x,1);vec2 n=vec2(ns(u/x*6.+3.),ns(u/x*6.+40.))-.5;vec2 v=.5+(u-.5)*(1.+k*.25)+n*k*.55;vec4 s=vec4(0);for(float i=0.;i<40.;i++){float t=i*2.39996,l=sqrt((i+.5)/40.)*.075*k;s+=ol(v+vec2(cos(t),sin(t))*x*l,1.+k*2.);}s/=40.;
float q=smoothstep(.0,.12,k),A_=mix(o(v).a,smoothstep(.24,.3,s.a),q);vec3 c=mix(o(v).rgb/max(o(v).a,.01),s.rgb/max(s.a,.01),q);A_*=smoothstep(0.,.12,p);return on(u,vec4(c*A_,A_));}`},
{k:'i_jelly',g:'inn',n:'Желе',d:'Влетает снизу и колышется: верх догоняет низ.',t:1.1,s:.03,m:6,p:.3,c:`
float jl(float t){t=max(t,0.);return 1.-exp(-6.5*t)*cos(t*17.);}
vec3 fx(vec2 u,float p){float y=u.y,t=p*1.15-abs(u.x-.5)*.16;float s=jl(t),e=1.-io((p-.8)/.2);s=mix(1.,s,e);vec2 v=u;v.y+=(1.-s)*.95;float w=(jl(p*1.15-.08)-jl(p*1.15))*e;v.x=.5+(v.x-.5)*(1.-w*.9);v.y=.5+(v.y-.5)*(1.+w*.6);return on(u,o(v));}`},
{k:'i_trail',g:'inn',n:'Шлейф',d:'Влетает с хвостом из цветных копий, они догоняют и складываются.',t:.9,s:.03,m:3,p:.34,c:`
vec3 fx(vec2 u,float p){vec3 r=g(u);for(float i=8.;i>=0.;i--){float t=ou((p*1.4-i*.045));vec2 v=u+vec2((1.-t)*1.15,(1.-t)*-.12);v=.5+(v-.5)*(1.+(1.-t)*.25);vec4 k=o(v);vec3 h=.55+.45*cos(6.28*(i/9.+vec3(.0,.33,.67)));float f=i==0.?1.:.5*(1.-i/9.);vec3 c=i==0.?k.rgb:h*k.a;r=r*(1.-k.a*f)+c*f;}return r;}`},
{k:'i_focus',g:'inn',n:'Наводка на резкость',d:'Из мягкого боке с радужной каймой в чёткую картинку.',t:.9,p:.4,c:`
vec4 bl(vec2 v,float r){vec4 s=vec4(0);for(float i=0.;i<40.;i++){float t=(i+K2)*2.39996,l=sqrt((i+.5)/40.)*r;s+=ol(v+vec2(cos(t)*R.y/R.x,sin(t))*l,r*22.);}return s/40.;}
vec3 fx(vec2 u,float p){float k=1.-ou(p);vec2 c=u-.5;float r=.12*k,z=1.-.28*k;vec4 x=bl(.5+c*z*(1.-k*.07),r),y=bl(.5+c*z,r),w=bl(.5+c*z*(1.+k*.07),r);vec4 s=vec4(x.r,y.g,w.b,(x.a+y.a+w.a)/3.);return on(u,s*smoothstep(0.,.35,p));}`},
{k:'i_fold',g:'inn',n:'Гармошка',d:'Раскрывается складками, как буклет, каждая грань со своей тенью.',t:.9,s:.02,m:4,p:.5,c:`
vec3 fx(vec2 u,float p){float t=(1.-ou(p))*1.45,cs=cos(t),sn=sin(t),n=8.;vec2 v=u-.5;v.x/=max(cs,.02);float f=(v.x+.5)*n,l=fract(f),pr=mod(floor(f),2.);float z=pr<.5?l:1.-l;v.y*=1.+(z-.5)*sn*.34;vec4 k=o(v+.5);k.rgb*=1.-sn*(pr<.5?.62:.12);k.rgb+=k.a*sn*.25*exp(-min(l,1.-l)*18.)*(1.-pr);return on(u,k*smoothstep(0.,.1,p));}`},
{k:'i_slice',g:'inn',n:'Диагональный срез',d:'Ломтики съезжаются по диагонали один за другим.',t:.9,s:.04,m:8,p:.38,c:`
vec3 fx(vec2 u,float p){vec2 w=vec2(R.x/R.y,1),c=(u-.5)*w,d=normalize(vec2(.5,1)),n=vec2(d.y,-d.x);float i=floor(dot(c,n)/.14),t=1.-ou(p*1.7-(i+7.)*.048);float s=mod(i,2.)<.5?1.:-1.;c+=d*t*s*1.25;vec4 k=o(c/w+.5);return on(u,k);}`},
{k:'i_cloth',g:'inn',n:'Ткань',d:'Вздувается, как флаг на ветру, и расправляется.',t:1.2,p:.42,c:`
vec3 fx(vec2 u,float p){float k=1.-io(p*1.05);float f=u.x*13.+u.y*5.-p*15.,w=sin(f)+.4*sin(f*1.9+2.);vec2 v=u+vec2(cos(f)*.022,w*.065)*k;v.x+=k*k*.55*(1.-u.x)*.6;v=.5+(v-.5)*(1.+k*.3);vec4 c=o(v);float s=cos(f)+.7*cos(f*1.9+2.);c.rgb*=1.+s*k*.55;c.rgb+=c.a*pow(max(0.,s*.55),3.)*k*.5;return on(u,c*smoothstep(0.,.25,p));}`},
{k:'i_bleed',g:'inn',n:'Проступает тушью',d:'Впитывается в кадр пятнами, края живые и мокрые.',t:1.1,p:.5,c:`
vec3 fx(vec2 u,float p){vec2 w=vec2(R.x/R.y,1);float n=fb(u*w*6.)*.75+fb(u*w*22.)*.25;float f=p*1.35-.12-n;float k=1.-sq(p*1.1);vec2 v=u+(vec2(fb(u*w*15.),fb(u*w*15.+30.))-.5)*.05*k;vec4 c=ol(v,k*2.5);float q=smoothstep(-.02,.1,f);float e=exp(-pow(f-.03,2.)*300.)*c.a*k;c*=q;c.rgb*=1.-e*.6;return on(u,c);}`},
]
