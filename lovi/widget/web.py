"""Чужой HTML в закрытом окне: без сети, без файлов, без доступа к LOVI. Здесь же измеряем его настоящий размер."""
import json
import os
import signal

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView

from .shelf import SIZES

POLICY = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data:\">")
# рамка со своим миром: стили и скрипты виджета не достают ни до LOVI, ни до соседей
FRAME = """<!DOCTYPE html><meta charset="utf-8"><style>html,body{margin:0;overflow:hidden;background:transparent}
#w{position:fixed;inset:0;border-radius:%dpx;overflow:hidden}iframe{border:0;position:absolute;transform-origin:0 0;background:transparent;color-scheme:normal}</style>
<div id="w"><iframe id="f" sandbox="allow-scripts"></iframe></div><script>
const f=document.getElementById("f");window.got=null;addEventListener("message",e=>{if(e.source===f.contentWindow&&e.data&&e.data.lovi)window.got=e.data});
window.fit=(w,h,x,y,k)=>{f.style.cssText=`width:${w}px;height:${h}px;left:${x}px;top:${y}px;transform:scale(${k})`};
window.put=c=>{window.got=null;f.srcdoc=c};</script>"""
RULER = """<script>addEventListener("load",()=>setTimeout(()=>{const d=document.documentElement,b=document.body,r=b.getBoundingClientRect();let m=99;const t=document.createTreeWalker(b,4);
while(t.nextNode()){const p=t.currentNode.parentElement;if(t.currentNode.data.trim()&&p&&!/SCRIPT|STYLE/.test(p.tagName))m=Math.min(m,parseFloat(getComputedStyle(p).fontSize)||99)}
parent.postMessage({lovi:1,w:Math.max(d.scrollWidth,b.scrollWidth),h:Math.max(d.scrollHeight,b.scrollHeight),bw:r.width,bh:r.height,iw:innerWidth,ih:innerHeight,m},"*")},150))</script>"""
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

    def javaScriptConsoleMessage(self, *_):
        pass


def place(measure, size, part=None):
    """Как вписать: (ширина рамки, высота, x, y, масштаб). measure: {w, h, m, ad}; part — (x, y) показанного куска."""
    w, h = SIZES[size]
    if part is not None:
        k = min(1.0, 11 / max(1, measure["m"]))
        return measure["w"], measure["h"], part[0], part[1], k
    if size in measure["ad"]:
        return w, h, 0, 0, 1.0
    a, b = measure["w"], measure["h"]
    if measure["ad"]:                # подстраивается, но в эту плитку сам не влез: берём ближайшую, где влез, и уменьшаем
        a, b = max((SIZES[s] for s in measure["ad"]), key=lambda c: min(1.0, w / c[0], h / c[1]) * c[0] * c[1] / 1e6 + min(1.0, w / c[0], h / c[1]))
    k = min(1.0, w / a, h / b)
    return a, b, (w - a * k) / 2, (h - b * k) / 2, k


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

    def __init__(self, parent=None, radius=28):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.setPage(Page(self))
        self.up, self.wait = False, []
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

    def put(self, code, fit):
        self.code, self.fit_ = code, fit
        self.run("fit(%s)" % ",".join(f"{v:.4f}" for v in fit))
        self.run("put(%s)" % json.dumps(POLICY + code))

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
        self.view.page().runJavaScript(f"probe({json.dumps(POLICY + self.code + RULER)},{json.dumps(self.sizes)})")
        self.clock.start()

    def peek(self):
        self.left -= 1
        turn, stage = self.turn, self.stage
        self.view.page().runJavaScript("ripe()", lambda line: self.hear(turn, stage, line))
        if self.left <= 0:
            self.clock.stop()
            self.again()
            self.finish(None)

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
                return self.finish({"w": SIZES[fits[0]][0], "h": SIZES[fits[0]][1], "m": small, "ad": fits})
            wide = int(max(1, min(6000, got[0]["w"] if stiff else min(one["w"] for one in got))))
            self.stage, self.sizes = 2, [(wide, 40)]
            return self.probe()
        self.finish({"w": int(min(6000, max(1, got[0]["w"]))), "h": int(min(6000, max(1, got[0]["h"]))), "m": float(got[0]["m"]), "ad": []})

    def finish(self, found):
        self.stage = 0
        self.done.emit(found)
