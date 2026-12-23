"""Сетка долей и тактов из находок нейросети: темп живой, такты ровные. Без Qt.

Нейросеть отдаёт отдельные удары, среди них есть пропуски и ложные сильные доли. Здесь выбирается
самое правдоподобное объяснение всей песни сразу: темп плавно течёт (ускорение, замедление, рубато),
а такт меняет длину, только если за это говорят несколько соседних тактов."""
import numpy as np

STEP = .03                                   # шаг сетки темпов, в логарифме: 3%
SKIPS = np.array([1, 2, 3, 4, 6, 8])         # сколько долей может оказаться в одном промежутке
SKIP_PRICE = np.array([0, 1.0, 1.7, 2.2, 3.2, 4.0])
LEAP = 9.0                                   # дороже этого внезапный скачок темпа не бывает
SIZES = (2, 3, 4, 5, 6, 7)
RARE = {5: .3, 6: .25, 7: .3}                 # доплата за такт редкого размера: сперва пусть докажет
MISSED, FALSE = 1.0, 1.0                     # начало такта не услышано / услышано не там
TORN, RESIZE = 2.6, 4.0                      # оборвать такт / сменить размер


def pulse(beats):
    """Главный шаг доли. В тихих местах сеть считает вдвое реже: тогда верим плотным местам."""
    gaps = np.diff(beats)
    middle, dense = float(np.median(gaps)), float(np.percentile(gaps, 20))
    return dense if middle / dense > 1.6 else middle


def lone(beats):
    """Убрать одиночные лишние удары: без них шаг ровный, с ними — два огрызка."""
    out = [float(t) for t in beats]
    i = 1
    while i < len(out) - 1:
        near = np.diff(out[max(0, i - 5):i]).tolist() + np.diff(out[i + 1:i + 6]).tolist()
        if len(near) >= 4:
            usual = float(np.median(near))
            a, b = out[i] - out[i - 1], out[i + 1] - out[i]
            if abs(a + b - usual) < .15 * usual and max(a, b) < .85 * usual:
                out.pop(i)
                continue
        i += 1
    return np.array(out)


def fill(beats):
    """Доли без пропусков. Для каждого промежутка решается, сколько в нём долей и какой там темп:
    соседние темпы близки, поэтому замедление остаётся замедлением, а не россыпью лишних долей."""
    gaps = np.log(np.diff(beats))
    base = np.log(pulse(beats))
    tempos = base + np.arange(-.95, .95 + STEP / 2, STEP)
    # цена темпа: далеко от основного — подозрительно (это половинный или двойной счёт)
    far = 40 * np.clip(np.abs(tempos - base) - .5, 0, None) ** 2 * 1.5
    jump = np.minimum(((tempos[:, None] - tempos[None, :]) / .09) ** 2 * .5, LEAP)
    miss = gaps[:, None, None] - tempos[None, :, None] - np.log(SKIPS)[None, None, :]
    local = np.minimum((miss / .06) ** 2 * .5, 14) + SKIP_PRICE[None, None, :]
    skips = local.argmin(axis=2)
    emit = local.min(axis=2) + far
    total, back = emit[0].copy(), []
    for row in emit[1:]:
        ways = total[None, :] + jump          # [куда, откуда]
        best = ways.argmin(axis=1)
        back.append(best)
        total = ways[np.arange(len(tempos)), best] + row
    at = int(total.argmin())
    path = [at]
    for best in reversed(back):
        at = int(best[at])
        path.append(at)
    path.reverse()
    grid = [float(beats[0])]
    for i, state in enumerate(path):
        grid += np.linspace(beats[i], beats[i + 1], int(SKIPS[skips[i, state]]) + 1)[1:].tolist()
    return np.array(grid)


def barlines(count, strong):
    """Номера долей, с которых начинаются такты, и длина каждого такта.

    Состояние — (размер, место в такте). Ложная или пропущенная сильная доля стоит дешевле, чем
    оборванный такт, поэтому в одиночку сетку не ломает; настоящий сдвиг окупается за пару тактов."""
    heard = np.zeros(count, bool)
    heard[[i for i in strong if 0 <= i < count]] = True
    states = [(size, place) for size in SIZES for place in range(size)]
    index = {state: n for n, state in enumerate(states)}
    price = np.full((len(states), len(states)), np.inf)          # [куда, откуда]
    for (size, place), n in index.items():
        if place + 1 < size:
            price[index[size, place + 1], n] = 0
        for other in SIZES:                                       # новый такт
            cost = (0 if place + 1 == size else TORN) + (0 if other == size else RESIZE) + RARE.get(other, 0)
            price[index[other, 0], n] = min(price[index[other, 0], n], cost)
    first = np.array([place == 0 for _, place in states])
    total, back = np.where(first, MISSED * (not heard[0]), FALSE * heard[0]).astype(float), []
    for i in range(1, count):
        ways = total[None, :] + price
        best = ways.argmin(axis=1)
        back.append(best)
        total = ways[np.arange(len(states)), best] + np.where(first, MISSED * (not heard[i]), FALSE * heard[i])
    at = int(total.argmin())
    path = [at]
    for best in reversed(back):
        at = int(best[at])
        path.append(at)
    path.reverse()
    return [i for i, state in enumerate(path) if states[state][1] == 0]


CLOSE = .075                                 # доля шага: удар попал на щелчок метронома


def click(beats):
    """(шаг, сдвиг), если песня записана под метроном, иначе None.

    Ищется одна ровная сетка на всю песню. Живой темп гуляет, и на такую сетку попадает мало ударов."""
    beats = np.asarray(beats, float)
    if len(beats) < 48:
        return None
    base, long = pulse(beats), beats[-1] - beats[0]

    def fit(steps):
        turns = np.exp(2j * np.pi * beats[None, :] / steps[:, None]).mean(axis=1)
        best = int(np.abs(turns).argmax())
        return steps[best], (np.angle(turns[best]) / (2 * np.pi) * steps[best]) % steps[best]

    fine = base * base * .1 / long
    step, shift = fit(np.arange(base * .96, base * 1.04, fine))
    step, shift = fit(np.arange(step - 2 * fine, step + 2 * fine, fine / 12))
    near = np.abs(off(beats, step, shift)) < CLOSE
    if near.mean() < .6:
        return None
    # на сетке должен лежать длинный кусок подряд, а не случайные удары там и сям
    held = np.convolve(near.astype(float), np.ones(16) / 16, "valid")
    if (held > .9).mean() < .4:
        return None
    for _ in range(2):              # уточнить по попавшим
        number = np.round((beats - shift) / step)
        near = np.abs(off(beats, step, shift)) < CLOSE
        # только плотные куски: случайные попадания из живого конца тянут шаг в сторону
        good = near & (np.convolve(near.astype(float), np.ones(9) / 9, "same") > .95)
        good = good if good.sum() > 24 else near
        step, shift = np.polyfit(number[good], beats[good], 1)
    return float(step), float(shift)


def off(times, step, shift):
    """Насколько удары мимо щелчков, в долях шага: -0.5…0.5."""
    return ((np.asarray(times, float) - shift) / step + .5) % 1 - .5


def loose(beats, step):
    """Живой ли это кусок: шаг в нём ровный, но свой. Дроби от метронома (триоли, половины) — не свой темп."""
    gaps = np.diff(beats)
    if len(gaps) < 8:
        return False
    local = np.array([np.median(gaps[max(0, i - 3):i + 4]) for i in range(len(gaps))])
    if np.mean(np.abs(gaps / local - 1) < .1) < .75:
        return False
    if np.mean(np.abs(np.diff(np.log(gaps))) < .06) > .85 and np.ptp(local) > .08 * np.median(local):
        return True             # плавное замедление или ускорение
    ratio = float(np.median(gaps)) / step
    return min(abs(ratio / r - 1) for r in (1 / 3, 1 / 2, 2 / 3, 3 / 4, 1, 4 / 3, 3 / 2, 2, 3)) > .03


def steady(beats, downs, times):
    """Сетка по метроному: (доли, номера сильных долей) или None. times — обычная сетка fill().

    Куски, где нейросеть сбилась (тихое вступление, провал ударных), получают те же ровные доли;
    такты в них отсчитываются от ближайшего места, где счёт слышен."""
    found = click(beats)
    if not found:
        return None
    step, shift = found
    near = np.abs(off(beats, step, shift)) < CLOSE
    share = np.convolve(near.astype(float), np.ones(9), "same") / np.convolve(np.ones(len(near)), np.ones(9), "same")
    firm = share > .7
    first, last = beats[0], beats[-1]
    solid = beats[firm]
    # вступление и конец могут быть сыграны свободно: их темп не трогаем
    free_head = loose(beats[beats < solid[0]], step)
    free_tail = loose(beats[beats > solid[-1]], step)
    a = solid[0] if free_head else first
    b = solid[-1] if free_tail else last
    ticks = np.arange(np.ceil((a - shift) / step - .3), np.floor((b - shift) / step + .3) + 1)
    line = shift + ticks * step
    line = line[line >= 0]
    head = times[times < line[0] - .45 * step] if free_head else np.zeros(0)
    tail = times[times > line[-1] + .45 * step] if free_tail else np.zeros(0)
    out = np.concatenate([head, line, tail])
    heard = [t for t in downs if firm[int(np.argmin(np.abs(beats - t)))]]
    strong = {int(np.argmin(np.abs(out - t))) for t in heard}
    if len(strong) < 3:
        return None
    ordered = np.array(sorted(strong))
    sizes, votes = np.unique(np.diff(ordered), return_counts=True)
    size = int(sizes[votes.argmax()])
    if size not in SIZES:
        return None
    phase = np.bincount(ordered[(ordered >= len(head)) & (ordered < len(head) + len(line))] % size, minlength=size)
    if phase.max() >= .85 * phase.sum():        # счёт ни разу не сдвинулся: оговорки сети не в счёт
        strong = set(range(len(head) + (int(phase.argmax()) - len(head)) % size, len(head) + len(line), size))
    for i in range(len(head), len(head) + len(line)):       # где счёт не слышен — от ближайшего слышного
        if not firm[int(np.argmin(np.abs(beats - out[i])))]:
            anchor = int(ordered[np.argmin(np.abs(ordered - i))])
            if (i - anchor) % size == 0:
                strong.add(i)
    for t in downs:
        if t < line[0] - .45 * step or t > line[-1] + .45 * step:
            strong.add(int(np.argmin(np.abs(out - t))))
    return out, sorted(strong)


def grid(beats, downs):
    """(доли, номера начал тактов, долей в такте) или None, если опереться не на что."""
    beats = np.unique(np.asarray(beats, float))
    if len(beats) < 8 or len(downs) < 3:
        return None
    times = fill(lone(beats))
    strong = sorted({int(np.argmin(np.abs(times - t))) for t in downs})
    even = steady(beats, downs, times)
    if even:
        times, strong = even
    if len(strong) < 3:
        return None
    raw, votes = np.unique(np.diff(strong), return_counts=True)
    if not any(int(raw[votes.argmax()]) % size == 0 for size in SIZES):
        return None          # одиннадцать и прочее: такой счёт мы не ведём
    starts = barlines(len(times), strong)
    if len(starts) < 2:
        return None
    lengths, counts = np.unique(np.diff(starts), return_counts=True)
    size = int(lengths[counts.argmax()])
    if starts[1] - starts[0] > size and counts.max() > .8 * counts.sum():
        # первый такт-великан — это несколько обычных и затакт перед ними
        starts = list(range(starts[1] % size if starts[1] % size >= starts[0] else starts[0], starts[1], size)) + starts[1:]
        starts = sorted({s for s in starts if s >= 0})
    return times, starts, size
