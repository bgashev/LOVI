"""net.pt → lovi/omr/leaf.onnx (компьютер) и lovi/omr/leaf.bin (телефон: программа wasm и веса половинной точности).

Запуск: python tools/leaf/export.py <net.pt>; нужны torch, onnx, ziglang."""
import os, struct, subprocess, sys
import numpy as np, torch
from net import Net
HERE = os.path.dirname(os.path.abspath(__file__)); HOME = os.path.join(HERE, "..", "..", "lovi", "omr")

def fused(conv, norm):
    k = norm.weight / torch.sqrt(norm.running_var + norm.eps)
    return (conv.weight * k[:, None, None, None]).detach().numpy(), (norm.bias - norm.running_mean * k).detach().numpy()
def eights(m, b):                       # [out][in] → [out/8][in][8]; недостающие выходы — нули
    o = -len(m) % 8; m, b = np.concatenate([m, np.zeros((o, m.shape[1]))]), np.concatenate([b, np.zeros(o)])
    return [m.reshape(-1, 8, m.shape[1]).transpose(0, 2, 1).ravel(), b]
def plain(conv): return eights(conv.weight.detach().numpy()[:, :, 0, 0], conv.bias.detach().numpy())
def sep(block):
    m, b = fused(*block.dw); one = [m[:, 0].transpose(1, 2, 0).ravel(), b]
    m, b = fused(*block.pw); return one + eights(m[:, :, 0, 0], b)
def flat(net):
    m, b = fused(*net.stem); out = eights(m.transpose(0, 2, 3, 1).reshape(len(m), -1), b)
    for part in (net.a, net.b, net.c, net.d):
        for block in part: out += sep(block)
    out += plain(net.ld) + plain(net.lc) + sep(net.uc) + plain(net.lb) + sep(net.ub) + plain(net.la) + sep(net.ua[0]) + sep(net.ua[1]) + plain(net.maps)
    return np.concatenate(out + [net.say.weight.detach().numpy().ravel(), net.say.bias.detach().numpy()])

if __name__ == "__main__":
    net = Net()
    if len(sys.argv) > 1: net.load_state_dict(torch.load(sys.argv[1]))
    net.eval(); w = flat(net)
    subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "wasm32-freestanding", "-O3", "-msimd128", "-mbulk-memory", "-nostdlib", "-s", "-Wl,--no-entry", "-o", "/tmp/leaf.wasm", os.path.join(HERE, "leaf.c")], check=True)
    code = open("/tmp/leaf.wasm", "rb").read()
    with open(os.path.join(HOME, "leaf.bin"), "wb") as file: file.write(struct.pack("<I", len(code)) + code + w.astype("<f2").tobytes())
    torch.onnx.export(net, (torch.zeros(1, 3, 256, 192),), os.path.join(HOME, "leaf.onnx"), input_names=["x"], output_names=["maps", "say"], dynamo=False, opset_version=17)
    print("чисел", len(w), "wasm", len(code), "байт;", {n: os.path.getsize(os.path.join(HOME, n)) for n in ("leaf.bin", "leaf.onnx")})
