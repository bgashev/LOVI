"""Первый запуск: условия закрывают программу, пока их не приняли."""
import os
import sys

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from lovi import stats, store, terms, typeface  # noqa: E402
from lovi.ui import Window  # noqa: E402

typeface.load()
w = Window()
w.resize(936, 640)
w.show()
assert w.require_terms() and stats.held and not w.gate.go.isEnabled()
w.play_intro()
w.skip_intro()
app.processEvents()
if os.environ.get("SHOT"):
    app.processEvents()
    w.grab().save(os.environ["SHOT"])
w.gate.check.setChecked(True)
assert w.gate.go.isEnabled()
w.gate.go.click()
assert w.gate is None and not stats.held and terms.accepted(store.load_settings())
assert not w.require_terms()
print("OK terms")
os._exit(0)
