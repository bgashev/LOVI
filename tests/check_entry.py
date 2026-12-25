"""Весь вход целиком на местном двойнике сервера: регистрация, письмо, код руками и из буфера, сброс."""
import os,sys,tempfile
home=tempfile.mkdtemp(); os.environ.update(HOME=home,XDG_DATA_HOME=home,APPDATA=home,QT_QPA_PLATFORM="offscreen",no_proxy="127.0.0.1",NO_PROXY="127.0.0.1"); sys.path[:0]=[os.path.dirname(os.path.dirname(os.path.abspath(__file__))),os.path.dirname(os.path.abspath(__file__))]
import fake_accounts as F
from PySide6.QtCore import QEventLoop,QTimer,Qt,QPoint; from PySide6.QtTest import QTest; from PySide6.QtWidgets import QApplication
app=QApplication([])
from lovi import ui,account; from lovi.account import api,session
api.URL=F.start()
from lovi.widgets import T,THEMES
dark=len(sys.argv)>1 and sys.argv[1]=="dark"
def wait(ms): l=QEventLoop(); QTimer.singleShot(ms,l.quit); l.exec()
account.enforced=lambda:True
w=ui.Window(); w.missing=[]; w.warm_probe=lambda:None; w.resize(936,640); w.show()
if dark: T.update(THEMES["dark"])
print("окно входа показано:", w.require_account()); g=w.gate; g.setStyleSheet(__import__("lovi.account.gate",fromlist=["style"]).style()); g.build() 
w.skip_intro(); wait(900)
n=0
def shot(name): os.environ.get("SHOTS") and w.grab().save(os.environ["SHOTS"]+f"/e_{'d' if dark else 'l'}_{name}.png")
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent
def key(t):
    for c in t: [app.sendEvent(app.focusWidget(),QKeyEvent(k,0,Qt.NoModifier,c)) for k in (QEvent.KeyPress,QEvent.KeyRelease)]
def click(x): QTest.mouseClick(x,Qt.LeftButton,pos=QPoint(x.width()//2,x.height()//2))
def ok(what,yes): print(("OK  " if yes else "НЕТ ")+what)
def until(f,ms=6000):
    for _ in range(ms//50):
        if f(): return True
        wait(50)
    return False
shot("1"); ok("фокус в имени", app.focusWidget() is g.fields["name"])
key("Вл"); wait(60); shot("2"); key("ад"); wait(400); ok("приветствие: "+g.title.text, g.title.text=="Привет, Влад!")
QTest.keyClick(app.focusWidget(),Qt.Key_Return); ok("Enter ведёт к почте", app.focusWidget() is g.fields["email"])
key("плохая"); click(g.go); wait(500); ok("ошибка: "+g.error.text(), g.error.text()=="Проверь почту"); shot("3")
g.fields["email"].clear(); key("vlad@mail.kz"); QTest.keyClick(app.focusWidget(),Qt.Key_Return); key("секрет-123"); click(g.rows["pass"].eye); ok("глаз показывает пароль", g.fields["pass"].echoMode().name=="Normal"); click(g.rows["pass"].eye)
click(g.go); wait(450); ok("без галочки не пускает: "+g.error.text(), "условия" in g.error.text())
click(g.agree); wait(350); shot("4"); click(g.go); ok("дошли до кода", until(lambda:g.step=="code")); wait(500)
ok("«письмо» ушло один раз", len(F.MAIL)==1); ok("фокус в клетках", app.focusWidget() is g.boxes)
real=F.MAIL[-1][1]; bad="111111" if real!="111111" else "222222"
key(bad[:4]); wait(100); shot("5"); QTest.keyClick(g.boxes,Qt.Key_Backspace); ok("Backspace", g.boxes.code==bad[:3]); key(bad[3:])
ok("неверный код не пускает", until(lambda:g.boxes.wrong)); wait(400); ok("клетки пусты: "+g.error.text(), g.boxes.code==""); shot("6")
click(g.body.findChildren(type(g.resend_btn))[1]) ; wait(100); ok("повтор закрыт 30 с", len(F.MAIL)==1)
g.resend_at=0; wait(100); click(g.resend_btn); until(lambda:len(F.MAIL)==2); wait(200); ok("новое письмо по кнопке: "+g.error.text(), len(F.MAIL)==2)
app.clipboard().setText("просто текст"); 
from lovi.account.parts import Soft
pb=[x for x in g.body.findChildren(Soft) if x.kind=="paste"][0]; click(pb); wait(400); ok("пустой буфер: "+g.error.text(), "нет кода" in g.error.text())
app.clipboard().setText(f"LOVI Studio 2026: твой код {F.MAIL[-1][1]}. Действует 60 минут"); click(pb)
ok("вставка из письма пустила внутрь", until(lambda:session.signed_in())); ok("перелёт начался", until(lambda:g.flight is not None,4000)); wait(300); shot("7"); ok("вошли, окно закрыто", until(lambda:w.gate is None,8000)); wait(500); shot("8")
# вход, восстановление
session.sign_out() if hasattr(session,"sign_out") else None
w.gate=None; w.show_gate("reg"); g=w.gate; wait(500); click(g.switcher.buttons[1]); wait(500); ok("переключился на вход", g.mode=="login" and g.title.text=="С возвращением"); shot("9")
for x in g.fields.values(): x.clear()
g.agreed=True; g.fields["email"].setFocus(); key("vlad@mail.kz"); g.fields["pass"].setFocus(); key("неверный"); QTest.keyClick(app.focusWidget(),Qt.Key_Return)
until(lambda:not g.busy and g.error.text()!=""); ok("неверный пароль: "+g.error.text(), "не подходят" in g.error.text())
g.switch("forgot"); wait(500); shot("10"); click(g.go); ok("код для сброса", until(lambda:g.step=="code")); wait(400); app.clipboard().setText(F.MAIL[-1][1][:3]+" "+F.MAIL[-1][1][3:]); QTest.keyClick(g.boxes,Qt.Key_V,Qt.ControlModifier)
ok("Ctrl+V принял «123 456», спросили новый пароль", until(lambda:g.step=="new")); wait(400); shot("11"); key("новый-пароль"); QTest.keyClick(app.focusWidget(),Qt.Key_Return); ok("новый пароль сохранён, вошли", until(lambda:w.gate is None,9000)); ok("на сервере новый пароль", F.USERS["vlad@mail.kz"]["pass"]=="новый-пароль")
os._exit(0)
