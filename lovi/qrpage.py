"""Страница QR-генератора. Значки: Lucide (ISC), Tabler (MIT), Simple Icons (CC0)."""

PAGE = r"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>QR</title>
<style>/*HEAD*/


*{box-sizing:border-box;margin:0;padding:0}body{background:var(--bg);color:var(--tx);font:13px Onest,system-ui,sans-serif;padding:0;overflow:hidden;user-select:none}
button,input,textarea,select{font:inherit;color:inherit}button{cursor:pointer;border:0;background:var(--c2);border-radius:12px;transition:background .2s,transform .2s,color .2s}button:hover{background:color-mix(in srgb,var(--ac) 18%,var(--c2))}button:active{transform:scale(.96)}
input[type=text],textarea{width:100%;background:var(--bg);border:1px solid var(--line);border-radius:12px;padding:10px 12px;outline:0;resize:none}input:focus,textarea:focus{border-color:var(--ac)}
input[type=range]{width:100%;accent-color:var(--ac)}

header{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;padding:14px 22px;height:66px}header b{font:700 17px Geologica,sans-serif}header em{font:700 10px Geologica;font-style:normal;background:var(--ac);color:var(--bg);border-radius:99px;padding:3px 8px;margin-left:8px;vertical-align:2px}.dots{justify-self:end;display:flex;gap:10px}.dots i{width:19px;height:19px;border-radius:50%;background:var(--c2)}.dots i:last-child{background:var(--ac)}
.seg{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:3px;background:var(--bg);border-radius:14px;padding:3px}.seg button{background:none;border-radius:11px;padding:7px 8px;color:var(--mu);white-space:nowrap}.seg button.on{background:var(--tx);color:var(--bg);font-weight:600}header .seg{background:var(--card);width:300px}
#body{flex:1;min-height:0;padding:0 18px 18px;display:grid;grid-template-columns:272px 1fr 328px;gap:14px}
.box{background:var(--card);border-radius:22px;padding:16px;min-height:0;overflow:auto;scrollbar-width:none;display:flex;flex-direction:column;gap:9px}
h4{font-size:10.5px;color:var(--mu);text-transform:uppercase;letter-spacing:.1em;margin-top:7px}h4:first-child{margin-top:0}
.g{display:grid;gap:6px}.g3{grid-template-columns:repeat(3,1fr)}.g4{grid-template-columns:repeat(4,1fr)}.g6{grid-template-columns:repeat(6,1fr)}
.tile{height:58px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;font-size:11px;border:1.5px solid transparent}.tile.on{border-color:var(--ac);background:color-mix(in srgb,var(--ac) 16%,var(--card));color:var(--tx)}.tile svg{width:24px;height:24px}
.type{height:62px}.type span{font-size:17px;line-height:20px;color:var(--ac)}
.pre{height:44px;padding:5px}.pre svg{width:100%;height:100%;border-radius:6px}
label.f{display:flex;flex-direction:column;gap:4px;color:var(--mu);font-size:11.5px}label.f input,label.f textarea{color:var(--tx);font-size:13px}
.sw{display:flex;align-items:center;gap:8px;background:var(--c2);border-radius:12px;padding:6px 9px;cursor:pointer;font-size:12px}.sw input{width:26px;height:26px;border:0;background:none;padding:0}
#mid{display:flex;flex-direction:column;align-items:center;min-height:0;position:relative;border-radius:22px;background:radial-gradient(var(--line) 1px,#0000 1.3px) 0 0/20px 20px}
#stage{flex:1;display:flex;align-items:center;justify-content:center;width:100%;min-height:0}#paper{width:360px;height:430px;display:flex;align-items:center;justify-content:center}#paper svg{max-width:100%;max-height:100%;filter:drop-shadow(0 18px 40px #0003);border-radius:14px}#paper.tr svg{background:repeating-conic-gradient(#ddd 0 25%,#fff 0 50%) 0 0/20px 20px}
.chips{display:flex;gap:8px;margin-bottom:12px}.chip{display:flex;align-items:center;gap:7px;border-radius:99px;padding:6px 12px;font-size:12px;background:var(--card);color:var(--mu)}.chip i{width:7px;height:7px;border-radius:50%;background:#7ddc8a}
#pop{position:absolute;bottom:100px;width:290px;background:var(--c2);border-radius:18px;padding:14px;box-shadow:0 20px 50px #0004;display:none;z-index:2;animation:up .25s}@keyframes up{from{opacity:0;transform:translateY(8px)}}
.line{display:flex;justify-content:space-between;padding:4px 0;font-size:12px}.mu{color:var(--mu);font-size:11.5px;line-height:1.45}
.exp{display:flex;gap:8px;width:100%;background:var(--card);border-radius:18px;padding:8px}.exp .main{flex:1;background:var(--ac);color:var(--on);font-weight:600;height:40px}.exp>button{width:84px}.exp .seg{width:150px}
.wide{grid-column:1/-1;display:grid;grid-template-columns:420px 1fr;gap:14px;min-height:0}
#drop{border:1.5px dashed var(--line);border-radius:18px;height:240px;display:flex;align-items:center;justify-content:center;cursor:pointer;flex:none}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;align-content:start}.cards button{padding:8px;display:flex;flex-direction:column;gap:5px;align-items:center;font-size:11px}.cards svg{width:100%;height:130px}
.btn{padding:11px;flex:none}
.g.mini{gap:4px;grid-template-columns:repeat(8,1fr)}.mini .tile{height:33px;border-radius:9px;padding:0}.mini .tile svg{width:19px;height:19px}
.narrow{margin:6px 0}
.mini .tile{position:relative}.mini .risk:after{content:'';position:absolute;top:5px;right:5px;width:5px;height:5px;border-radius:50%;background:#e2a416}
.chips{margin-bottom:8px}#pop{bottom:158px}#paper{height:400px}
.exp{align-items:flex-end}.exp .main{height:40px}.exp>button{height:40px;flex:none}.pxs{width:176px;display:flex;flex-direction:column;gap:5px;text-align:center}.pxs span{font-size:10.5px;color:var(--mu)}.pxs .seg{width:100%;height:40px}.pxs .seg button{padding:4px 2px}#paper{height:388px}
#stage{flex-direction:column;gap:10px}#paper{height:auto;max-height:400px}#paper svg{height:360px}#pop{bottom:112px}#paper svg{height:352px}
.type{height:66px;padding:0;gap:6px;font-size:10.5px}.type span{display:flex;width:24px;height:24px;line-height:0}.type span svg{width:24px;height:24px;transition:transform .45s cubic-bezier(.3,1.8,.5,1)}.type:hover span svg{transform:translateY(-2px) scale(1.12)}
.type.on .ln *{stroke-dasharray:70;animation:dr .7s ease both}@keyframes dr{from{stroke-dashoffset:70}to{stroke-dashoffset:0}}
#pop{bottom:112px}
#win{width:100vw;height:100vh;display:flex;flex-direction:column}.top{display:flex;justify-content:center;padding:2px 0 12px}.top .seg{background:var(--card);width:300px}
#toast{position:fixed;left:50%;bottom:92px;transform:translate(-50%,10px);background:var(--tx);color:var(--bg);border-radius:99px;padding:9px 18px;opacity:0;pointer-events:none;transition:.3s;white-space:nowrap;z-index:5}#toast.on{opacity:1;transform:translate(-50%,0)}
.exp>button{width:64px}.pxs{width:158px}.type span{color:var(--ac)}.btn.ac{background:var(--ac);color:var(--on);font-weight:600}
.seg button{min-height:40px}#modes button{min-height:44px}.exp .main,.exp>button,.pxs .seg{height:44px}.pxs .seg button{min-height:36px}.top .seg{width:340px}#body{padding:0}.top{padding:0 0 10px}
body{font-weight:500}#win{height:100vh}
button{background:var(--fill)}button:hover{background:var(--c2)}
.top{padding:0 0 12px}.top .seg{width:auto;background:var(--fill);border-radius:99px;padding:4px;border:1px solid var(--line)}
.seg{background:var(--fill);border-radius:99px;display:inline-grid;grid-auto-columns:auto;justify-self:start;align-self:flex-start;max-width:100%}
.seg button,#modes button{min-height:32px;border-radius:99px;padding:0 14px;display:flex;align-items:center;justify-content:center;gap:7px;font-weight:500}
#modes button{min-height:36px}#modes svg{width:17px;height:17px}
.seg button.on{background:none;color:var(--tx);font-weight:500}
.seg{position:relative}.seg button{position:relative;z-index:1;transition:color .22s}.seg .lens{position:absolute;left:0;top:0;border-radius:99px;pointer-events:none;background:var(--glass);box-shadow:0 3px 8px #1d140a1a,inset 0 0 0 1px var(--rim);transition:transform .36s cubic-bezier(.22,.9,.25,1),width .36s cubic-bezier(.22,.9,.25,1)}.seg .lens.set{transition:none}@media(prefers-reduced-motion:reduce){.seg .lens{transition:none}}
.box{border:1px solid var(--line);border-radius:24px;padding:14px 16px;gap:10px}
h4{text-transform:none;letter-spacing:0;font:700 12px Geologica;color:var(--tx);margin-top:4px}
input[type=text],textarea{background:var(--fill);border-color:transparent;border-radius:14px}
.tile{background:var(--fill)}.tile.on{background:var(--card);border-color:var(--ac)}.sw{background:var(--fill)}
.pre{border-radius:12px}.btn{border-radius:99px}.btn.ac{background:var(--ac)}.btn.ac:hover{background:var(--ac);filter:brightness(1.07)}
.hd{display:flex;align-items:center;gap:11px;flex:none}.hd b{font:700 14px Geologica;display:block}.hd span{font-size:11px;color:var(--mu)}
.bd{width:43px;height:43px;position:relative;flex:none}.bd:before{content:'';position:absolute;right:1px;top:1px;width:27px;height:27px;border-radius:50%;background:var(--ac)}
.bd i{position:absolute;left:2px;bottom:2px;width:32px;height:32px;border-radius:10px;background:var(--pane);backdrop-filter:blur(5px);box-shadow:inset 0 0 0 1px var(--rim),0 4px 10px #1d140a1f;display:flex;align-items:center;justify-content:center}.bd svg{width:17px;height:17px}
.types{display:grid;grid-template-columns:repeat(5,40px);gap:6px 12px;justify-content:center}
.types button{width:40px;height:40px;border-radius:50%;display:flex;align-items:center;justify-content:center;color:var(--tx);border:1.5px solid transparent}.types button svg{width:19px;height:19px}
.types button.on{background:var(--ac);color:#fff}
.tabs button{width:46px;padding:0}.tabs svg{width:18px;height:18px}
#mid{background:var(--fill);border:1px solid var(--line);border-radius:24px;padding:12px;gap:8px}
#paper{height:auto}#paper svg{height:330px}
.exp{background:var(--card);border-radius:99px;padding:6px;width:auto;gap:6px;align-items:center;border:1px solid var(--line)}
.exp .main{flex:none;padding:0 22px;height:40px;border-radius:99px;font-weight:600}.exp>button{width:58px;height:40px;border-radius:99px}.exp .main:hover{background:var(--ac);filter:brightness(1.07)}
.pxs{width:auto}.pxs span{display:none}.pxs .seg{height:40px;width:auto;align-self:center;padding:3px}.pxs .seg button{min-height:34px;padding:0 9px;font-size:11.5px}
.chips{margin:0}.chip{border:1px solid var(--line)}
#pop{bottom:120px;background:var(--card);border:1px solid var(--line);z-index:6}
.sl{display:flex;align-items:center;gap:10px;flex:none;height:38px;font-size:12px}.sl span{width:78px;color:var(--mu)}.sl b{width:46px;text-align:right;font-weight:600}
.sl .tr{flex:1;height:8px;border-radius:9px;background:var(--c2);position:relative;cursor:pointer;touch-action:none}.sl .tr i{position:absolute;left:0;top:0;height:8px;border-radius:9px;background:var(--ac)}
.sl .tr u{position:absolute;top:-8px;width:34px;height:24px;margin-left:-17px;border-radius:99px;background:var(--knob);box-shadow:inset 0 0 0 1px var(--rim),0 3px 9px #1d140a33}
#paper{position:relative}#paper svg{filter:none;display:block;border-radius:0;width:auto}.sheet{will-change:transform,opacity;contain:layout paint style;border-radius:var(--r)}#paper.solid .sheet{contain:layout style;box-shadow:0 16px 38px #0000002e}
.reveal{animation:rv .42s cubic-bezier(.2,.9,.25,1)}.gone{position:absolute;pointer-events:none;animation:gn .22s ease forwards}@keyframes rv{from{opacity:0;transform:scale(.93)}}@keyframes gn{to{opacity:0;transform:scale(1.04)}}@media(prefers-reduced-motion:reduce){.reveal,.gone{animation-duration:.01s}}
#cards,.cards button{border-radius:16px}#drop{background:var(--fill);border-radius:20px}

.exp .main{white-space:nowrap;min-width:140px;padding:0 16px;display:inline-flex;align-items:center;justify-content:center;gap:8px}.exp .main svg{width:18px;height:18px;flex:none}
.types{grid-template-columns:repeat(5,38px);gap:8px 10px}.types button{width:38px;height:38px}
.foot{display:flex;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:99px;padding:3px;flex:none}
.foot button{background:none;border-radius:99px;height:30px;padding:0 13px;display:flex;align-items:center;gap:8px;font-size:12px;color:var(--mu)}.foot button:hover{background:var(--fill)}
.foot hr{width:1px;height:16px;border:0;background:var(--line)}
#bar i{width:14px;height:14px;border-radius:50%;background:conic-gradient(var(--hue) calc(var(--p)*1%),var(--c2) 0);-webkit-mask:radial-gradient(circle,#0000 3.8px,#000 4.4px);transition:--p .6s}
#bar b{color:var(--tx);font-weight:600}
@property --p{syntax:'<number>';inherits:true;initial-value:0}
.src{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;flex:none}.src button{height:86px;border-radius:18px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;font-weight:600;font-size:12px}.src svg{width:24px;height:24px;color:var(--ac)}
.hit{background:var(--fill);border-radius:20px;padding:14px 16px;display:flex;flex-direction:column;gap:10px;flex:none;animation:up .25s}.hit .hd b{font-size:15px}.hit p{word-break:break-all;user-select:text;line-height:1.45}.hit p span{color:var(--mu);font-size:11.5px;display:block}
.acts{display:flex;gap:6px;flex-wrap:wrap}.acts button{height:36px;border-radius:99px;padding:0 14px;display:flex;align-items:center;gap:8px;background:var(--card);font-weight:600;font-size:12px}.acts button.ac{background:var(--ac);color:var(--on)}.acts svg{width:16px;height:16px}
.none{margin:auto;text-align:center;color:var(--mu);display:flex;flex-direction:column;align-items:center;gap:12px;max-width:280px;line-height:1.5}.none svg{width:40px;height:40px}
</style>
<style id="theme">/*THEME*/</style>
<div id="win"><div class="top"><div class="seg" id="modes"></div></div><div id="body"></div></div><div id="toast"></div>
<script id="libs">/*LIBS*/</script>
<script>
const $=s=>document.querySelector(s),E=(t,c,h)=>{const e=document.createElement(t);if(c)e.className=c;if(h!=null)e.innerHTML=h;return e};
qrcode.stringToBytes=qrcode.stringToBytesFuncs['UTF-8'];
let app=null;const bridge=new Promise(ok=>window.qt?new QWebChannel(qt.webChannelTransport,c=>ok(app=c.objects.app)):ok(null));
const V=n=>getComputedStyle(document.documentElement).getPropertyValue('--'+n).trim();
let toastT;function toast(t){const e=$('#toast');e.textContent=t;e.className='on';clearTimeout(toastT);toastT=setTimeout(()=>e.className='',2600)}
const X=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const S={batch:'mia-01;https://example.com/1\nmia-02;https://example.com/2',mode:0,tab:0,type:0,vals:{},dot:'liquid',ring:'soft',pupil:'soft',c1:'#161412',c2:'#c93d1f',fill:'solid',angle:45,ring_c:'#161412',pup_c:'#161412',bg:'#f4efe9',transp:false,logo:null,ltext:'',lsize:20,lback:'round',frame:'none',cap:'НАВЕДИ КАМЕРУ',fc:'#161412',corner:40,m:2,ec:'H',dsize:92,png:2048,dist:3};
const esc=s=>(s||'').replace(/([\\;,:"])/g,'\\$1'),card=s=>(s||'').replace(/([\\;,])/g,'\\$1'),num=s=>s.trim().replace(',','.');
const T=[['↗','Ссылка',['Адрес'],['https://lovi.voob.kz'],v=>v[0]],['¶','Текст',['Текст'],['Привет от LOVI'],v=>v[0]],['≋','Wi-Fi',['Имя сети','Пароль'],['',''],v=>v[1]?`WIFI:T:WPA;S:${esc(v[0])};P:${esc(v[1])};;`:`WIFI:T:nopass;S:${esc(v[0])};;`],['✆','WhatsApp',['Номер','Первое сообщение'],['77000000000','Здравствуйте!'],v=>`https://wa.me/${v[0].replace(/\D/g,'')}`+(v[1]?`?text=${encodeURIComponent(v[1])}`:'')],['➤','Telegram',['Имя пользователя или канала'],['voobkz'],v=>'https://t.me/'+v[0].trim().replace(/^(https?:\/\/)?(t\.me|telegram\.me)\//i,'').replace(/^@/,'')],['☎','Телефон',['Номер'],['+77000000000'],v=>'tel:'+v[0].replace(/[^\d+*#]/g,'')],['☺','Визитка',['Имя и фамилия','Телефон','Почта'],['Имя Фамилия','+77000000000','mail@example.com'],v=>`BEGIN:VCARD\nVERSION:3.0\nN:${card(v[0])}\nFN:${card(v[0])}${v[1]?'\nTEL:'+v[1]:''}${v[2]?'\nEMAIL:'+v[2]:''}\nEND:VCARD`],['◎','Карта',['Широта','Долгота'],['52.2873','76.9674'],v=>`geo:${num(v[0])},${num(v[1])}`],['✉','Письмо',['Кому','Тема'],['mail@example.com','Заявка'],v=>`mailto:${v[0].trim()}`+(v[1]?`?subject=${encodeURIComponent(v[1])}`:'')]];
const TI=["<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M9 17H7A5 5 0 0 1 7 7h2\" />  <path d=\"M15 7h2a5 5 0 1 1 0 10h-2\" />  <line x1=\"8\" x2=\"16\" y1=\"12\" y2=\"12\" /></svg>", "<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M12 4v16\" />  <path d=\"M4 7V5a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v2\" />  <path d=\"M9 20h6\" /></svg>", "<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M12 20h.01\" />  <path d=\"M2 8.82a15 15 0 0 1 20 0\" />  <path d=\"M5 12.859a10 10 0 0 1 14 0\" />  <path d=\"M8.5 16.429a5 5 0 0 1 7 0\" /></svg>", "<svg viewBox=\"0 0 24 24\" fill=\"currentColor\"><path d=\"M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z\"/></svg>", "<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path stroke=\"none\" d=\"M0 0h24v24H0z\" fill=\"none\" />  <path d=\"M15 10l-4 4l6 6l4 -16l-18 7l4 2l2 6l3 -4\" /></svg>", "<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M13.832 16.568a1 1 0 0 0 1.213-.303l.355-.465A2 2 0 0 1 17 15h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2A18 18 0 0 1 2 4a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v3a2 2 0 0 1-.8 1.6l-.468.351a1 1 0 0 0-.292 1.233 14 14 0 0 0 6.392 6.384\" /></svg>", "<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M16 2v2\" />  <path d=\"M17.915 21a6 6 0 1 0-12 0\" />  <path d=\"M8 2v2\" />  <circle cx=\"12\" cy=\"11\" r=\"4\" />  <rect x=\"3\" y=\"3\" width=\"18\" height=\"18\" rx=\"2\" /></svg>", "<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0\" />  <circle cx=\"12\" cy=\"10\" r=\"3\" /></svg>", "<svg class=\"ln\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"m22 7-8.991 5.727a2 2 0 0 1-2.009 0L2 7\" />  <rect x=\"2\" y=\"4\" width=\"20\" height=\"16\" rx=\"2\" /></svg>"];
const vals=()=>S.vals[S.type]??=[...T[S.type][3]],data=()=>T[S.type][4](vals()),blank=()=>!vals()[0].trim()||(S.type==7&&!vals()[1].trim());
function P(x,y,w,h,r){const[a,b,c,d]=Array.isArray(r)?r:[r,r,r,r];return`M${x+a} ${y}H${x+w-b}Q${x+w} ${y} ${x+w} ${y+b}V${y+h-c}Q${x+w} ${y+h} ${x+w-c} ${y+h}H${x+d}Q${x} ${y+h} ${x} ${y+h-d}V${y+a}Q${x} ${y} ${x+a} ${y}Z`}
const C=(cx,cy,r)=>`M${cx-r} ${cy}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0Z`;
const poly=a=>'M'+a.map(p=>p.join(' ')).join('L')+'Z';
const star=(n,r1,r2,turn=-90)=>poly([...Array(n*2)].map((_,i)=>{const a=(turn+i*180/n)*Math.PI/180,r=i%2?r2:r1;return[+(50+r*Math.cos(a)).toFixed(2),+(50+r*Math.sin(a)).toFixed(2)]}));
const dotc=(x,y,r)=>`M${x-r} ${y}a${r} ${r} 0 1 1 ${2*r} 0a${r} ${r} 0 1 1 ${-2*r} 0Z`;
const FX={heart:'M50 94C20 72 2 54 2 32C2 15 14 6 27 6C37 6 46 12 50 22C54 12 63 6 73 6C86 6 98 15 98 32C98 54 80 72 50 94Z',
star:star(5,60,36),spark:'M50 -4Q68 32 104 50Q68 68 50 104Q32 68 -4 50Q32 32 50 -4Z',plus:poly([[28,0],[72,0],[72,28],[100,28],[100,72],[72,72],[72,100],[28,100],[28,72],[0,72],[0,28],[28,28]]),
clover:dotc(50,27,27)+dotc(73,50,27)+dotc(50,73,27)+dotc(27,50,27),petals:dotc(29,29,29)+dotc(71,29,29)+dotc(71,71,29)+dotc(29,71,29)+'M29 29H71V71H29Z',
xcross:poly([[0,0],[32,0],[50,18],[68,0],[100,0],[100,32],[82,50],[100,68],[100,100],[68,100],[50,82],[32,100],[0,100],[0,68],[18,50],[0,32]]),
pinch:'M0 0Q50 22 100 0Q78 50 100 100Q50 78 0 100Q22 50 0 0Z',notch:'M22 0H76Q76 24 100 24V78Q100 100 78 100H24Q24 76 0 76V22Q0 0 22 0Z',
hex:poly([[50,0],[94,25],[94,75],[50,100],[6,75],[6,25]]),oct:poly([[29,0],[71,0],[100,29],[100,71],[71,100],[29,100],[0,71],[0,29]]),
gear:star(16,53,44),burst:star(6,56,40,0),tri:poly([[50,0],[100,92],[0,92]]),shield:poly([[10,6],[50,0],[90,6],[100,58],[50,100],[0,58]]),
drops:'M50 0C70 20 94 38 94 60C94 84 74 100 50 100C26 100 6 84 6 60C6 38 30 20 50 0Z',cut:poly([[28,0],[100,0],[100,72],[72,100],[0,100],[0,28]]),
tilt:poly([[10,8],[92,0],[100,100],[0,92]]),spin:'M50 0Q60 28 96 24Q74 50 100 76Q64 66 50 100Q40 72 4 76Q26 50 0 24Q36 34 50 0Z',
quad:'M0 0H44V44H0ZM56 0H100V44H56ZM0 56H44V100H0ZM56 56H100V100H56Z'};
const grid=f=>[0,1,2].flatMap(r=>[0,1,2].map(c=>f(r,c))).join('');
const edge=(n,d)=>{const p=[],side=(f)=>{for(let i=0;i<n;i++){p.push(f(i*100/n,0));p.push(f((i+.5)*100/n,d(i)))}};side((t,o)=>[t,o]);side((t,o)=>[100-o,t]);side((t,o)=>[100-t,100-o]);side((t,o)=>[o,100-t]);return poly(p.map(a=>a.map(v=>+v.toFixed(2))))};
Object.assign(FX,{r3:P(0,0,100,100,[36,36,36,0]),r2:P(0,0,100,100,[40,0,36,0]),r1:P(0,0,100,100,[0,0,0,36]),
dots9:grid((r,c)=>dotc(17+c*33,17+r*33,17.5)),bumps:grid((r,c)=>dotc(17+c*33,17+r*33,17.5))+'M17 17H83V83H17Z',
stamp:edge(9,()=>7),rough:edge(11,i=>[5,2,7,3,6,1,4,8,2,5,3][i]),wave:'M24 0Q60 -4 80 2Q100 6 100 26V76Q100 100 76 100H0Q10 60 3 36Q-2 4 24 0Z',
vbars:[0,34,68].map(x=>P(x,0,32,100,16)).join(''),hbars:[0,34,68].map(y=>P(0,y,100,32,16)).join(''),bigcut:poly([[0,0],[50,0],[100,50],[100,100],[50,100],[0,50]]),
shards:grid((r,c)=>{const x=17+c*33,y=17+r*33,a=((r*3+c)%3-1)*.22,k=Math.cos(a)*15,m=Math.sin(a)*15;return poly([[x-k+m,y-m-k],[x+k+m,y+m-k],[x+k-m,y+m+k],[x-k-m,y-m+k]].map(p=>p.map(v=>+v.toFixed(2))))})+'M30 30H70V70H30Z'});
const NEW=[['r3','Три угла'],['r2','Два угла'],['r1','Один угол'],['dots9','Девять точек'],['bumps','Пузыри'],['stamp','Марка'],['rough','Рваный край'],['wave','Волна'],['vbars','Три столбика'],['hbars','Три строки'],['bigcut','Большой срез'],['shards','Осколки']];
function fx(k,x,y,w){const f=w/100;let i=0;return FX[k].replace(/([MLHVCQaZ])([^MLHVCQaZ]*)/g,(_,c,a)=>{const n=a.trim().split(/[ ,]+/).filter(Boolean).map(Number);
if(c=='a')return'a'+[n[0]*f,n[1]*f,n[2],n[3],n[4],n[5]*f,n[6]*f].join(' ');if(c=='H')return'H'+(x+n[0]*f);if(c=='V')return'V'+(y+n[0]*f);return c+n.map((v,j)=>+((j%2?y:x)+v*f).toFixed(2)).join(' ')})}
function shape(kind,x,y,w){if(FX[kind])return fx(kind,x,y,w);if(kind=='circle')return C(x+w/2,y+w/2,w/2);if(kind=='diamond')return`M${x+w/2} ${y-w*.08}L${x+w*1.08} ${y+w/2}L${x+w/2} ${y+w*1.08}L${x-w*.08} ${y+w/2}Z`;
return P(x,y,w,w,kind=='soft'?w*.28:kind=='leaf'?[w*.45,0,w*.45,0]:kind=='drop'?[w*.45,w*.45,0,w*.45]:0)}
function module_(k,x,y,u,r,d){if(FX[k]){const g=['star','spark','tri','pinch','spin'].includes(k)?1.22:['heart','plus','xcross','drops'].includes(k)?1.12:k=='quad'?1.04:1.02;return fx(k,x+u*(1-g)/2,y+u*(1-g)/2,u*g)}if(k=='circle')return C(x+u/2,y+u/2,u*.5);if(k=='soft')return P(x,y,u,u,u*.34);if(k=='vert')return P(x+u*.1,y,u*.8,u,[r(-1,0)?0:u*.4,r(-1,0)?0:u*.4,r(1,0)?0:u*.4,r(1,0)?0:u*.4]);
if(k=='horz')return P(x,y+u*.1,u,u*.8,[r(0,-1)?0:u*.4,r(0,1)?0:u*.4,r(0,1)?0:u*.4,r(0,-1)?0:u*.4]);
if(k=='liquid'){const t=r(-1,0),b=r(1,0),l=r(0,-1),g=r(0,1),h=u*.5;return P(x,y,u,u,[t||l?0:h,t||g?0:h,b||g?0:h,b||l?0:h])}
if(k=='diamond')return shape('diamond',x,y,u);if(k=='mosaic')return P(x+u*.08,y+u*.08,u*.84,u*.84,u*.12);return P(x,y,u+.5,u+.5,0)}
/* один SVG: предпросмотр, экспорт и проверка берут одно и то же */
const kept=(size,make)=>{const m=new Map;return(k,...a)=>{let v=m.get(k);if(v===undefined){v=make(...a);m.set(k,v);if(m.size>size)m.delete(m.keys().next().value)}return v}};
const matrix=kept(40,(text,ec)=>{const q=qrcode(0,ec);q.addData(text);q.make();const n=q.getModuleCount(),dark=new Uint8Array(n*n);for(let r=0;r<n;r++)for(let c=0;c<n;c++)dark[r*n+c]=q.isDark(r,c);return{n,dark}});
const dotsOf=kept(60,make=>make());
function build(text,o=S){const q=matrix(o.ec+text,text,o.ec),n=q.n,u=1000/(n+o.m*2),z=o.m*u;
const eye=(r,c)=>(r<7&&c<7)||(r<7&&c>=n-7)||(r>=n-7&&c<7),has=o.logo||o.ltext,hole=has?n*o.lsize/200+.4:0,free=(r,c)=>hole&&Math.abs(r+.5-n/2)<hole&&Math.abs(c+.5-n/2)<hole;
const on=(r,c)=>r>=0&&c>=0&&r<n&&c<n&&q.dark[r*n+c]&&!eye(r,c)&&!free(r,c);
const d=dotsOf([o.ec,o.dot,o.m,hole,text].join('|'),()=>{const p=[];for(let r=0;r<n;r++)for(let c=0;c<n;c++)if(on(r,c))p.push(module_(o.dot,z+c*u,z+r*u,u,(a,b)=>on(r+a,c+b),o.dsize).replace(/\d+\.\d{3,}/g,v=>(+v).toFixed(2)));return p.join('')});
let rings='',pups='';for(const[r,c]of[[0,0],[0,n-7],[n-7,0]]){const x=z+c*u,y=z+r*u;rings+=shape(o.ring,x,y,7*u)+shape(o.ring,x+u,y+u,5*u);pups+=shape(o.pupil,x+2*u,y+2*u,3*u)}
const a=o.angle*Math.PI/180,dx=Math.cos(a)*500,dy=Math.sin(a)*500,st=`<stop stop-color="${o.c1}"/><stop offset="1" stop-color="${o.c2}"/>`;
const def=o.fill=='linear'?`<linearGradient id="g" gradientUnits="userSpaceOnUse" x1="${500-dx}" y1="${500-dy}" x2="${500+dx}" y2="${500+dy}">${st}</linearGradient>`:o.fill=='radial'?`<radialGradient id="g" gradientUnits="userSpaceOnUse" cx="500" cy="500" r="620">${st}</radialGradient>`:'';
let code=(o.transp?'':`<rect width="1000" height="1000" rx="${o.frame=='none'?o.corner:24}" fill="${o.bg}"/>`)+`<path d="${d}" fill="${def?'url(#g)':o.c1}"/><path d="${rings}" fill="${o.ring_c}" fill-rule="evenodd"/><path d="${pups}" fill="${o.pup_c}"/>`;
if(has){const w=o.lsize*9,p=500-w/2,back=o.lback=='none'?'':`<path d="${shape(o.lback=='round'?'soft':o.lback,p-8,p-8,w+16)}" fill="${o.transp?'#fff':o.bg}"/>`;
code+=back+(o.logo?`<image href="${o.logo}" x="${p+w*.08}" y="${p+w*.08}" width="${w*.84}" height="${w*.84}"/>`:`<text x="500" y="500" text-anchor="middle" dominant-baseline="central" font-family="Arial" font-weight="900" font-size="${w*.8/Math.max(1.3,[...o.ltext].length*.72)}" fill="${o.pup_c}">${X(o.ltext)}</text>`)}
let W=1000,H=1000,out=code;const fit=Math.min(88,1500/Math.max(1,o.cap.length)),txt=(y,f,W0=1000)=>`<text x="${W0/2}" y="${y}" text-anchor="middle" dominant-baseline="central" font-family="Arial" font-weight="800" letter-spacing="3" font-size="${fit}" fill="${f}">${X(o.cap)}</text>`;
if(o.frame=='bottom'){H=1170;out=code+txt(1085,o.fc)}if(o.frame=='top'){H=1170;out=txt(85,o.fc)+`<g transform="translate(0 170)">${code}</g>`}
if(o.frame=='plate'){W=1080;H=1240;out=`<rect width="1080" height="1240" rx="${o.corner+24}" fill="${o.fc}"/><g transform="translate(40 40)">${code}</g>${txt(1140,'#fff',1080)}`}
if(o.frame=='bubble'){H=1220;out=code+`<path d="M470 1050L500 1015L530 1050Z" fill="${o.fc}"/><rect x="60" y="1048" width="880" height="160" rx="80" fill="${o.fc}"/>`+txt(1130,'#fff')}
if(o.frame=='corners'){W=H=1120;let k='';for(const[x,y,sx,sy]of[[12,12,1,1],[1108,12,-1,1],[12,1108,1,-1],[1108,1108,-1,-1]])k+=`<path d="M${x} ${y+170*sy}V${y+40*sy}Q${x} ${y} ${x+40*sx} ${y}H${x+170*sx}" fill="none" stroke="${o.fc}" stroke-width="22" stroke-linecap="round"/>`;out=k+`<g transform="translate(60 60)">${code}</g>`}
return{n,W,H,svg:`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}"><defs>${def}</defs>${out}</svg>`}}
function raster(b,w){return new Promise((ok,no)=>{const im=new Image;im.onload=()=>{const c=document.createElement('canvas');c.width=w;c.height=Math.round(w*b.H/b.W);c.getContext('2d').drawImage(im,0,0,c.width,c.height);ok(c)};im.onerror=no;im.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(b.svg)})}
const lum=h=>{const[r,g,b]=[1,3,5].map(i=>parseInt(h.substr(i,2),16)/255).map(v=>v<=.03928?v/12.92:((v+.055)/1.055)**2.4);return.2126*r+.7152*g+.0722*b};
const contrast=a=>{const l=[lum(a),lum(S.transp?'#ffffff':S.bg)].sort((p,q)=>q-p);return(l[0]+.05)/(l[1]+.05)};
const TESTS=[['Обычный скан',420,.8,0],['Обычный скан',600,1.2,0],['Мелко',180,0,0],['Мелко',125,.3,0],['В расфокусе',360,1.8,0],['В расфокусе',360,2.8,0],['Под углом',420,0,1],['Под углом',260,.8,1],['Тусклый свет',360,.6,2],['Тусклый свет',240,1.2,2]];
/* Проверка и сканер живут в отдельном потоке: jsQR считает сотни миллисекунд, окно в это время не должно стоять */
function brain(){let now=0;const jobs=[];
const look=(c,x,want)=>{const d=x.getImageData(0,0,c.width,c.height),q=self.jsQR(d.data,c.width,c.height);return want==null?(q?q.data:null):!!q&&q.data===want};
const one=({src,tests,text,H,W},i)=>{const[name,sz,blur,mode]=tests[i],h=sz*H/W,c=new OffscreenCanvas(sz+80,Math.ceil(h+60)),x=c.getContext('2d',{willReadFrequently:true});x.fillStyle=mode==2?'#555':'#fff';x.fillRect(0,0,c.width,c.height);x.filter=`blur(${blur}px)`+(mode==2?' brightness(.5) contrast(.7)':'');if(mode==1)x.setTransform(1,.08,-.14,.9,60,0);x.drawImage(src,40,20,sz,h);return[name,look(c,x,text)]};
const step=()=>{const j=jobs[0];if(!j)return;if(j.id!=now){j.src.close();jobs.shift();return setTimeout(step)}
try{j.res.push(one(j,j.res.length))}catch(e){j.res.push([j.tests[j.res.length][0],false])}
if(j.res.length==j.tests.length){postMessage({id:j.id,res:j.res});j.src.close();jobs.shift()}setTimeout(step)};
self.onmessage=({data:m})=>{if(m.scan){let t=null;try{const c=new OffscreenCanvas(m.src.width,m.src.height),x=c.getContext('2d',{willReadFrequently:true});x.drawImage(m.src,0,0);t=look(c,x)}catch(e){}m.src.close();return postMessage({scan:m.scan,text:t})}
now=m.id;if(!m.src)return;jobs.push({...m,res:[]});if(jobs.length==1)step()}}
const waits={};let scans=0;
const mind=new Worker(URL.createObjectURL(new Blob(['var window=self;'+$('#libs').textContent+';self.jsQR=self.jsQR||window.jsQR;('+brain+')()'],{type:'text/javascript'})));
mind.onmessage=({data:m})=>{const k=m.scan?'s'+m.scan:m.id,f=waits[k];delete waits[k];f&&f(m.scan?m.text:m.res)};
async function check(b,text,id){const c=await raster(b,800);if(id!=run)return null;if(app)return new Promise(ok=>{waits[id]=ok;app.check(id,c.toDataURL('image/png'),text)});const src=await createImageBitmap(c);return new Promise(ok=>{waits[id]=ok;mind.postMessage({id,src,tests:TESTS,text,W:b.W,H:b.H},[src])})}
async function scan(c){const src=await createImageBitmap(c),id=++scans;return new Promise(ok=>{waits['s'+id]=ok;mind.postMessage({scan:id,src},[src])})}
let pop=null,timer,run=0,dragging=false,last={n:29,res:[],warn:[]};
const score=()=>{const ok=last.res.filter(r=>r[1]).length,n=last.res.length||1,pen=last.warn.reduce((a,w)=>a+(w=='слабый контраст'?25:w=='фон носителя неизвестен'?5:10),0);return Math.max(0,Math.round(ok/n*100-pen))};
function meter(){const b=$('#bar');if(!b)return;const done=last.res.length,v=done?score():0,lt=V('light')=='1';
b.style.setProperty('--p',v);b.style.setProperty('--hue',v>=70?(lt?'#1c9678':'#7ee0c8'):v>=50?(lt?'#be8014':'#f7c67c'):(lt?'#cd3c28':'#ff8076'));
b.innerHTML.includes('<i')||(b.innerHTML='<i></i><span></span><b></b>');b.children[1].textContent=last.none?'Кода пока нет':!done?'Проверяю':v>=90?'Читается отлично':v>=70?'Читается хорошо':v>=50?'Рискованно':'Читается плохо';b.children[2].textContent=done?v+'%':''}
function chips(){if(!$('#bar'))return;meter();$('#cSz').textContent=`С ${S.dist} м → от ${Math.round(S.dist*10)} см`;
const p=$('#pop');p.style.display=pop?'block':'none';
if(pop=='chk'){const g={};last.res.forEach(([n,ok])=>{g[n]??=[0,0];g[n][0]+=ok;g[n][1]++});p.innerHTML=Object.entries(g).map(([n,[a,t]])=>`<div class="line"><span>${n}</span><b style="color:${a==t?'#7ddc8a':a?'#f0c14b':'#ff6a4a'}">${a} из ${t}</b></div>`).join('')+`<div class="mu">${last.warn.length?'⚠ '+last.warn.join(', ')+'. ':''}Имитация, перед печатью проверь телефоном.</div>`}
if(pop=='sz'){p.innerHTML=`<div class="line"><span>Минимальный код</span><b>от ${Math.round(S.dist*10)} см</b></div>`;const m=E('div','mu'),note=()=>m.textContent=`Модуль ≈ ${(S.dist*100/(last.n+S.m*2)).toFixed(1)} мм. Ориентир «расстояние ÷ 10».`;note();
const holder=E('div','narrow');p.append(holder,m);capsule(holder,'Расстояние',1,50,1,()=>S.dist,v=>{S.dist=v;p.querySelector('b').textContent=`от ${v*10} см`;$('#cSz').textContent=`С ${v} м → от ${v*10} см`;note()},v=>v+' м')}}
let seen='',frame=0;
const TOO='Слишком много данных для одного кода. Сократи текст';
/* то, что пойдёт в файл; null — кода нет, причину показываем */
function ready(){if(blank()){toast('Сначала заполни «'+T[S.type][2][0]+'»');return null}try{return build(data())}catch(e){toast(TOO);return null}}
function update(){remember();if(!frame)frame=requestAnimationFrame(()=>{frame=0;paint()})}
function paint(){const paper=$('#paper');if(!paper)return;const id=++run;clearTimeout(timer);for(const k in waits)if(k[0]!='s')delete waits[k];mind.postMessage({id});
const none=t=>{paper.className='';paper.innerHTML='';paper.append(E('div','mu',t));seen='';last.res=[];last.none=true;chips()};
if(blank())return none('Заполни «'+T[S.type][2][0]+'», и код появится здесь');
let b,text=data();try{b=build(text)}catch(e){return none(TOO)}last.none=false;
const look=JSON.stringify([S.dot,S.ring,S.pupil,S.c1,S.c2,S.fill,S.bg,S.transp,S.frame,S.type]),sheet=E('div','sheet',b.svg),old=paper.firstChild;
paper.className=(S.transp?'tr ':'')+(!S.transp&&'none plate'.includes(S.frame)?'solid':'');sheet.style.setProperty('--r',(S.frame=='plate'?(S.corner+24)/1080:S.corner/1000)*330+'px');
if(look!=seen&&!dragging){sheet.classList.add('reveal');if(old&&old.classList.contains('sheet')){old.className='sheet gone';paper.replaceChildren(old,sheet);old.addEventListener('animationend',()=>old.remove(),{once:true})}else paper.replaceChildren(sheet)}else paper.replaceChildren(sheet);
seen=look;last.n=b.n;timer=setTimeout(async()=>{let res;try{res=await check(b,text,id)}catch(e){return}if(!res||id!=run||!$('#bar'))return;const w=[],cs=[S.c1,S.ring_c,S.pup_c];if(S.fill!='solid')cs.push(S.c2);
if(Math.min(...cs.map(contrast))<3.5)w.push('слабый контраст');if((S.logo||S.ltext)&&S.lsize>26)w.push('крупный логотип');if((S.logo||S.ltext)&&'LM'.includes(S.ec))w.push('для логотипа мала коррекция');if(S.m<2)w.push('узкие поля');if(S.transp)w.push('фон носителя неизвестен');last={n:b.n,res,warn:w};chips()},260)}
const settle=(id,res)=>{const f=waits[id];delete waits[id];f&&f(JSON.parse(res))};
/* всё, что набрано, переживает закрытие окна, смену темы и сбой страницы */
let memo;const remember=()=>{clearTimeout(memo);memo=setTimeout(()=>{if(app){const o={...S,bt:undefined,vals:{...S.vals}};if(o.vals[2])o.vals[2]=[o.vals[2][0],''];if((o.logo||'').length>2e6)o.logo=null;app.remember(JSON.stringify(o))}},700)};
const recall=t=>{try{const o=JSON.parse(t||'{}');for(const k in o)if(k in S&&(S[k]===null||o[k]===null||typeof o[k]==typeof S[k]))S[k]=o[k];if(!T[S.type])S.type=0}catch(e){}};
function setTheme(css){$('#theme').textContent=css;meter()}
const h=(p,t)=>p.append(E('h4','',t));
/* плашка выбора одна и ездит между словами; если ряд нарисовали заново, едет с прежнего места */
const WAS={};function ride(d,key){const on=d.querySelector('button.on');if(!on)return;let l=d.querySelector('.lens');const put=r=>{l.style.width=r[1]+'px';l.style.height=r[2]+'px';l.style.top=r[3]+'px';l.style.transform='translateX('+r[0]+'px)'},go=()=>{const r=[on.offsetLeft,on.offsetWidth,on.offsetHeight,on.offsetTop];if(!r[1])return;
if(!l||!l.isConnected){l=E('i','lens set');d.prepend(l);put(key&&WAS[key]||r);l.offsetWidth;l.classList.remove('set')}put(r);if(key)WAS[key]=r};d.isConnected&&on.offsetWidth?go():requestAnimationFrame(go)}
addEventListener('resize',()=>document.querySelectorAll('.seg').forEach(d=>{const l=d.querySelector('.lens');if(l){l.classList.add('set');ride(d,d.dataset.k);l.offsetWidth;l.classList.remove('set')}}));
function seg(p,list,get,set){const d=E('div','seg');list.forEach(([v,l])=>{const b=E('button',get()===v?'on':'',l);b.onclick=()=>{set(v);d.querySelectorAll('button').forEach(c=>c.className='');b.className='on';ride(d,d.dataset.k);update()};d.append(b)});d.dataset.k=list.map(o=>o[0]).join();p.append(d);ride(d,d.dataset.k);return d}
function tiles(p,key,list,icon,cols){const d=E('div','g g'+cols);list.forEach(([v,l])=>{const b=E('button','tile'+(S[key]===v?' on':''),icon(v)+`<span>${l}</span>`);b.onclick=()=>{S[key]=v;[...d.children].forEach(c=>c.classList.remove('on'));b.classList.add('on');update()};d.append(b)});p.append(d)}
const ico=(d,solid)=>`<svg viewBox="0 0 24 24"><path d="${d}" fill="currentColor" fill-rule="${solid?'nonzero':'evenodd'}"/></svg>`;
const dotIcon=k=>{const g=[[1,1,0],[1,0,0],[1,1,1]],on=(r,c)=>!!(g[r]&&g[r][c]);let d='';g.forEach((row,r)=>row.forEach((v,c)=>{if(v)d+=module_(k,c*8,r*8,8,(a,b)=>on(r+a,c+b))}));return ico(d)};
function swatch(p,key,label){const l=E('label','sw'),i=E('input');i.type='color';i.value=S[key];i.oninput=()=>{dragging=true;S[key]=i.value;update()};i.onchange=()=>dragging=false;l.append(i,label);p.append(l)}
function capsule(p,label,min,max,step,get,set,fmt){const d=E('div','sl',`<span>${label}</span><div class="tr" tabindex="0"><i></i><u></u></div><b></b>`);p.append(d);const t=d.querySelector('.tr');
const draw=()=>{const k=(get()-min)/(max-min)*100+'%';t.firstChild.style.width=k;t.lastChild.style.left=k;d.lastChild.textContent=fmt(get())};
const to=v=>{set(+(Math.round(Math.min(max,Math.max(min,v))/step)*step).toFixed(1));draw()},at=e=>{const r=t.getBoundingClientRect();to(min+(e.clientX-r.left)/r.width*(max-min))},nudge=k=>to(get()+k*Math.max(step,(max-min)/33));
let on=false;t.onpointerdown=e=>{on=dragging=true;t.setPointerCapture(e.pointerId);at(e)};t.onpointermove=e=>on&&at(e);t.onpointerup=t.onpointercancel=()=>on=dragging=false;
d.onwheel=e=>{e.preventDefault();nudge(e.deltaY<0?1:-1)};t.onkeydown=e=>{const k={ArrowLeft:-1,ArrowRight:1}[e.key];if(k){e.preventDefault();nudge(k)}};draw()}
const NAMES={angle:['°',1],lsize:['%',1],corner:['',1],m:[' мод.',1]};
function range(p,key,min,max,label){capsule(p,label.replace(' градиента','').replace(' вокруг кода',''),min,max,1,()=>S[key],v=>{S[key]=v;update()},v=>v+NAMES[key][0])}
function input(p,label,val,fn,area){const l=E('label','f',label),i=E(area?'textarea':'input');if(area)i.rows=area;else i.type='text';i.value=val;i.oninput=()=>fn(i.value);l.append(i);p.append(l);return i}
const PR=[['LOVI',{c1:'#161412',c2:'#c93d1f',fill:'solid',bg:'#f4efe9',ring_c:'#161412',pup_c:'#c93d1f',dot:'liquid',ring:'soft',pupil:'soft'}],['Классика',{c1:'#000000',fill:'solid',bg:'#ffffff',ring_c:'#000000',pup_c:'#000000',dot:'square',ring:'square',pupil:'square'}],['Закат',{c1:'#c2331a',c2:'#5b1a86',fill:'linear',bg:'#fff7f2',ring_c:'#5b1a86',pup_c:'#c2331a',dot:'circle',ring:'circle',pupil:'circle'}],['Лес',{c1:'#14532d',fill:'solid',bg:'#eefbf1',ring_c:'#14532d',pup_c:'#166534',dot:'vert',ring:'leaf',pupil:'leaf'}],['Ночь',{c1:'#f4efe9',c2:'#ffb4a2',fill:'radial',bg:'#161412',ring_c:'#f4efe9',pup_c:'#ff6a4a',dot:'soft',ring:'soft',pupil:'circle'}],['Океан',{c1:'#0c4a6e',c2:'#1d4ed8',fill:'linear',bg:'#f0f9ff',ring_c:'#0c4a6e',pup_c:'#1d4ed8',dot:'horz',ring:'drop',pupil:'drop'}]];
const ic=d=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const I={qr:ic('<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM20 14v.01M20 20h-3v-2M14 20v.01"/>'),
shape:ic('<circle cx="7.5" cy="7.5" r="3.5"/><path d="M14 4h6v6h-6zM4 14h6v6H4z"/><path d="M17 13l4 7h-8z"/>'),
color:ic('<path d="M12 3c3 4 7 7 7 11a7 7 0 0 1-14 0c0-4 4-7 7-11z"/>'),logo:ic('<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="1.6"/><path d="M21 16l-5-5-9 9"/>'),
frame:ic('<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M8 8h8v8H8z"/>'),
stack:ic('<path d="M12 3l9 5-9 5-9-5zM3 13l9 5 9-5"/>'),down:ic('<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>'),clip:ic('<path d="M9 4h6v3H9zM9 5H6v16h12V5h-3"/>'),copy:ic('<path d="M8 8h11v12H8zM5 16V4h11"/>'),open:ic('<path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/>'),
scan:ic('<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M4 12h16"/>')};
const head=(g,t,s)=>E('div','hd',`<div class="bd"><i>${g}</i></div><div><b>${t}</b><span>${s}</span></div>`);
const RISK={dot:['star','spark','xcross','tri','quad'],pupil:['spark','plus','xcross','pinch','spin','dots9','vbars','hbars','shards']};
function right(box){box.innerHTML='';const G=[I.shape,I.color,I.logo,I.frame],N=['Форма','Цвет','Логотип','Рамка'],top=E('div','seg tabs');box.append(head(G[S.tab],N[S.tab],['точки и глаза','заливка и фон','картинка в центре','подпись и поля'][S.tab]));top.style.alignSelf='center';N.forEach((t,i)=>{const b=E('button',S.tab==i?'on':'',G[i]);b.title=t;b.onclick=()=>{S.tab=i;right(box)};top.append(b)});box.append(top);top.dataset.k='tabs';ride(top,'tabs');
h(box,'Готовые стили');const g=E('div','g g6');PR.forEach(([name,v])=>{const mini=PR.mini?.[name]??((PR.mini??={})[name]=build('LOVI',{...S,...v,logo:null,ltext:'',frame:'none',transp:false,ec:'L',m:1,corner:60})),b=E('button','pre',mini.svg.replace(/id="g"/g,`id="g${name}"`).replace(/url\(#g\)/g,`url(#g${name})`));b.title=name;b.onclick=()=>{Object.assign(S,v,{transp:false});right(box);update()};g.append(b)});box.append(g);
if(S.tab==0){const XS=[['heart','Сердце'],['star','Звезда'],['spark','Искра'],['plus','Плюс'],['clover','Клевер'],['petals','Лепестки'],['xcross','Крест'],['pinch','Подушка'],['hex','Шестигранник'],['oct','Восьмигранник'],['gear','Солнце'],['drops','Капелька'],['cut','Срез'],['spin','Вихрь']];
const ic=(p,key,list,fn)=>{tiles(p,key,list,fn,6);const g=p.lastChild;g.classList.add('mini');[...g.children].forEach((b,i)=>{b.title=list[i][1];b.querySelector('span').remove();if(RISK[key]?.includes(list[i][0])){b.classList.add('risk');b.title+=' · капризная, проверяй'}})};h(box,'Точки');ic(box,'dot',[['square','Квадрат'],['soft','Мягкие'],['circle','Круги'],['liquid','Капли'],['vert','Столбики'],['horz','Строки'],['diamond','Ромбы'],['mosaic','Мозаика'],...XS,['tri','Треугольник'],['quad','Четвёрки']],k=>FX[k]?ico(fx(k,3,3,18),1):dotIcon(k));
const E5=[['square','Прямая'],['soft','Мягкая'],['circle','Круг'],['leaf','Лист'],['drop','Капля'],['notch','Выемка']];h(box,'Рамка глаза');ic(box,'ring',E5,k=>ico(FX[k]?fx(k,2,2,20)+fx(k,6,6,12):shape(k,2,2,20)+shape(k,6,6,12)));
h(box,'Зрачок');ic(box,'pupil',[...E5,['diamond','Ромб'],...XS,['burst','Шестиконечная'],['shield','Щит'],['tilt','Трапеция'],...NEW],k=>ico(shape(k,4,4,16),1))}
if(S.tab==1){h(box,'Заливка точек');seg(box,[['solid','Цвет'],['linear','Градиент'],['radial','Из центра']],()=>S.fill,v=>{S.fill=v;setTimeout(()=>right(box))});let a=E('div','g g3');a.style.gridTemplateColumns='1fr 1fr';swatch(a,'c1','Точки');if(S.fill!='solid')swatch(a,'c2','Второй');box.append(a);if(S.fill=='linear')range(box,'angle',0,360,'Угол градиента');
h(box,'Глаза');a=E('div','g');a.style.gridTemplateColumns='1fr 1fr';swatch(a,'ring_c','Рамка');swatch(a,'pup_c','Зрачок');box.append(a);h(box,'Фон');a=E('div','g');a.style.gridTemplateColumns='1fr 1fr';swatch(a,'bg','Цвет фона');seg(a,[[false,'Есть'],[true,'Прозрачный']],()=>S.transp,v=>S.transp=v);box.append(a);
const sw=E('button','btn','⇅ Поменять точки и фон местами');sw.onclick=()=>{[S.c1,S.bg]=[S.bg,S.c1];S.ring_c=S.pup_c=S.c1;right(box);update()};box.append(sw)}
if(S.tab==2){h(box,'Картинка в центре');const f=E('input');f.type='file';f.accept='image/*';f.hidden=true;f.onchange=()=>{const r=new FileReader;r.onload=()=>{S.logo=r.result;update()};f.files[0]&&r.readAsDataURL(f.files[0])};const a=E('div','g');a.style.gridTemplateColumns='2fr 1fr';const u=E('button','btn','Загрузить лого'),x=E('button','btn','Убрать');u.onclick=()=>f.click();x.onclick=()=>{S.logo=null;S.ltext='';right(box);update()};a.append(u,x);box.append(a,f);
input(box,'Или короткий текст / эмодзи',S.ltext,v=>{S.ltext=[...v].slice(0,5).join('');update()});h(box,'Подложка');seg(box,[['none','Нет'],['round','Мягкая'],['circle','Круг'],['square','Квадрат']],()=>S.lback,v=>S.lback=v);range(box,'lsize',12,32,'Размер');h(box,'Запас на повреждения');seg(box,[['L','7%'],['M','15%'],['Q','25%'],['H','30%']],()=>S.ec,v=>S.ec=v);box.append(E('div','mu','С логотипом держи 25–30%. Меньше запас даёт более крупные точки.'))}
if(S.tab==3){h(box,'Вид рамки');const fi={none:'M5 5h14v14H5Z',bottom:'M5 2h14v14H5ZM6 19h12v3H6Z',top:'M6 2h12v3H6ZM5 8h14v14H5Z',plate:'M3 1h18v22H3ZM6 4v12h12V4ZM7 19v2h10v-2Z',bubble:'M5 1h14v14H5ZM12 16l3 3h4v4H5v-4h4Z',corners:'M2 2h7v2H4v5H2ZM15 2h7v7h-2V4h-5ZM2 15h2v5h5v2H2ZM20 15h2v7h-7v-2h5ZM7 7h10v10H7Z'};
tiles(box,'frame',[['none','Без'],['bottom','Снизу'],['top','Сверху'],['plate','Плашка'],['bubble','Облачко'],['corners','Уголки']],k=>ico(fi[k]),'3');input(box,'Подпись',S.cap,v=>{S.cap=v;update()});const a=E('div','g');swatch(a,'fc','Цвет рамки и подписи');box.append(a);range(box,'corner',0,160,'Скругление углов');range(box,'m',1,5,'Поля вокруг кода')}}
const saveSvg=(n,s)=>app&&app.save('svg',n,s,0,0);
function render(){if(app)remember();const body=$('#body');body.innerHTML='';pop=null;$('#modes').querySelectorAll('button').forEach((b,i)=>b.className=i==S.mode?'on':'');ride($('#modes'),'modes');
if(S.mode==0){seen='';const L=E('div','box'),M=E('div'),R=E('div','box');M.id='mid';
const name=E('span','mu'),g=E('div','types'),form=E('div','g');name.style.textAlign='center';
const fields=()=>{form.innerHTML='';name.textContent=T[S.type][1];vals().forEach((v,i)=>input(form,T[S.type][2][i],v,n=>{vals()[i]=n;update()},S.type==1?4:0))};
T.forEach((t,i)=>{const b=E('button',i==S.type?'on':'',TI[i]);b.title=t[1];b.onclick=()=>{S.type=i;[...g.children].forEach(c=>c.className='');b.className='on';fields();update()};g.append(b)});fields();L.append(head(I.qr,'Что зашить','тип и содержимое'),g,name,form);
M.innerHTML='<div id="stage"><div id="paper"></div></div><div id="pop"></div><div class="foot"><button id="bar" title="Подробности проверки"></button><hr><button id="cSz" title="Размер для печати"></button></div>';const ex=E('div','exp');
const svg=E('button','main',I.down+'Скачать SVG');svg.onclick=()=>{const b=ready();b&&saveSvg('lovi-qr.svg',b.svg)};const png=E('button','','PNG');png.onclick=async()=>{const b=ready();if(!b||png.disabled)return;png.disabled=true;png.textContent='…';try{const c=await raster(b,S.png),f=await new Promise(ok=>c.toBlob(ok)),u=await new Promise(ok=>{const r=new FileReader;r.onload=()=>ok(r.result);r.readAsDataURL(f)});app&&app.save('png','lovi-qr.png',u,0,0)}catch(e){toast('PNG не получился')}png.disabled=false;png.textContent='PNG'};const pdf=E('button','','PDF');pdf.onclick=()=>{const b=ready();b&&app&&app.save('pdf','lovi-qr.pdf',b.svg,b.W,b.H)};ex.append(svg,png,pdf);const sz=E('div','pxs');sz.title='Размер PNG, пикселей';seg(sz,[[1024,'1024'],[2048,'2048'],[4096,'4096']],()=>S.png,v=>S.png=v);ex.append(sz);M.append(ex);body.append(L,M,R);right(R);
$('#bar').onclick=()=>{pop=pop=='chk'?null:'chk';chips()};$('#cSz').onclick=()=>{pop=pop=='sz'?null:'sz';chips()};update();chips()}
else{const w=E('div','wide'),L=E('div','box'),R=E('div','box');w.append(L,R);body.append(w);
if(S.mode==1){L.append(head(I.stack,'Много кодов сразу','по строке на код: имя;содержимое'));const ta=input(L,'',S.batch,v=>{S.batch=v;clearTimeout(S.bt);S.bt=setTimeout(go,350)},14),c=E('div','cards'),all=E('button','btn ac','Сохранить все в папку');
const rows=()=>S.batch.split('\n').map(l=>l.trim()).filter(Boolean).map((l,k)=>{const i=l.indexOf(';');return[i<0?'qr-'+(k+1):l.slice(0,i)||'qr-'+(k+1),i<0?l:l.slice(i+1)]});
const make=(t,k)=>{try{return build(t).svg.replace(/id="g"/g,`id="g${k}"`).replace(/url\(#g\)/g,`url(#g${k})`)}catch(e){return null}};
const breathe=()=>new Promise(ok=>setTimeout(ok));let turn=0;
async function go(){const my=++turn;remember();c.innerHTML='';let k=0;for(const[n,t]of rows().slice(0,24)){const s=make(t,k++);if(s){const b=E('button','',s+X(n));b.onclick=()=>saveSvg(n+'.svg',s);c.append(b)}if(k%6==0){await breathe();if(my!=turn)return}}all.textContent=`Сохранить все в папку (${rows().length})`}
all.onclick=async()=>{if(all.disabled||!app)return;all.disabled=true;const src=rows(),list=[];let bad=0;for(let k=0;k<src.length;k++){const s=make(src[k][1],k);s?list.push([src[k][0],s]):bad++;if(k%15==14){all.textContent=`Готовлю ${k+1} из ${src.length}`;await breathe()}}all.disabled=false;all.textContent=`Сохранить все в папку (${src.length})`;if(bad)toast(`Не поместились в код: ${bad}`);if(list.length)app.batch(JSON.stringify(list))};
L.append(all,E('div','mu','Стиль берётся из «Создать». Клик по коду сохранит один SVG, кнопка — все сразу. Показаны первые 24.'));R.append(c);go()}
else{L.append(head(I.scan,'Откуда прочитать','экран, файл или буфер'));const src=E('div','src'),fi=E('input');fi.type='file';fi.accept='image/*';fi.hidden=true;
[['С экрана',I.frame,()=>app&&app.capture()],['Из файла',I.logo,()=>fi.click()],['Из буфера',I.clip,()=>app&&app.paste()]].forEach(([n,g,f])=>{const b=E('button','',g+n);b.onclick=f;src.append(b)});
const dz=E('div','','<div class="none">'+I.logo+'Или брось картинку сюда</div>');dz.id='drop';L.append(src,dz,fi,E('div','mu','С экрана: код найдётся сам. Если их несколько, нажми на нужный.'));shown=R;results(null);
const read=f=>{if(!f)return;if(!f.type.startsWith('image/')&&!/\.(png|jpe?g|webp|bmp|gif|heic|tiff?)$/i.test(f.name))return results([],'Это не картинка');results(null,'Читаю');const r=new FileReader;r.onload=()=>{if(app)return app.scan(r.result);const im=new Image;im.onload=()=>{const k=Math.min(1,1400/Math.max(im.width,im.height)),c=document.createElement('canvas');c.width=im.width*k;c.height=im.height*k;c.getContext('2d').drawImage(im,0,0,c.width,c.height);scan(c).then(t=>results(t==null?[]:[{kind:'Текст',rows:[['',t]],raw:t,url:''}]))};im.src=r.result};r.readAsDataURL(f)};
dz.onclick=()=>fi.click();dz.ondragover=e=>e.preventDefault();dz.ondrop=e=>{e.preventDefault();read(e.dataTransfer.files[0])};fi.onchange=()=>{read(fi.files[0]);fi.value=''}}}}
/* найденное: понятными строками, а не сырой начинкой */
let shown=null;function results(list,note){if(!shown||!shown.isConnected&&S.mode!=2)return;shown.innerHTML='';if(!list||!list.length)return shown.append(E('div','none',I.qr+(note||(list?'QR-кода тут не нашёл. Попробуй крупнее или чётче':'Здесь появится, что зашито в коде'))));
shown.append(head(I.qr,list.length>1?'Нашёл кодов: '+list.length:'Что внутри','прочитано на этом компьютере'));for(const o of list){const e=E('div','hit');e.append(E('div','hd','<b>'+X(o.kind)+'</b>'));for(const[a,b]of o.rows)e.append(E('p','',(a?'<span>'+X(a)+'</span>':'')+X(b)));const acts=E('div','acts'),add=(n,g,f,c)=>{const b=E('button',c||'',g+n);b.onclick=f;acts.append(b)};
if(o.url)add('Открыть',I.open,()=>app&&app.open(o.url),'ac');add('Скопировать',I.copy,()=>{app&&app.copy(o.raw);toast('Скопировано')});add('Сделать свой',I.qr,()=>{S.type=/^https?:/i.test(o.raw)?0:1;S.vals[S.type]=[o.raw];S.mode=0;render()});e.append(acts);shown.append(e)}}
function scanned(list,note){if(S.mode!=2){S.mode=2;render()}results(list,note)}
['Создать','Пачка','Прочитать'].forEach((t,i)=>{const b=E('button','',[I.qr,I.stack,I.scan][i]+t);b.onclick=()=>{S.mode=i;remember();render()};$('#modes').append(b)});
bridge.then(a=>{if(!a)return render();a.checked.connect(settle);a.recall(t=>{recall(t);render()})});
</script></html>
"""
