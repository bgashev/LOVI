"""Чужой HTML в закрытом окне: без сети, без файлов, без доступа к LOVI. Здесь же измеряем его настоящий размер."""
import json
import os
import signal
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView

from . import net
from .shelf import SIZES

POLICY = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data:\">")
# что виджет умеет попросить у программы: данные из сети и память между запусками
HELP = """<script>(()=>{let n=0;const w={},go=(what,data)=>new Promise((ok,no)=>{const id=++n;w[id]=[ok,no];parent.postMessage({ask:what,id,data},"*")});
addEventListener("message",e=>{const d=e.data;if(e.source!==parent||!d||!d.reply||!w[d.reply])return;const [ok,no]=w[d.reply];delete w[d.reply];d.bad?no(new Error(d.bad)):ok(d.body)});
window.lovi={get:u=>go("get",String(u)).then(t=>{try{return JSON.parse(t)}catch(e){return t}}),load:()=>go("load"),save:v=>go("save",JSON.parse(JSON.stringify(v===undefined?null:v)))}})()</script>"""
# помощник раскладки: говорит виджету его размер, ужимает строку, которой чуть не хватило места, а если не помогло,
# прячет второстепенное (data-drop). Работает и для виджетов, сделанных раньше
HELP += """<script>(()=>{const de=document.documentElement,was=new Map();let busy=0,late=0;
const size=()=>{const w=innerWidth,h=innerHeight,s=w<240?"S":h<240?(w<500?"M":"T"):w<500?"L":"X";if(de.dataset.size!==s)de.dataset.size=s};
size();
const keep=(e,k,v)=>{if(!was.has(e))was.set(e,{});const o=was.get(e);if(!(k in o))o[k]=e.style.getPropertyValue(k);e.style.setProperty(k,v,"important")};
const undo=()=>{was.forEach((o,e)=>{for(const k in o){e.style.removeProperty(k);if(o[k])e.style.setProperty(k,o[k])}});was.clear()};
const texts=()=>{const r=[];for(const e of document.body.querySelectorAll("*")){if(r.length>120)break;if(/SCRIPT|STYLE|SVG|INPUT|TEXTAREA|SELECT/i.test(e.tagName))continue;for(const n of e.childNodes)if(n.nodeType==3&&n.data.trim()){r.push(e);break}}return r};
const cut=e=>e.clientWidth>0&&e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).overflowX!="visible";
const press=()=>{let left=0;for(const e of texts()){if(!cut(e))continue;const z=parseFloat(getComputedStyle(e).fontSize)||14;keep(e,"letter-spacing","0");
for(const k of [1,.94,.88,.82,.76]){if(!cut(e))break;if(z*k<11)break;keep(e,"font-size",z*k+"px")}if(cut(e))left++}return left};
const over=()=>de.scrollHeight>innerHeight+2||de.scrollWidth>innerWidth+2;
const care=()=>{if(busy||!document.body)return;busy=1;watch.disconnect();try{undo();size();
let left=press(),drop=[...document.querySelectorAll("[data-drop]")].filter(e=>e.getClientRects().length).sort((a,b)=>b.dataset.drop-a.dataset.drop);
while((left||over())&&drop.length){const e=drop.shift();keep(e,"display","none");left=press()}
if(left)for(const e of texts()){if(!cut(e))continue;const p=e.parentElement;keep(e,"text-transform","none");if(p&&getComputedStyle(p).display.includes("flex")&&getComputedStyle(p).flexDirection.startsWith("row")&&p.children.length>1){
const old=p.style.flexWrap,gap=p.style.rowGap;p.style.flexWrap="wrap";p.style.rowGap="0";if(over()||p.scrollHeight>p.clientHeight+2){p.style.flexWrap=old;p.style.rowGap=gap}else{p.style.flexWrap=old;p.style.rowGap=gap;keep(p,"flex-wrap","wrap");keep(p,"row-gap","0px")}}}
if(left)press()}catch(e){}busy=0;look()};
const soon=()=>{clearTimeout(late);late=setTimeout(care,90)},watch=new MutationObserver(soon),look=()=>watch.observe(document.body,{childList:true,characterData:true,subtree:true});
addEventListener("resize",()=>{size();soon()});addEventListener("load",care)})()</script>"""
# рамка со своим миром: стили и скрипты виджета не достают ни до LOVI, ни до соседей
FRAME = """<!DOCTYPE html><meta charset="utf-8"><style>html,body{margin:0;overflow:hidden;background:transparent}
#w{position:fixed;inset:0;border-radius:%dpx;overflow:hidden}iframe{border:0;position:absolute;transform-origin:0 0;background:transparent;color-scheme:normal}
@property --r{syntax:"<percentage>";inherits:true;initial-value:0%%}
#w.veil{opacity:0}#w.born{animation:born .95s cubic-bezier(.22,.7,.2,1) both;mask-image:radial-gradient(circle farthest-corner at 50%% 50%%,#000 calc(var(--r) - 26%%),transparent var(--r))}
@keyframes born{from{--r:0%%;filter:blur(16px) brightness(1.5);scale:1.05}55%%{filter:blur(3px) brightness(1.15)}to{--r:130%%;filter:none;scale:1}}
#o{position:fixed;inset:0;border-radius:inherit;opacity:0;pointer-events:none}#o.go{animation:ring .95s cubic-bezier(.22,.7,.2,1) both;background:radial-gradient(circle farthest-corner at 50%% 50%%,transparent calc(var(--r) - 22%%),var(--c) calc(var(--r) - 7%%),transparent calc(var(--r) + 3%%))}
@keyframes ring{from{--r:0%%;opacity:.75}to{--r:130%%;opacity:0}}</style>
<div id="w"><iframe id="f" sandbox="allow-scripts"></iframe></div><div id="o"></div><script>
const f=document.getElementById("f");window.got=null;addEventListener("message",e=>{if(e.source!==f.contentWindow||!e.data)return;if(e.data.lovi)window.got=e.data;if(e.data.ask)console.info("lovi-ask:"+JSON.stringify([e.data.ask,e.data.id,e.data.data===undefined?null:e.data.data]))});
window.reply=(id,body,bad)=>f.contentWindow.postMessage({reply:id,body,bad},"*");
window.fit=(w,h,x,y,k)=>{f.style.cssText=`width:${w}px;height:${h}px;left:${x}px;top:${y}px;transform:scale(${k})`};
window.put=c=>{window.got=null;f.dataset.up="";f.onload=()=>{f.dataset.up=1};f.srcdoc=c};
const w=document.getElementById("w"),o=document.getElementById("o");
window.veil=()=>{w.className="veil";o.className=""};window.bare=()=>{w.className="";o.className=""};
window.born=(c,n=0)=>{if(!f.dataset.up&&n<30)return setTimeout(()=>born(c,n+1),40);o.style.setProperty("--c",c);w.className="born";o.className="go";setTimeout(bare,1000)};</script>"""
# линейка: размер страницы, самый мелкий и самый крупный текст, а ещё сколько строк и сколько «бед»:
# обрезанный текст, вылезшие за край и наехавшие друг на друга кусочки
# конечные анимации (выезд при появлении) доводим до конца, иначе замер ловит виджет на полпути
RULER = """<script>addEventListener("load",()=>setTimeout(()=>{document.getAnimations().forEach(a=>{try{a.finish()}catch(e){}});const d=document.documentElement,b=document.body,r=b.getBoundingClientRect(),W=innerWidth,H=innerHeight;let m=99,M=0,n=0,bad=0;const L=[],cut=[];
const t=document.createTreeWalker(b,4);while(t.nextNode()&&L.length<160){const p=t.currentNode.parentElement;if(!t.currentNode.data.trim()||!p||/SCRIPT|STYLE/.test(p.tagName))continue;const c=getComputedStyle(p);
if(c.visibility=="hidden"||c.display=="none"||+c.opacity==0)continue;const g=document.createRange();g.selectNodeContents(t.currentNode);const q=g.getBoundingClientRect(),z=parseFloat(c.fontSize)||99;if(!q.width||!q.height)continue;
m=Math.min(m,z);M=Math.max(M,z);n+=Math.max(1,Math.round(q.height/(z*1.25)));L.push([q,p]);if(p.scrollWidth>p.clientWidth+1&&p.clientWidth&&c.overflowX!="visible"){bad++;if(cut.length<4)cut.push(t.currentNode.data.trim().slice(0,60))}}
b.querySelectorAll("button,input,select,textarea,svg,canvas,img").forEach(e=>{const q=e.getBoundingClientRect();if(q.width&&q.height&&L.length<240&&getComputedStyle(e).visibility!="hidden")L.push([q,e])});
for(const [q] of L)if(q.left<-1||q.top<-1||q.right>W+1||q.bottom>H+1)bad++;
for(let i=0;i<L.length;i++)for(let j=i+1;j<L.length;j++){const [a,x]=L[i],[c,y]=L[j];if(x===y||x.contains(y)||y.contains(x))continue;const w=Math.min(a.right,c.right)-Math.max(a.left,c.left),h=Math.min(a.bottom,c.bottom)-Math.max(a.top,c.top);if(w>2&&h>3)bad++}
parent.postMessage({lovi:1,w:Math.max(d.scrollWidth,b.scrollWidth),h:Math.max(d.scrollHeight,b.scrollHeight),bw:r.width,bh:r.height,iw:W,ih:H,m,M,n,bad,cut},"*")},150))</script>"""
GROW = {"S": (.7, .85), "M": (), "L": (1.15, 1.3, 1.45, 1.6, 1.8), "T": (1.12, 1.25, 1.4), "X": (1.3, 1.5, 1.7, 1.85, 2.0)}      # какие увеличения пробуем
# измеряем сразу в нескольких рамках: где код поместился сам, а где вылез
STAND = """<!DOCTYPE html><meta charset="utf-8"><body><script>let list=[];window.res=null;
addEventListener("message",e=>{if(!e.data||!e.data.lovi)return;const n=list.findIndex(f=>f.contentWindow===e.source);if(n<0)return;res[n]=e.data});
window.probe=(c,sizes)=>{list.forEach(f=>f.remove());res=sizes.map(()=>null);list=sizes.map(([w,h])=>{const f=document.createElement("iframe");f.setAttribute("sandbox","allow-scripts");
f.style.cssText=`position:fixed;left:0;top:0;border:0;width:${w}px;height:${h}px;opacity:.01`;f.srcdoc=c;document.body.append(f);return f})};
window.ripe=()=>res&&res.every(Boolean)?JSON.stringify(res):""</script>"""
_profile = None


class Guard(QWebEngineUrlRequestInterceptor):
    """Наружу не выходит ничего, даже если код очень просит."""

    def interceptRequest(self, info):
        if info.requestUrl().scheme() not in ("data", "about", "blob"):
            info.block(True)


def profile():
    global _profile
    if _profile is None:
        from PySide6.QtWidgets import QApplication
        _profile = QWebEngineProfile(QApplication.instance())      # без имени: на диск ничего не пишет
        _profile.guard = Guard(_profile)
        _profile.setUrlRequestInterceptor(_profile.guard)
        _profile.downloadRequested.connect(lambda item: item.cancel())
    return _profile


class Page(QWebEnginePage):
    def __init__(self, parent):
        super().__init__(profile(), parent)
        self.setBackgroundColor(QColor(0, 0, 0, 0))
        for flag in (QWebEngineSettings.LocalContentCanAccessRemoteUrls, QWebEngineSettings.LocalContentCanAccessFileUrls, QWebEngineSettings.JavascriptCanOpenWindows,
                     QWebEngineSettings.JavascriptCanAccessClipboard, QWebEngineSettings.PluginsEnabled):
            self.settings().setAttribute(flag, False)
        self.settings().setAttribute(QWebEngineSettings.ShowScrollBars, False)
        if hasattr(self, "permissionRequested"):
            self.permissionRequested.connect(lambda asked: asked.deny())

    def acceptNavigationRequest(self, url, _type, main):
        return url.scheme() in ("data", "about", "blob")

    def javaScriptAlert(self, *_):
        pass

    def javaScriptConfirm(self, *_):
        return False

    def javaScriptPrompt(self, *_):
        return False, ""

    asked = Signal(str)

    def javaScriptConsoleMessage(self, _level, words, *_):
        if words.startswith("lovi-ask:") and len(words) < 60_000:
            self.asked.emit(words[9:])


def zoom(measure, size):
    kept = measure.get("zoom")
    return max(.5, min(3.0, float(kept.get(size, 1.0)))) if isinstance(kept, dict) else 1.0


def place(measure, size, part=None):
    """Как вписать: (ширина рамки, высота, x, y, масштаб). measure: {w, h, m, ad, zoom}; size — имя или точки (ширина, высота);
    part — (x, y) показанного куска."""
    w, h = SIZES[size] if isinstance(size, str) else size
    if part is not None:
        k = min(1.0, 11 / max(1, measure["m"]))
        return measure["w"], measure["h"], part[0], part[1], k
    name = size if isinstance(size, str) else klass(w, h)
    if name in measure["ad"]:
        k = zoom(measure, name) * min(w / SIZES[name][0], h / SIZES[name][1])          # рамка меньше плитки, а картинка увеличена: всё вырастает вместе, пустоты не остаётся
        return w / k, h / k, 0, 0, k
    a, b = measure["w"], measure["h"]
    if measure["ad"]:                # подстраивается, но в эту плитку сам не влез: берём ближайшую, где влез, и уменьшаем
        a, b = max((SIZES[s] for s in measure["ad"]), key=lambda c: min(1.0, w / c[0], h / c[1]) * c[0] * c[1] / 1e6 + min(1.0, w / c[0], h / c[1]))
    k = min(1.0 if isinstance(size, str) else 1.8, w / a, h / b)
    return a, b, (w - a * k) / 2, (h - b * k) / 2, k


def klass(w, h):
    """Какой из пяти раскладок виджет ответит на такое окно (то же самое решает помощник внутри страницы)."""
    return "S" if w < 240 else (("M" if w < 500 else "T") if h < 240 else ("L" if w < 500 else "X"))


def best(measure):
    """Размер, в котором виджет почти не сжимается и не висит в пустоте."""
    if measure["ad"]:
        return "M" if "M" in measure["ad"] else min(measure["ad"], key=lambda s: SIZES[s][0] * SIZES[s][1])

    def fit(size):
        w, h = SIZES[size]
        k = min(1.0, w / measure["w"], h / measure["h"])
        return k ** 3 * measure["w"] * measure["h"] / (w * h)
    return max(SIZES, key=fit)


class View(QWebEngineView):
    """Готовый виджет на столе или в предпросмотре."""
    got = Signal(str)                  # ответ из сети пришёл из другого потока

    def __init__(self, parent=None, radius=28):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.setPage(Page(self))
        self.up, self.wait = False, []
        self.memory, self.keep = None, lambda kept: None        # что виджет запомнил и куда это сложить
        self.page().asked.connect(self.serve)
        self.got.connect(self.run)
        self.page().loadFinished.connect(self.ready)
        self.page().renderProcessTerminated.connect(self.fell)
        self.falls, self.code, self.fit_ = 0, "", None
        self.radius = radius
        self.setHtml(FRAME % radius)

    def ready(self, ok):
        self.up = True
        for line in self.wait:
            self.page().runJavaScript(line)
        self.wait = []

    def run(self, line):
        self.page().runJavaScript(line) if self.up else self.wait.append(line)

    def serve(self, line):
        """Виджет что-то просит у программы."""
        try:
            what, ident, data = json.loads(line)
            ident = int(ident)
        except (ValueError, TypeError):
            return
        say = lambda body=None, bad="": "reply(%d,%s,%s)" % (ident, json.dumps(body), json.dumps(bad))
        if what == "load":
            return self.run(say(self.memory))
        if what == "save":
            kept = net.clean(data)
            if kept is None and data is not None:
                return self.run(say(None, "Слишком много данных"))
            self.memory = kept
            self.keep(kept)
            return self.run(say(True))
        if what != "get":
            return
        allowed, back = net.hosts(self.code), self.got

        def work():
            try:
                line = say(net.get(data, allowed))
            except net.Refused as error:
                line = say(None, str(error))
            except Exception:
                line = say(None, "Не получилось")
            try:
                back.emit(line)
            except RuntimeError:       # виджет уже убрали
                pass
        threading.Thread(target=work, daemon=True).start()

    def put(self, code, fit):
        self.code, self.fit_ = code, fit
        self.run("fit(%s)" % ",".join(f"{v:.4f}" for v in fit))
        self.run("put(%s)" % json.dumps(POLICY + HELP + code))

    def move_to(self, fit):
        self.fit_ = fit
        self.run("fit(%s)" % ",".join(f"{v:.4f}" for v in fit))

    def fell(self, how, _):
        """Код виджета уронил свою страницу: поднимаем три раза, дальше оставляем пустой."""
        self.up, self.falls = False, self.falls + 1
        if self.falls <= 3 and self.code:
            code, fit = self.code, self.fit_
            QTimer.singleShot(400 * self.falls, self, lambda: (self.setHtml(FRAME % self.radius), self.put(code, fit)))


class Measure(QObject):
    """Открывает код невидимо и узнаёт, сколько места ему нужно."""
    done = Signal(object)            # {w, h, m, ad: размеры, где он помещается сам} или None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = QWebEngineView()                 # без окна страница не считает раскладку
        self.view.setPage(Page(self.view))
        self.view.resize(700, 400)
        self.up, self.turn, self.stage = False, 0, 0
        self.view.page().loadFinished.connect(self.ready)
        self.clock = QTimer(self)
        self.clock.setInterval(60)
        self.clock.timeout.connect(self.peek)
        self.view.setHtml(STAND)
        self.destroyed.connect(self.view.deleteLater)

    def ready(self, _):
        self.up = True
        if self.stage:
            self.probe()

    def take(self, code):
        self.turn += 1
        self.code, self.stage, self.sizes = code, 1, list(SIZES.values())
        if self.up:
            self.probe()

    def probe(self):
        self.left = 60
        self.view.page().runJavaScript(f"probe({json.dumps(POLICY + HELP + self.code + RULER)},{json.dumps(self.sizes)})")
        self.clock.start()

    def peek(self):
        self.left -= 1
        turn, stage = self.turn, self.stage
        self.view.page().runJavaScript("ripe()", lambda line: self.hear(turn, stage, line))
        if self.left <= 0:
            self.clock.stop()
            self.again()
            self.finish(self.kept if stage == 3 else None)

    def again(self):
        """Код завис (вечный цикл): снимаем его процесс и заводим чистую страницу."""
        try:
            os.kill(self.view.page().renderProcessPid(), signal.SIGTERM)
        except (OSError, AttributeError):
            pass
        self.up = False
        self.view.setHtml(STAND)

    def hear(self, turn, stage, line):
        if (turn, stage) != (self.turn, self.stage) or not line or not self.clock.isActive():
            return
        self.clock.stop()
        got = json.loads(line)
        if stage == 1:
            small = min(float(one["m"]) for one in got)
            stiff = all(abs(one["bw"] - got[0]["bw"]) < 1 for one in got)          # ширина задана в пикселях: окно ему не указ
            fits = [] if stiff else [name for name, one in zip(SIZES, got) if one["w"] <= one["iw"] + 2 and one["h"] <= one["ih"] + 2]
            if fits:
                self.kept = {"w": SIZES[fits[0]][0], "h": SIZES[fits[0]][1], "m": small, "ad": fits, "zoom": {}}
                by = dict(zip(SIZES, got))
                self.kept["cut"] = {name: [str(w)[:60] for w in by[name].get("cut", [])][:4] for name in fits if by[name].get("cut")}
                self.home = by.get("M") if "M" in fits else by[fits[0]]
                if by["X"]["M"] > self.home["M"] * 1.25 or by["L"]["M"] > self.home["M"] * 1.25:
                    return self.finish(self.kept)            # автор сам продумал большие размеры: не вмешиваемся
                self.tries = [(name, k) for name in fits for k in GROW[name] if k > 1 or by[name]["bad"] > self.home["bad"]]
                if not self.tries:
                    return self.finish(self.kept)
                self.stage, self.sizes = 3, [(round(SIZES[name][0] / k), round(SIZES[name][1] / k)) for name, k in self.tries]
                return self.probe()
            wide = int(max(1, min(6000, got[0]["w"] if stiff else min(one["w"] for one in got))))
            self.stage, self.sizes = 2, [(wide, 40)]
            return self.probe()
        if stage == 3:                       # самое большое увеличение, при котором всё цело и строк не прибавилось
            for (name, k), one in zip(self.tries, got):
                fine = one["w"] <= one["iw"] + 1 and one["h"] <= one["ih"] + 1 and one["bad"] <= self.home["bad"] and one["n"] <= self.home["n"]
                old = self.kept["zoom"].get(name)
                if fine and (old is None or k > old):
                    self.kept["zoom"][name] = k
            return self.finish(self.kept)
        self.finish({"w": int(min(6000, max(1, got[0]["w"]))), "h": int(min(6000, max(1, got[0]["h"]))), "m": float(got[0]["m"]), "ad": []})

    def finish(self, found):
        self.stage = 0
        self.done.emit(found)
