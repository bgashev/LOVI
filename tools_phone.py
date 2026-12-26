"""Страницы телефона для сайта: python tools_phone.py <папка сайта>. Кладёт phone/c, phone/n, phone/s — те же страницы, что
отдаёт программа, только связь через LoviPipe. Запускать, когда поменялись page.html, camera.html, leaf.bin или pipe.js."""
import json
import sys
from pathlib import Path

from lovi.omr import leaf
from lovi.phonecam import pipe
from lovi.scan.session import phone_words

HOME = Path("lovi")
START = """<script>%s
(() => {const h = location.hash.slice(1), ac = /^[0-9a-f]{6}$/i.test(h.slice(-6)) ? "#" + h.slice(-6) : "#ff5c39", secret = h.slice(0, -6);
window.LOVI_AC = ac;
if (secret.length < 16) { document.documentElement.classList.add("lone"); return; }
window.LOVI = LoviPipe.phone({url: %s, secret});})();</script>"""


def made(html, signal=None):
    html = html.decode("utf-8")
    # цвет программы приходит в адресе: в стилях это переменная, в рисунках тоже
    head, tail = html.split("<style>", 1)
    tail = tail.replace("--ac:__AC__", "--ac:#ff5c39", 1).replace("__AC__", "var(--ac)")
    for name in ("stop-color", "stroke", "fill"):
        tail = tail.replace(f'{name}="var(--ac)"', f'style="{name}:var(--ac)"')
    start = START % ((HOME / "phonecam" / "pipe.js").read_text(encoding="utf-8"), json.dumps(signal or pipe.signal_url()))
    paint = "<script>document.documentElement.style.setProperty('--ac', LOVI_AC)</script>"
    lone = ("<script>if (!window.LOVI) document.body.innerHTML = '<div style=\"margin:auto;padding:32px;text-align:center;font:600 18px/1.45 -apple-system,system-ui,sans-serif\">"
            "Открой код в LOVI на компьютере<br>и наведи на него камеру</div>'</script>")
    html = head + "<style>" + tail
    html = html.replace("</head><body", paint + "</head><body", 1) if "</head><body" in html else html.replace("</head>", paint + "</head>", 1)
    at = html.index("<style>")
    html = html[:at] + '<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">' + start + html[at:]
    return html.replace("</body>", "", 1).replace("</html>", "") .replace("\n<script>\n\"use strict\";\nconst $", "\n" + lone + "\n<script>\n\"use strict\";\nif (!window.LOVI) throw 0;\nconst $", 1) + "</body></html>"


def build(site, signal=None):
    camera = (HOME / "omr" / "camera.html").read_bytes()
    for key, html in (("c", (HOME / "phonecam" / "page.html").read_bytes()), ("n", leaf.embed(camera)), ("s", leaf.embed(phone_words(camera)))):
        folder = Path(site) / "phone" / key
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(made(html, signal), encoding="utf-8")
        print(folder, (folder / "index.html").stat().st_size)


if __name__ == "__main__":
    build(sys.argv[1])
