"""Как сделан lovi/neural/erase.zip: графы ONNX сети PowerPaint (SD 1.5, inpainting) без весов.

Нужны torch, diffusers, transformers, onnx, safetensors — в саму программу они не входят. Веса
человек качает у авторов, программа раскладывает их по рецепту из архива (см. neural/erasenet.py).

  python tools/eraser_graphs.py ПАПКА_С_POWERPAINT lovi/neural/erase.zip"""
import gc
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import onnx
import torch
import torch.nn.functional as F
from diffusers import AutoencoderKL, UNet2DConditionModel
from onnx import TensorProto, helper
from safetensors.torch import load_file
from transformers import CLIPTextModel

torch.set_grad_enabled(False)
HOLE = {}


class Attention:
    """Внимание, которое умеет не смотреть внутрь дыры: материал берётся только с фона, поэтому на месте
    стёртого не вырастает новый предмет (мысль Attentive Eraser, arXiv 2412.12974)."""

    def __init__(self, name):
        self.guided = not name.startswith("down") and "attn1" in name

    def __call__(self, attn, h, encoder_hidden_states=None, attention_mask=None, temb=None, *a, **k):
        c = h if encoder_hidden_states is None else encoder_hidden_states
        b, n, width = (int(v) for v in h.shape)      # при записи графа размеры — числа, а не узлы
        cut = lambda t: t.view(b, -1, attn.heads, width // attn.heads).transpose(1, 2)
        q, key, v = cut(attn.to_q(h)), cut(attn.to_k(c)), cut(attn.to_v(c))
        score = q @ key.transpose(-1, -2) * attn.scale
        if self.guided:
            # номера точек считаются в самом графе: готовая таблица весила бы сто мегабайт
            place = torch.cumsum(torch.ones_like(score[0, 0, 0]).float(), 0)     # саму себя точка видеть должна, иначе вместо фона выходит муть
            others = (place.view(1, 1, n, 1) != place.view(1, 1, 1, n)).to(score.dtype)
            score = score - HOLE[n].to(score.dtype) * others
        out = (torch.softmax(score, -1) @ v).transpose(1, 2).reshape(b, n, -1)
        return attn.to_out[1](attn.to_out[0](out))


class Net(torch.nn.Module):
    def __init__(self, unet, words):
        super().__init__()
        self.unet = unet
        self.register_buffer("words", words)

    def forward(self, latent, step, hole, power):
        for size in (64, 32, 16, 8):
            m = F.avg_pool2d(hole, 64 // size) if size < 64 else hole
            HOLE[size * size] = (m.flatten() > .35).to(latent.dtype).view(1, 1, 1, -1) * power
        return self.unet(latent, step, encoder_hidden_states=self.words)[0]


class Encoder(torch.nn.Module):
    """Картинка → сжатое представление, сразу в масштабе сети."""

    def __init__(self, vae):
        super().__init__()
        self.vae = vae

    def forward(self, image):
        return self.vae.quant_conv(self.vae.encoder(image))[:, :4] * .18215


class Decoder(torch.nn.Module):
    def __init__(self, vae):
        super().__init__()
        self.vae = vae

    def forward(self, latent):
        return self.vae.decoder(self.vae.post_quant_conv(latent / .18215))


def words(folder):
    """Слова сети всегда одни: «P_ctxt» — продолжи окружение. Считаем их раз и кладём в граф."""
    text = CLIPTextModel.from_pretrained(folder / "text_encoder", variant="fp16", torch_dtype=torch.float32)
    ids = [49406, *range(49408, 49418)]
    return text(torch.tensor([ids + [49407] * (77 - len(ids))]))[0]


def pour(unet, lora):
    """LCM-LoRA: та же сеть за 6 шагов вместо 45."""
    names = {name.replace(".", "_"): module for name, module in unet.named_modules()}
    table = {}
    full = {id(m): n for n, m in unet.named_modules()}
    for key in [k for k in lora if k.endswith(".lora_down.weight")]:
        base = key[:-len(".lora_down.weight")]
        module = names[base.removeprefix("lora_unet_")]
        down, up = lora[key].float(), lora[base + ".lora_up.weight"].float()
        module.weight.data += ((up.flatten(1) @ down.flatten(1)).reshape(module.weight.shape)
                               * (float(lora[base + ".alpha"]) / down.shape[0])).to(module.weight.dtype)
        table[full[id(module)]] = base
    return table


def graph(net, half, recipe, part, names, feed, phrase=None):
    """Граф без весов: они остаются входами с именами слоёв, а мы превращаем входы в ссылки на файл."""
    kind = torch.float16 if half else torch.float32
    net = net.to(kind)
    feed = tuple(v if name == "step" else v.to(kind) for name, v in zip(names, feed))
    out = io.BytesIO()
    torch.onnx.export(net, feed, out, input_names=list(names), output_names=["out"],
                      opset_version=17, dynamo=False, export_params=False, do_constant_folding=False)
    model = onnx.load_from_string(out.getvalue())
    inputs, casts = list(model.graph.input), []
    del model.graph.input[:]
    for item in inputs:
        if item.name in names:
            model.graph.input.append(item)
            continue
        dims = [d.dim_value for d in item.type.tensor_type.shape.dim]
        if item.name.endswith("words"):
            value = phrase.numpy().astype(np.float16 if half else np.float32)
            model.graph.initializer.append(onnx.numpy_helper.from_array(value, item.name))
            continue
        name, length = item.name.removeprefix("unet.").removeprefix("vae."), int(np.prod(dims)) * 2
        if name not in recipe:
            start = max((a + b for a, b in recipe.values()), default=0)
            recipe[name] = (-(-start // 64) * 64, length)
        made = model.graph.initializer.add(name=item.name if half else item.name + "_16", data_type=TensorProto.FLOAT16, dims=dims,
                                           data_location=TensorProto.EXTERNAL)
        for k, v in (("location", f"erase-{part}.data"), ("offset", str(recipe[name][0])), ("length", str(length))):
            made.external_data.add(key=k, value=v)
        if not half:                        # процессор считает в 32 битах: веса расширяются при открытии
            casts.append(helper.make_node("Cast", [item.name + "_16"], [item.name], to=TensorProto.FLOAT))
    nodes = list(model.graph.node)
    del model.graph.node[:]
    model.graph.node.extend(casts + nodes)
    return model.SerializeToString()


def main(folder, target):
    folder, made = Path(folder), {}
    vae = AutoencoderKL.from_pretrained(folder / "vae", variant="fp16", torch_dtype=torch.float32).eval()
    for part, net, name, feed in (("encoder", Encoder(vae), "image", torch.randn(1, 3, 512, 512)),
                                  ("decoder", Decoder(vae), "latent", torch.randn(1, 4, 64, 64))):
        recipe = {}
        for kind, half in ((".onnx", True), ("-cpu.onnx", False)):
            made[part + kind] = graph(net, half, recipe, part, (name,), (feed,))
        made[part + ".json"] = json.dumps([[a, b, key, False] for key, (a, b) in recipe.items()]).encode()
    del vae
    phrase = words(folder)
    gc.collect()
    unet = UNet2DConditionModel.from_pretrained(folder / "unet", variant="fp16", torch_dtype=torch.float16)
    table = pour(unet, load_file(folder / "lcm.safetensors"))
    unet.set_attn_processor({name: Attention(name) for name in unet.attn_processors})
    net, recipe = Net(unet, phrase).eval(), {}
    hole = torch.zeros(1, 1, 64, 64)
    hole[..., 20:40, 20:40] = 1
    names, feed = ("latent", "step", "hole", "power"), (torch.randn(1, 9, 64, 64), torch.tensor([499.0]), hole, torch.tensor([30.0]))
    for kind, half in ((".onnx", True), ("-cpu.onnx", False)):
        made["unet" + kind] = graph(net, half, recipe, "unet", names, feed, phrase)
    made["unet.json"] = json.dumps([[a, b, name, False] for name, (a, b) in recipe.items()]).encode()
    made["lora.json"] = json.dumps(table).encode()
    print("не легло:", set(unet.state_dict()) - set(recipe))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as box:
        for name, body in made.items():
            box.writestr(name, body)
            print(name, len(body))


if __name__ == "__main__":
    main(*sys.argv[1:])
