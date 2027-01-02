"""Чинить раскладку: слова, знаки, казахский, быстрая печать, Enter, Backspace, пароль."""
import threading
import time
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

from lovi import store
from lovi.hotkey import guard, spell, system, textwork

RU_TO_EN, EN_TO_RU = str.maketrans(textwork.RU, textwork.EN), str.maketrans(textwork.EN, textwork.RU)


class Words(unittest.TestCase):
    def test_missed_before(self):
        """То, что раньше оставалось: буквы на месте знаков, точка по-русски, начало с кавычки."""
        for want in "будет больше жизнь лучше сейчас хорошо здесь объект ещё июля частью всё эх боюсь".split():
            typed = want.translate(RU_TO_EN)
            if want != "эх":
                self.assertEqual(spell.judge(typed), want, typed)
        for was, want in {"ghbdtn/": "привет.", "ghbdtn?": "привет,", "ghbdtn&": "привет?", "Ktynf^": "Лента:", "(gjdht;ltys": "(повреждены", '"nj': "Это", "[jhjij": "хорошо", "rfr-nj": "как-то",
                          "руддщю": "hello.", "руддщб": "hello,", "Игшде-шт": "Built-in", "GHBDTN": "ПРИВЕТ"}.items():
            self.assertEqual(spell.judge(was), want, was)

    def test_left_alone(self):
        for word in ("руку here herb vk.com readme.txt yes,but iPhone README WiFi user@mail.ru C:\\dir https://ya.ru --help css3 b2b qwerty123 Иртыш қазақша бала еді менің ghz brrr "
                     "git commit nginx kubectl jpeg RGB CMYK DVD тоо ип ндс 100500 :) ;-) ... - …").split():
            self.assertIsNone(spell.judge(word), word)
        self.assertIsNone(spell.judge("шт", before="5"))

    def test_dictionary(self):
        """Свой словарь: города, имена, бренды, термины узнаются в чужой раскладке и не правятся в своей."""
        for want in "Павлодар Экибастузе промпт макетик фотошоп".split():
            self.assertEqual(spell.judge(want.translate(RU_TO_EN)), want, want)
        for want in "YouTube iPhone Supabase Pavlodar".split():
            self.assertEqual(spell.judge(want.translate(EN_TO_RU)), want, want)
        for word in "Аксу Бгашев плоттерка флаерок баннерок щас кэшбэк Vercel phonk flanger OpenAI #fff мРНК".split():
            self.assertIsNone(spell.correct(word), word)
            self.assertIsNone(spell.typo(word), word)
        for was, want in {"павлодра": "павлодар", "supabsae": "supabase", "instagarm": "instagram"}.items():
            self.assertEqual(spell.typo(was), want, was)

    def test_typo_is_not_layout(self):
        """Почти настоящее слово — это опечатка, а не забытый переключатель раскладки."""
        for was, want in {"htat": "that", "aftre": "after", "wrok": "work", "nect": "next"}.items():
            self.assertIsNone(spell.judge(was), was)
            self.assertEqual(spell.typo(was), want, was)

    def test_caps(self):
        self.assertEqual(spell.correct("пРИВЕТ"), ("Привет", True))
        self.assertEqual(spell.correct("gHBDTN"), ("Привет", True))
        for word in ("iOS", "МИР", "привет"):
            self.assertIsNone(spell.correct(word), word)

    def test_apostrophe_is_not_a_word(self):
        """«э» на английских клавишах это апостроф: из «флэшку» не должно выходить «ak'ire»."""
        for word in "флэшку флэшки фрэш слэнг снэки крэша".split():
            self.assertIsNone(spell.correct(word), word)
        for want in "can't it's don't we're i'm".split():
            self.assertEqual(spell.judge(want.translate(EN_TO_RU)), want, want)

    def test_chat_words_and_late_shift(self):
        for was, want in {"cgc": "спс", "Cgc": "Спс", "rhx": "крч", "kjk": "лол", "byaf": "инфа"}.items():
            self.assertEqual(spell.correct(was), (want, False), was)
        self.assertIsNone(spell.correct("CGC"))
        for was, want in {"ПРивет": "Привет", "СПасибо": "Спасибо", "THank": "Thank"}.items():
            self.assertEqual(spell.correct(was), (want, True), was)
        for word in "IPhone ДНКшный СМСка ИИшка GHz IDs PSDs УЗИст".split():
            self.assertIsNone(spell.correct(word), word)

    def test_kazakh(self):
        keys = {v: k for k, v in spell.KK_KEYS.items()}
        for want in "қазақ рахмет бүгін жаңа үшін қоңырау бағасы сәлем".split():
            typed = "".join(keys.get(c) or c.translate(RU_TO_EN) for c in want)
            self.assertEqual(spell.judge(typed, True), want, typed)
            self.assertIsNone(spell.judge(want, True))
            self.assertIsNone(spell.judge(want))
        self.assertIsNone(spell.judge("0fpf0"))                         # раскладки нет: цифры не трогаем

    def test_look_back(self):
        self.assertEqual(spell.look_back(["z", "gjikf", "5", "c"], "vfvjq"), [("z", "я"), ("gjikf", "пошла"), ("5", "5"), ("c", "с")])
        self.assertEqual(spell.look_back(["design", "d"], "ghjuhfvvt"), [("d", "в")])
        self.assertEqual(spell.look_back(["5"], "ghbdtn"), [])


class Fake:
    """Клавиатура понарошку: печатает в строку, раскладка меняется с опозданием, как в жизни."""
    LANGS = {"ru": 1, "en": 2, "kk": 3}

    def __init__(self, layout="en", kazakh=False):
        self.screen, self.layout, self.shift, self.lock, self.window, self.kazakh, self.taps, self.slow = "", layout, False, False, 7, kazakh, [], 0.0

    def down(self, vk):
        return self.shift if vk == 0x10 else False

    def front(self):
        return self.window

    def of(self, lang):
        return lang if lang != "kk" or self.kazakh else None

    def held(self):
        return self.shift, self.lock

    def sign(self, vk, scan, shift, caps, layout=None):
        """vk здесь — код английского знака на клавише."""
        c = chr(scan)
        if c == " ":
            return " "
        if c.isalpha() and shift != caps or not c.isalpha() and shift:
            c = c.upper()
        layout = layout or self.layout
        return c if layout == "en" else c.translate(EN_TO_RU)

    def tap(self, vk, with_=()):
        self.taps.append(vk)
        if vk == 0x08:
            self.screen = self.screen[:-1]
        elif vk == 0x0D:
            self.screen += "\n"
        elif vk == 0x14:
            self.lock = not self.lock

    def erase(self, count):
        time.sleep(self.slow)
        for _ in range(count):
            self.tap(0x08)

    def put(self, words):
        self.screen += words

    def switch(self, lang):
        threading.Timer(.03, lambda: setattr(self, "layout", lang)).start()

    def current(self):
        return self.layout

    def playing(self):
        return False


class Typing(unittest.TestCase):
    """Весь путь: клавиша → сторож → строка на экране."""

    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        patch = mock.patch.object(system, "WINDOWS", True)
        patch.start()
        self.addCleanup(patch.stop)
        spell.data()

    def born(self, known=(True, True), **more):
        board = Fake(**more)
        one = guard.Guard(None, board)
        one.look = lambda window: known
        one.name = lambda window: system.owner(window)     # тесты подменяют owner; на Mac сторож спрашивал бы клавиатуру
        threading.Thread(target=one.fix, daemon=True).start()
        self.addCleanup(one.jobs.put, None)
        return one, board

    def press(self, one, board, line, pause=.002):
        """line — клавиши английской раскладки; «⌫» и «⏎» — особые."""
        for c in line:
            low = c.lower()
            vk = {"⌫": 0x08, "⏎": 0x0D, " ": 0x20}.get(c, 0x100 + ord(low))
            board.shift = c != low
            if not one.heard(vk, ord(low)):
                board.tap(vk) if vk in (0x08, 0x0D) else board.put(board.sign(vk, ord(low), *board.held()))
            one.lifted(vk)
            board.shift = False
            time.sleep(pause)

    def rest(self, one):
        end = time.time() + 2
        while time.time() < end and (one.hold or not one.jobs.empty()):
            time.sleep(.005)
        time.sleep(.05)
        self.app.processEvents()

    def test_tail_is_not_a_word(self):
        """Стёрли пробел и дописали слово, или поставили курсор в чужое: хвост отдельно не правим."""
        keys = lambda text: text.translate(RU_TO_EN)
        one, board = self.born(layout="ru")
        self.press(one, board, keys("цифры ") + "⌫⌫⌫" + keys("фв "))
        self.rest(one)
        self.assertEqual(board.screen, "циффв ")
        one, board = self.born(layout="ru")
        self.press(one, board, "⌫")
        board.screen = "циф"
        self.press(one, board, keys("фв "))
        self.rest(one)
        self.assertEqual(board.screen, "циффв ")
        one, board = self.born()                                    # целое слово после щелчка чиним, как раньше
        one.forget()
        self.press(one, board, "ghbdtn ")
        self.rest(one)
        self.assertEqual(board.screen, "привет ")
        one, board = self.born()                                    # короткое начало подтянет следующее слово
        one.forget()
        self.press(one, board, "z levfk ")
        self.rest(one)
        self.assertEqual(board.screen, "я думал ")

    def test_fast_hands(self):
        """Печатают не останавливаясь: ни одна буква не потерялась и не осталась в чужой раскладке."""
        for pause in (0, .002, .02):
            for slow in (0, .05):
                one, board = self.born()
                board.slow = slow
                self.press(one, board, "Z ghbikf dxthf d jabc ", pause)
                self.rest(one)
                self.assertEqual(board.screen, "Я пришла вчера в офис ", (pause, slow))

    def test_flip_key(self):
        """Два Shift: слово, вся фраза, как было. Печатать дальше можно сразу."""
        def twice(one, board):
            for _ in range(2):
                one.heard(0xA0, 0)
                one.lifted(0xA0)
            self.rest(one)
        one, board = self.born()
        self.press(one, board, "Vbf Rfcgb ")                             # марку словарь не знает
        self.rest(one)
        board.screen, one.line, one.word = "Vbf Rfcgb ", ["Vbf", "Rfcgb"], ""
        for wanted in ("Vbf Каспи ", "Миа Каспи ", "Vbf Rfcgb "):
            twice(one, board)
            self.assertEqual(board.screen, wanted)
        twice(one, board)
        self.press(one, board, "lf ")
        self.rest(one)
        self.assertEqual(board.screen, "Vbf Каспи да ")
        one, board = self.born()
        self.press(one, board, "ghbd")                                   # слово ещё не дописано
        twice(one, board)
        self.press(one, board, "tn")
        self.assertEqual(board.screen, "привет")
        one, board = self.born()                                         # заглавные буквы Shift-ом — не просьба
        self.press(one, board, "HTML ")
        one.heard(0xA0, 0)
        self.press(one, board, "ok")
        one.lifted(0xA0)
        self.assertFalse(one.hold)
        one, board = self.born()                                         # ничего не набирали: берём выделенное
        asked = []
        one.choose = lambda: asked.append(1)
        twice(one, board)
        self.assertEqual(asked, [1])

    def test_doubtful_words_and_capcut(self):
        for was, want in {"будте": "будьте", "досвидания": "до свидания", "картника": "картинка", "diferent": "different", "helol": "hello", "зделай": "сделай"}.items():
            self.assertEqual(spell.typo(was), want, was)
        self.assertIn("capcut", guard.SKIP)

    def test_typos(self):
        for word, wanted in (("првиет", "привет"), ("Превет,", "Привет,"), ("зделать", "сделать"), ("незнаю", "не знаю"), ("recieve", "receive"), ("дизаин", "дизайн")):
            self.assertEqual(spell.typo(word), wanted, word)
        for word in ("привет", "дизайн", "Каспи", "Меломан", "крч", "спс", "дааааа", "Павлодар", "переподвыподверт", "лакшери", "кринж", "рахмет", "сәлем", "iPhone", "Bgashev", "CorelDRAW", "kaspi"):
            self.assertIsNone(spell.typo(word), word)
        one, board = self.born(layout="ru")
        self.press(one, board, "ghbdtn rfr ltkf ")
        one.typos = True
        self.press(one, board, "ghdbtn dctv ")
        self.rest(one)
        self.assertEqual(board.screen, "привет как дела привет всем ")
        self.press(one, board, "⌫")
        self.assertEqual(board.layout, "ru")

    def test_dropped_letter(self):
        """Пропущенная буква: чинится и в начале предложения, и в первом длинном слове после щелчка; имя посреди фразы не трогаем."""
        for was, want in {"прверка": "проверка", "секуда": "секунда", "билбордми": "билбордами", "прверками": "проверками"}.items():
            self.assertEqual(spell.typo(was), want, was)
        for was, want in {"Любю": "Люблю", "Секуда": "Секунда"}.items():
            self.assertEqual(spell.typo(was, start=True), want, was)
            self.assertIsNone(spell.typo(was), was)
        for word in "постерок стикерок фейзер скрапить Бгашев Мияна Нурасыл Токаева".split():
            self.assertIsNone(spell.typo(word, start=True), word)
        keys = lambda text: text.translate(RU_TO_EN)
        one, board = self.born(layout="ru")
        one.typos = True
        one.forget()                                                    # щелчок: что перед курсором, неизвестно
        self.press(one, board, keys("прверка "))
        self.rest(one)
        self.assertEqual(board.screen, "проверка ")
        board.screen, one.line = "", []                                 # новая строка
        self.press(one, board, keys("Секуда "))
        self.rest(one)
        self.assertEqual(board.screen, "Секунда ")
        one, board = self.born(layout="ru")
        one.typos = True
        one.forget()
        self.press(one, board, keys("роверка "))                        # похоже на хвост слова: первую букву не дописываем
        self.rest(one)
        self.assertEqual(board.screen, "роверка ")

    def test_wrong_vowel(self):
        """Не та гласная, «ё» и «ться» вместо «тся»."""
        for was, want in {"дургается": "дёргается", "дергаеться": "дергается", "харошо": "хорошо", "пребывет": "пребывает", "кампьютер": "компьютер", "интиресно": "интересно"}.items():
            self.assertEqual(spell.typo(was), want, was)
        for word in "бояться надеяться учиться молоко Бгашев Токаева постерок фейзер скуфский".split():
            self.assertIsNone(spell.typo(word), word)

    def test_sound_alikes_and_enter(self):
        """Пары «з — с», «д — т», две безударные гласные и опечатка в последнем слове перед Enter."""
        for was, want in {"сколзкий": "скользкий", "прозьба": "просьба", "мошына": "машина", "кампаненты": "компоненты", "ришение": "решение"}.items():
            self.assertEqual(spell.typo(was), want, was)
        keys = lambda text: text.translate(RU_TO_EN)
        one, board = self.born(layout="ru")
        one.typos, one.window = True, board.window
        self.press(one, board, keys("дургается") + "⏎")
        self.rest(one)
        self.assertEqual(board.screen, "дёргается\n")
        one, board = self.born(layout="ru")                            # с большой буквы посреди фразы это имя: не трогаем и перед Enter
        one.typos, one.window = True, board.window
        self.press(one, board, keys("это Секуда") + "⏎")
        self.rest(one)
        self.assertEqual(board.screen, "это Секуда\n")
        one, board = self.born((True, False), layout="ru")            # неизвестно, не пароль ли это: Enter уходит как есть
        one.typos, one.window = True, board.window
        self.press(one, board, keys("дургается") + "⏎")
        self.rest(one)
        self.assertEqual(board.screen, "дургается\n")

    def test_two_slips(self):
        """Две разные опечатки в длинном слове: чиним, когда подходит одно слово."""
        for was, want in {"фтроник": "вторник", "подаронк": "подарок", "билбрды": "билборды", "здраствуте": "здравствуйте"}.items():
            self.assertEqual(spell.typo(was), want, was)
        for word in "Нурсултан Жумагалиев Искаков зафлайерить сублимационка".split():
            self.assertIsNone(spell.typo(word, start=True), word)

    def test_typos_on_for_everyone_once(self):
        """После обновления опечатки включаются даже у тех, у кого были выключены; выключил потом — так и остаётся."""
        with mock.patch.object(store, "_read", return_value={"layout_typos": False}):
            self.assertTrue(store.load_settings()["layout_typos"])
        with mock.patch.object(store, "_read", return_value={"layout_typos": False, "typos_default": True}):
            self.assertFalse(store.load_settings()["layout_typos"])

    def test_programs_and_learning(self):
        one, board = self.born()
        one.apps = {"photoshop": "off", "telegram": "calm"}
        with mock.patch.object(system, "owner", lambda _: "photoshop", create=True):
            self.press(one, board, "ghbdtn ", .01)
            self.rest(one)
        self.assertEqual(board.screen, "ghbdtn ")
        one, board = self.born(layout="ru")
        got = []
        one.learned.connect(got.append)
        for learn, wanted in ((False, []), (True, ["хромка"])):
            one.learn = learn
            for _ in range(4):
                self.press(one, board, "[hjvrf ")
            self.rest(one)
            self.assertEqual(got, wanted)
        self.assertIn("хромка", one.leave)

    def test_enter_and_password(self):
        one, board = self.born()
        self.press(one, board, "ghbdtn⏎")
        self.rest(one)
        self.assertEqual(board.screen, "привет\n")
        for known in ((True, False), (False, False)):               # не знаем, что за поле, или это пароль: Enter уходит как есть
            one, board = self.born(known)
            self.press(one, board, "ghbdtn⏎")
            self.rest(one)
            self.assertEqual(board.screen, "ghbdtn\n")
        one, board = self.born((False, False))
        self.press(one, board, "ghbdtn rfr ltkf ")
        self.rest(one)
        self.assertEqual(board.screen, "ghbdtn rfr ltkf ")

    def test_backspace_returns(self):
        one, board = self.born()
        spared = []
        one.spared.connect(spared.append)
        self.press(one, board, "ghbdtn ")
        self.rest(one)
        self.assertEqual(board.screen, "привет ")
        self.press(one, board, "⌫")
        self.rest(one)
        self.assertEqual((board.screen, spared), ("ghbdtn ", []))       # один раз вернул — ещё не повод запоминать
        board.layout = "en"
        self.press(one, board, "ghbdtn ")
        self.rest(one)
        self.assertEqual(board.screen, "ghbdtn привет ")
        self.press(one, board, "⌫")
        self.rest(one)
        self.assertEqual((board.screen, spared), ("ghbdtn ghbdtn ", ["ghbdtn"]))
        board.layout = "en"
        self.press(one, board, "ghbdtn ")
        self.rest(one)
        self.assertEqual(board.screen, "ghbdtn ghbdtn ghbdtn ")

    def test_typo_undone_is_not_learned(self):
        """Поправили опечатку, человек нажал Backspace (например, ради запятой): в белый список она не идёт."""
        one, board = self.born(layout="ru")
        one.typos, one.window = True, board.window        # окно то же: слово не считается хвостом чужого
        spared, returned = [], []
        one.spared.connect(spared.append)
        one.returned.connect(returned.append)
        self.press(one, board, "выглдит ".translate(RU_TO_EN))
        self.rest(one)
        self.assertEqual(board.screen, "выглядит ")
        self.press(one, board, "⌫")
        self.rest(one)
        self.assertEqual((returned, spared, one.leave), (["выглдит"], [], set()))

    def test_only_real_words_are_learned(self):
        for word in "выглдит пофишг понятнго проведли прни фыва оченбь оченб именн последнтй последнеий раздлел есмть цифпы asdf йцук фывфыв пррр".split():
            self.assertEqual(spell.worth(word), "", word)
        for word in "жумабеков мегалайн сарсенбаев технодом bitclean koptilni".split():
            self.assertEqual(spell.worth(word), word)
        for word in "lovi иишку бгашев Коворк".split():
            self.assertEqual(spell.junk(word), "", word)
        self.assertIn("очень", spell.junk("оченб"))
        self.assertIn("клавиш", spell.junk("фыва"))

    def test_retyped_space_counts_once(self):
        one, board = self.born(layout="ru")
        one.learn, one.window = True, board.window
        got = []
        one.learned.connect(got.append)
        self.press(one, board, "сарсенбаев ".translate(RU_TO_EN) + "⌫ ⌫ ⌫ ")
        self.rest(one)
        self.assertEqual((got, one.seen), ([], {"сарсенбаев": 1}))

    def test_caps_lock(self):
        one, board = self.born()
        board.lock = True
        self.press(one, board, "Ghbdtn")
        self.assertEqual(board.screen, "gHBDTN")
        self.press(one, board, " rfr")
        self.rest(one)
        self.assertEqual((board.screen, board.lock), ("Привет как", False))

    def test_right_text_untouched(self):
        for layout, line, want in (("ru", "Ghbdtn? rfr ltkf& ", "Привет, как дела? "), ("en", "Send the logo in PDF, please. ", None)):
            one, board = self.born(layout=layout)
            self.press(one, board, line)
            self.rest(one)
            self.assertEqual(board.screen, line.translate(EN_TO_RU) if want else line)

    def test_rehook(self):
        """Перехват ставится заново: новый, потом долой старый; не встал новый — остаёмся на старом."""
        one, _ = self.born()
        one.kept = "key", "mouse"
        user = mock.Mock()
        user.SetWindowsHookExW.side_effect = [3, 4]
        self.assertEqual(one.rehook(user, [1, 2]), [3, 4])
        self.assertEqual([c.args[0] for c in user.UnhookWindowsHookEx.call_args_list], [1, 2])
        user.reset_mock()
        user.SetWindowsHookExW.side_effect = [5, 0]
        one.word, one.pressed = "ghb", time.monotonic() - 100
        self.assertEqual(one.rehook(user, [3, 4]), [3, 4])
        self.assertEqual([c.args[0] for c in user.UnhookWindowsHookEx.call_args_list], [5])
        self.assertEqual(one.word, "")

    def test_stuck_worker_lets_go(self):
        """Правка зависла: клавиши человека всё равно идут."""
        one, board = self.born()
        one.LONG = .05
        gate = threading.Event()
        board.erase = lambda count: gate.wait(1)
        self.press(one, board, "ghbdtn ")
        time.sleep(.1)
        self.assertFalse(one.heard(0x100 + ord("f"), ord("f")))
        gate.set()
        self.rest(one)
        self.assertFalse(one.hold)


if __name__ == "__main__":
    unittest.main()


class Sharper(unittest.TestCase):
    """Смена раскладки посреди слова, опечатка после неё и падежи."""

    def run_(self, word):
        from lovi.hotkey.spell import correct
        made = correct(word)
        return made[0] if made else None

    def test_switched_midword(self):
        for was, now in (("ghbвет", "привет"), ("приdtn", "привет"), ("макtn", "макет")):
            self.assertEqual(self.run_(was), now, was)
        self.assertIsNone(self.run_("IPшник"))

    def test_layout_and_slip(self):
        self.assertEqual(self.run_("ghbdnt"), "привет")

    def test_cases(self):
        from lovi.hotkey.spell import typo
        for was, now in (("дедлайонв", "дедлайнов"), ("рилсмаи", "рилсами"), ("нейросетмяи", "нейросетями"), ("презентациямми", "презентациями")):
            self.assertEqual(typo(was), now, was)
        for word in ("нейросетями", "инстаграмщик", "таргетологу", "раскадровками"):
            self.assertIsNone(typo(word), word)


def test_neighbour_key_in_rare_form():
    from lovi.hotkey import spell
    assert spell.typo("жоработай") == "доработай"          # «ж» вместо соседней «д» в форме, которой нет в частых словах
    assert spell.typo("жоделано") == "доделано"
    assert spell.typo("жоработать") == "доработать" and spell.typo("жоделай") == "доделай"
    for fine in ("жолаушы", "жумабаев", "Жанибеков", "доработай"):
        assert spell.typo(fine) is None
