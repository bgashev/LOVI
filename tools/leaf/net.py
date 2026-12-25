import torch, torch.nn as nn, torch.nn.functional as F
def cb(a, b, k, s=1, g=1): return nn.Sequential(nn.Conv2d(a, b, k, s, k // 2, groups=g, bias=False), nn.BatchNorm2d(b))
class Sep(nn.Module):
    def __init__(s, a, b, step=1, k=3):
        super().__init__(); s.dw, s.pw, s.same = cb(a, a, k, step, a), cb(a, b, 1), a == b and step == 1
    def forward(s, x):
        y = F.relu(s.pw(F.relu(s.dw(x)))); return x + y if s.same else y
class Net(nn.Module):
    """Вход 3×256×192 (0…1), выход: 6 карт 64×48 (4 угла, лист, край) и 2 числа (лист есть, лист влез)."""
    def __init__(s):
        super().__init__()
        s.stem = cb(3, 16, 3, 2)
        s.a = nn.Sequential(Sep(16, 32, 2), Sep(32, 32))
        s.b = nn.Sequential(Sep(32, 64, 2), Sep(64, 64), Sep(64, 64))
        s.c = nn.Sequential(Sep(64, 112, 2), Sep(112, 112, k=5), Sep(112, 112, k=5))
        s.d = nn.Sequential(Sep(112, 144, 2), Sep(144, 144, k=5), Sep(144, 144, k=5))
        s.ld, s.lc, s.lb, s.la = nn.Conv2d(144, 64, 1), nn.Conv2d(112, 64, 1), nn.Conv2d(64, 48, 1), nn.Conv2d(32, 40, 1)
        s.uc, s.ub, s.ua = Sep(64, 48, k=5), Sep(48, 40, k=5), nn.Sequential(Sep(40, 40, k=5), Sep(40, 40, k=5))
        s.maps, s.say = nn.Conv2d(40, 6, 1), nn.Linear(144, 2)
    def forward(s, x):
        up = lambda v: F.interpolate(v, scale_factor=2, mode="nearest")
        a = s.a(F.relu(s.stem(x))); b = s.b(a); c = s.c(b); d = s.d(c)
        y = s.uc(up(s.ld(d)) + s.lc(c)); y = s.ub(up(y) + s.lb(b)); y = s.ua(up(y) + s.la(a))
        return s.maps(y), s.say(d.mean((2, 3)))
def corners(maps, reach=2):
    """Место углов в точках входа и уверенность каждого."""
    n, _, h, w = maps.shape; p = maps[:, :4].flatten(2).softmax(-1); top = p.argmax(-1); ty, tx = top // w, top % w
    yy, xx = torch.meshgrid(torch.arange(h), torch.arange(w), indexing="ij"); yy, xx = yy.flatten().to(maps), xx.flatten().to(maps)
    near = ((yy - ty[..., None]).abs() <= reach) & ((xx - tx[..., None]).abs() <= reach); q = p * near; m = q.sum(-1)
    return torch.stack([(q * xx).sum(-1) / m, (q * yy).sum(-1) / m], -1) * 4 + 1.5, m
