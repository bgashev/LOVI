import time, os, sys, numpy as np, torch, torch.nn.functional as F
from net import *; from fill import ring, N; from gen import order, Maker, W, H
torch.set_num_threads(2); torch.manual_seed(1); r = np.random.default_rng(3)
MIN = float(sys.argv[1]); BATCH = 32
X, P, S, M = ring("r+")
g = Maker(9999); V = [g.one() for _ in range(320)]
vx = torch.tensor(np.stack([v[0] for v in V])).permute(0, 3, 1, 2).float() / 255; vp = np.stack([v[1] for v in V]); vs = np.array([v[2] for v in V])
net = Net().to(memory_format=torch.channels_last); print("веса", sum(p.numel() for p in net.parameters()))
opt = torch.optim.AdamW(net.parameters(), 3e-3, weight_decay=2e-2); ema = {k: v.clone() for k, v in net.state_dict().items()}
yy, xx = torch.meshgrid(torch.arange(64.), torch.arange(48.), indexing="ij")
def test():
    now = {k: v.clone() for k, v in net.state_dict().items()}; net.load_state_dict(ema); net.eval()
    with torch.no_grad(): outs = [net(vx[i:i + 40]) for i in range(0, 320, 40)]
    maps, say = torch.cat([o[0] for o in outs]), torch.cat([o[1] for o in outs]); q, sure = corners(maps); e = np.linalg.norm(q.numpy() - vp, axis=-1).max(1)[vs == 1]
    print(f"  худший угол: медиана {np.median(e):.2f}, 90% {np.percentile(e, 90):.2f}; <3 точек {np.mean(e < 3):.3f}; есть лист {((say[:, 0] > 0).numpy() == (vs > 0)).mean():.3f}", flush=True)
    torch.save(ema, "net.pt"); net.load_state_dict(now); net.train()
t0 = time.time(); step = 0; hist = []
while True:
    try: have = min(N, 2 * min(int(open(f"/tmp/n{k}").read()) // 2 for k in (0, 1)))
    except (ValueError, OSError): time.sleep(.05); continue
    if have < 1500: time.sleep(3); t0 = time.time(); continue
    part = (time.time() - t0) / 60 / MIN
    if part >= 1: break
    lr = 3e-3 * min(1, step / 300 + .02) * (.5 + .5 * np.cos(np.pi * part)) + 1e-5
    for o in opt.param_groups: o["lr"] = lr
    i = r.integers(0, have, BATCH); x, p, s, m = X[i].astype(np.float32) / 255, P[i].copy(), S[i].astype(int), M[i].astype(np.float32) / 255
    for n in range(BATCH):
        if r.random() < .5:
            x[n], m[n] = x[n][:, ::-1].copy(), m[n][:, ::-1].copy()
            if s[n]: p[n, :, 0] = W - 1 - p[n, :, 0]; p[n] = order(p[n])
        pad = np.abs(x[n] - 114 / 255).max(-1, keepdims=True) < .001; x[n] = np.where(pad, x[n], np.clip(x[n] * r.uniform(.88, 1.12, 3) * r.uniform(.8, 1.15) + r.uniform(-.04, .04), 0, 1))
    x = torch.from_numpy(x).permute(0, 3, 1, 2).to(memory_format=torch.channels_last); c = (torch.from_numpy(p) - 1.5) / 4; s = torch.from_numpy(s); m = torch.from_numpy(m)
    maps, say = net(x); there, full = (s > 0).float(), (s == 1).float()
    d2 = (xx - c[..., 0, None, None]) ** 2 + (yy - c[..., 1, None, None]) ** 2; aim = torch.exp(-d2 / 1.6).flatten(2); ok = ((c[..., 0] >= 0) & (c[..., 0] <= 47) & (c[..., 1] >= 0) & (c[..., 1] <= 63)).float() * there[:, None]
    aim = aim / aim.sum(-1, keepdim=True).clamp_min(1e-6); lp = maps[:, :4].flatten(2).log_softmax(-1)
    heat = (-(aim * lp).sum(-1) * ok).sum() / ok.sum()
    near = (d2.flatten(2) < 10).float(); q = lp.exp() * near; z = q.sum(-1).clamp_min(1e-4)
    at = torch.stack([(q * xx.flatten()).sum(-1) / z, (q * yy.flatten()).sum(-1) / z], -1); shift = (F.smooth_l1_loss(at, c, reduction="none", beta=.2).sum(-1) * ok).sum() / ok.sum()
    e = (F.max_pool2d(m[:, None], 3, 1, 1) + F.max_pool2d(-m[:, None], 3, 1, 1))[:, 0]
    area = F.binary_cross_entropy_with_logits(maps[:, 4], m); edge = F.binary_cross_entropy_with_logits(maps[:, 5], e, pos_weight=torch.tensor(3.))
    word = F.binary_cross_entropy_with_logits(say[:, 0], there) + (F.binary_cross_entropy_with_logits(say[:, 1], full, reduction="none") * there).mean()
    loss = heat + 1.5 * shift + area + .5 * edge + .3 * word
    opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(), 5); opt.step(); step += 1
    k = min(.998, (1 + step) / (10 + step))
    for n, v in net.state_dict().items(): ema[n] = ema[n] * k + v * (1 - k) if v.dtype.is_floating_point else v.clone()
    hist.append([v.item() for v in (heat, shift, area, word)])
    if step % 200 == 0: print(f"{step} {(time.time() - t0) / 60:.1f} мин, запас {have}: " + " ".join(f"{v:.3f}" for v in np.mean(hist[-200:], 0)), flush=True)
    if step % 800 == 0: test()
test(); print("готово", flush=True)
