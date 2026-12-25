"""Темпа на листе нет: карточка спрашивает, меняет темп, слушает «тап» и не мешает закрыть себя."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from lovi import typeface, widgets
from lovi.omr import join, tempoask

app = QApplication.instance() or QApplication([])
typeface.load()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def page(tempo=""):
    sound = f'<direction><direction-type><words>Adagio</words></direction-type><sound tempo="{tempo}"/></direction>' if tempo else ""
    xml = ('<score-partwise version="4.0"><part-list><score-part id="P1"><part-name/></score-part></part-list><part id="P1"><measure number="1">'
           '<attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>'
           + sound + '<note><pitch><step>C</step><octave>5</octave></pitch><duration>4</duration><voice>1</voice><type>whole</type></note>'
           '</measure></part></score-partwise>')
    return {"xml": xml, "bars": [((0, 0, 1, 1), 1.0)], "head": {}, "fixes": []}


class Ask(unittest.TestCase):
    def test_only_when_missing(self):
        self.assertTrue(join.together([page()])[0].paceless)
        score = join.together([page("68")])[0]
        self.assertFalse(score.paceless)
        self.assertEqual(score.bpm, 68)

    def test_card(self):
        host = QWidget()
        host.setStyleSheet(widgets.style())
        host.resize(936, 640)
        host.show()
        card = tempoask.TempoAsk(host, 100)
        got, heard = [], []
        card.done.connect(got.append)
        card.listen.connect(heard.append)
        wait(420)
        card.kinds.buttons[3].click()
        self.assertEqual(card.slide.value, 152)
        with mock.patch.object(tempoask.time, "monotonic", side_effect=[10.0, 10.0, 10.75, 10.75, 11.5, 11.5] + [12.0] * 500):
            for _ in range(3):
                card.tapped()
        self.assertEqual(card.slide.value, 80)
        self.assertEqual(card.kinds.key(), "calm")
        card.play.click()
        self.assertEqual(heard, [True])
        wait(500)
        if os.environ.get("SHOT"):
            host.grab().save(os.environ["SHOT"])
        QTest.keyClick(card, Qt.Key_Escape)
        self.assertEqual(got, [80])
        wait(300)


if __name__ == "__main__":
    unittest.main()
