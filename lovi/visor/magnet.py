"""Притяжение к кнопкам: пока курсор над кнопкой, ссылкой или пунктом меню, рука ведёт его медленнее,
поэтому попасть и не соскочить проще. Что под курсором, спрашиваем у системы (UI Automation или «Универсальный доступ») в своём потоке:
ответ бывает небыстрым, а камеру и курсор задерживать нельзя."""
import sys
import threading

# кнопка, флажок, список выбора, поле, ссылка, пункт списка, меню, переключатель, вкладка, пункт дерева, кнопка с меню
PRESSABLE = {50000, 50002, 50003, 50004, 50005, 50007, 50011, 50013, 50019, 50024, 50031}
WIDE, HIGH = 440, 96        # крупнее этого — уже не цель, а целая область
GRIP = .55
# роли macOS, на которых курсор тоже придерживаем (для grip все они — «нажимаемое»)
MAC_ROLES = {"AXButton", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuButton", "AXComboBox", "AXTextField", "AXLink",
             "AXMenuItem", "AXMenuBarItem", "AXRow", "AXDisclosureTriangle", "AXDockItem"}
EVERY = .12


class _Mac:
    def under(self, x, y):
        from .. import macwin
        found = macwin.under(x, y)
        return (50000 if found[0] in MAC_ROLES else 0, found[1]) if found else None

    def close(self):
        pass


def grip(found, x, y):
    """Во сколько раз тише вести курсор, если под ним found = (вид, рамка) или None."""
    if not found:
        return 1.0
    kind, (left, top, right, bottom) = found
    small = right - left <= WIDE and bottom - top <= HIGH
    return GRIP if kind in PRESSABLE and small and left <= x <= right and top <= y <= bottom else 1.0


class Magnet(threading.Thread):
    def __init__(self, brain, where):
        super().__init__(daemon=True, name="visor-magnet")
        self.brain, self.where = brain, where
        self.over = threading.Event()

    def run(self):
        if sys.platform not in ("win32", "darwin"):
            return
        try:
            if sys.platform == "darwin":
                auto = _Mac()
            else:
                from .uia import Automation
                auto = Automation()
        except Exception:               # служба недоступна: ведём как раньше
            return
        try:
            while not self.over.wait(EVERY):
                value = 1.0
                if self.brain.awake and self.brain.state == "move" and self.brain.settings.get("magnet"):
                    x, y = self.where()
                    try:
                        value = grip(auto.under(x, y), x, y)
                    except Exception:
                        pass
                self.brain.grip = value
        finally:
            self.brain.grip = 1.0
            auto.close()

    def stop(self):
        self.over.set()
