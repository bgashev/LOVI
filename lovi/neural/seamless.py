"""Как спрятать шов между фото и заплаткой.

Нейросеть рисует заплатку в маленьком окне: цвет чуть уходит, нет зерна, а по краю остаётся
линия. Поэтому заплатка не вставляется как есть:
1. по кольцу вокруг дыры берём разницу «родное минус заплатка» и плавно продолжаем её внутрь:
   на краю заплатка совпадает с фото по цвету и свету (то же делает Пуассон, но без решателя);
2. зерно: считаем шум фото рядом и добавляем заплатке столько же, чтобы она не была гладкой;
3. кромка размывается широко, и цвета на ней уже совпадают, поэтому границы не видно.
Всё низкочастотное считается на уменьшенной копии: быстро и не жрёт память на больших фото."""
from ..lazynp import np
from PIL import Image

WORK = 512        # по какой стороне считаем поправку цвета


def box(a, r):
    """Среднее в окне (2r+1) по обеим осям, края продолжены."""
    for axis in (0, 1):
        pad = [(0, 0)] * a.ndim
        pad[axis] = (r + 1, r)
        total = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float64)
        size = 2 * r + 1
        head = [slice(None)] * a.ndim
        tail = [slice(None)] * a.ndim
        head[axis], tail[axis] = slice(size, None), slice(0, -size)
        a = ((total[tuple(head)] - total[tuple(tail)]) / size).astype(np.float32)
    return a


def blur(a, sigma):
    """Три прохода окна ≈ гауссиан."""
    r = max(1, int(round(sigma * 1.2)))
    for _ in range(3):
        a = box(a, r)
    return a


def lift(a, size):
    """Увеличить карту (h, w[, 3]) до size=(ширина, высота), плавно."""
    if a.shape[1] == size[0] and a.shape[0] == size[1]:
        return a
    if a.ndim == 2:
        return np.asarray(Image.fromarray(a, "F").resize(size, Image.BILINEAR), np.float32)
    return np.stack([lift(a[..., i], size) for i in range(a.shape[2])], axis=-1)


def shrink(a, size):
    if a.ndim == 2:
        return np.asarray(Image.fromarray(a.astype(np.float32), "F").resize(size, Image.BOX), np.float32)
    return np.stack([shrink(a[..., i], size) for i in range(a.shape[2])], axis=-1)


def field(orig, patch, hole):
    """Поправка цвета для заплатки и мягкая маска на уменьшенной копии (orig, patch float, hole 0..1)."""
    h, w = hole.shape
    side = max(h, w)
    ring_w = max(3, int(side * .05))
    near = box(hole, ring_w) > 0
    ring = (near & (hole < .5)).astype(np.float32)
    diff = (orig - patch) * ring[..., None]
    small, large = max(2.0, ring_w / 2), side * .2
    ds, dl = blur(ring, small), blur(ring, large)
    cs = blur(diff, small) / np.maximum(ds, 1e-4)[..., None]
    cl = blur(diff, large) / np.maximum(dl, 1e-4)[..., None]
    near_edge = np.clip(ds / .3, 0, 1)[..., None]       # у кромки верим близкому кольцу
    corr = cl + (cs - cl) * near_edge
    alpha = np.clip(blur(hole, max(1.5, side * .012)) * 1.6, 0, 1)
    return corr.astype(np.float32), alpha.astype(np.float32)


def blend(orig, patch, hole):
    """orig, patch: uint8 (h, w, 3); hole: uint8 (h, w), 255 — заплатка. → uint8 (h, w, 3)."""
    ys, xs = np.nonzero(hole > 20)
    if not len(ys):
        return orig.copy()
    h, w = hole.shape
    side = max(ys.max() - ys.min(), xs.max() - xs.min()) + 1
    pad = max(16, int(side * .5))
    top, bottom = max(0, ys.min() - pad), min(h, ys.max() + 1 + pad)
    left, right = max(0, xs.min() - pad), min(w, xs.max() + 1 + pad)
    o = orig[top:bottom, left:right].astype(np.float32)
    p = patch[top:bottom, left:right].astype(np.float32)
    m = (hole[top:bottom, left:right] > 20).astype(np.float32)
    ch, cw = m.shape
    k = min(1.0, WORK / max(ch, cw))
    low = (max(8, round(cw * k)), max(8, round(ch * k)))
    corr, alpha = field(shrink(o, low), shrink(p, low), shrink(m, low))
    corr, alpha = lift(corr, (cw, ch)), lift(alpha, (cw, ch))
    fixed = np.clip(p + corr, 0, 255)
    fixed = grain(o, fixed, m)
    alpha = np.where(blur(m, 2) > .98, 1.0, alpha).astype(np.float32)   # в глубине дыры — только заплатка
    result = orig.copy()
    mixed = o * (1 - alpha[..., None]) + fixed * alpha[..., None]
    result[top:bottom, left:right] = np.clip(mixed + .5, 0, 255).astype(np.uint8)
    return result


def grain(orig, fixed, hole):
    """Добавить заплатке столько мелкого шума, сколько его в фото рядом."""
    ring = (box(hole, max(3, int(max(hole.shape) * .08))) > 0) & (hole < .5)
    inside = hole > .5
    if ring.sum() < 80 or inside.sum() < 80:
        return fixed
    fine_o = orig - blur(orig, 1.2)
    fine_p = fixed - blur(fixed, 1.2)
    want = float(fine_o[ring].std())
    have = float(fine_p[inside].std())
    extra = min(want, float(np.sqrt(max(0.0, want ** 2 - have ** 2))))
    if extra < .4:
        return fixed
    rng = np.random.default_rng(int(inside.sum()) % 2 ** 31)
    mono = rng.normal(0, 1, hole.shape).astype(np.float32)
    colour = rng.normal(0, 1, fixed.shape).astype(np.float32)
    noise = (mono[..., None] * .8 + colour * .35) * extra
    return np.clip(fixed + noise * blur(hole, 1.5)[..., None], 0, 255)
