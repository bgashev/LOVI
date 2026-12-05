"""Входы на площадки в «Загрузчике»: карточки, окошко про безопасность и «Выйти везде» с настоящим профилем."""
import os
import sqlite3
import sys
import tempfile
import time

home = tempfile.mkdtemp()
os.environ.update(HOME=home, APPDATA=home, XDG_DATA_HOME=home, LOVI_DATA=home + "/data",
                  QTWEBENGINE_DISABLE_SANDBOX="1")
from PySide6.QtCore import Qt, QUrl  # noqa: E402
from PySide6.QtNetwork import QNetworkCookie  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402,F401
from PySide6.QtWidgets import QApplication  # noqa: E402

import shiboken6  # noqa: E402
from lovi import cookiejar, store, typeface  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
typeface.load()
from lovi.ui import Window  # noqa: E402

assert str(store.data_dir()).startswith(home), store.data_dir()


def wait(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.01)


def shot(name):
    if os.environ.get("SHOTS"):
        w.grab().save(os.path.join(os.environ["SHOTS"], name + ".png"))


w = Window()
w.resize(936, 640)
w.show()
wait(.3)
w.skip_intro()
assert w.login_pill.isVisible() and w.login_pill.text() == "0 из 8"
w.login_pill.click()
wait(.8)
assert w.logins.shown and w.logins.isVisible()
assert list(w.passes.items)[0] == "YouTube" and len(w.passes.items) == 8
assert not w.login_foot.leave.isEnabled()
shot("login-out")

# вход: куки приходят в профиль встроенного браузера, как после настоящего входа
browser = w.ensure_browser()
cookies = browser.profile.cookieStore()
browser.view.setHtml("<p>вход</p>", QUrl("https://vk.com/"))
wait(3)
for domain, name in ((".youtube.com", b"LOGIN_INFO"), (".vk.com", b"remixsid"),
                     (".instagram.com", b"sessionid")):
    cookie = QNetworkCookie(name, b"value")
    cookie.setDomain(domain)
    cookie.setPath("/")
    cookie.setSecure(True)
    cookie.setExpirationDate(cookie.expirationDate().currentDateTime().addDays(30))
    cookies.setCookie(cookie, QUrl("https://www" + domain + "/"))
wait(1.5)
browser.save()
assert set(cookiejar.logged_in(cookiejar.load())) == {"YouTube", "VK", "Instagram"}
w.refresh_login()
wait(1.1)
assert w.login_pill.text() == "3 из 8"
assert w.login_foot.leave.isEnabled() and w.passes.items["VK"].flood > .99
shot("login-in")
w.passes.items["TikTok"].move_to("hover", 1, 10)
w.passes.items["VK"].move_to("hover", 1, 10)
wait(.2)
shot("login-hover")

# окошко
from lovi.passes import LoginHead  # noqa: E402

QTest.mouseClick(w.logins.findChild(LoginHead).button, Qt.LeftButton)
wait(.8)
assert w.about.shown and w.about.isVisible() and w.about.ok.isVisible()
shot("login-why")
w.escape()
wait(.5)
assert not w.about.isVisible() and w.logins.shown
w.resize(720, 620)
wait(.4)
shot("login-small")
w.explain_login(w.rect().center().toPointF())
wait(.8)
card = w.about.plan()[0]
assert card.top() >= 0 and card.bottom() <= w.height(), card
shot("login-why-small")
QTest.mouseClick(w.about.ok, Qt.LeftButton)
wait(.5)
assert not w.about.isVisible()
w.resize(936, 640)
wait(.3)

# перезапуск: профиль читается с диска, затем «Выйти везде» должен стереть всё насовсем
wait(33)  # Chromium пишет куки на диск не сразу
browser.shutdown()
w.browser = None
shiboken6.delete(browser)
wait(1)
base = store.data_dir() / "browser" / "storage" / "Cookies"
with sqlite3.connect(f"file:{base}?mode=ro", uri=True) as db:
    assert db.execute("select count(*) from cookies where name = 'remixsid'").fetchone()[0]
w.ask_logout()
assert w.logout_veil
wait(.5)
shot("logout-ask")
w.escape()
wait(.2)
assert not w.logout_veil and cookiejar.logged_in(cookiejar.load())
w.ask_logout()
w.logout_veil.start()
wait(3.6)
assert not w.logout_veil
assert not cookiejar.logged_in(cookiejar.load()), cookiejar.logged_in(cookiejar.load())
assert not w.login_foot.leave.isEnabled()
assert not cookiejar.logged_in(w.browser.jar)
# в базе самого Chromium тоже пусто, иначе вход вернулся бы после перезапуска
wait(2)
base = store.data_dir() / "browser" / "storage" / "Cookies"
with sqlite3.connect(f"file:{base}?mode=ro", uri=True) as db:
    left = db.execute("select host_key, name from cookies where name in "
                      "('LOGIN_INFO', 'remixsid', 'sessionid')").fetchall()
assert not left, left
shot("logout-done")
w.close()
wait(.3)
print("ok")
