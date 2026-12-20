"""Generación de imágenes nuevas con IA (una por escena, en cada reel)."""
import base64
import io
import os
import random
import time
import urllib.parse

import requests
from PIL import Image, ImageDraw, ImageFilter


class ProviderError(Exception):
    pass


def _openai(prompt, cfg):
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ProviderError("falta OPENAI_API_KEY")
    r = requests.post(
        "https://api.openai.com/v1/images/generations",
        headers={"Authorization": f"Bearer {key}"},
        json={
            "model": cfg["openai"]["model"],
            "prompt": prompt,
            "size": cfg["openai"]["size"],
            "quality": cfg["openai"]["quality"],
            "n": 1,
        },
        timeout=240,
    )
    if r.status_code != 200:
        raise ProviderError(f"OpenAI {r.status_code}: {r.text[:300]}")
    data = r.json()["data"][0]
    if data.get("b64_json"):
        raw = base64.b64decode(data["b64_json"])
    else:
        raw = requests.get(data["url"], timeout=120).content
    return Image.open(io.BytesIO(raw)).convert("RGB")


CF_NEURONS_ESTIMATE = {"flux-2-klein-9b": 1546, "flux-2-klein-4b": 157}


def _cloudflare(prompt, cfg, seed, log=print):
    acc = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    tok = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not acc or not tok:
        raise ProviderError("faltan CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN")
    c = cfg["cloudflare"]
    last = None
    for model in c["models"]:
        fields = {
            "prompt": (None, prompt),
            "width": (None, str(c["width"])),
            "height": (None, str(c["height"])),
            "seed": (None, str(seed % 2_147_483_647)),
        }
        if "klein-9b" in model and c.get("guidance"):
            fields["guidance"] = (None, str(c["guidance"]))
        for attempt in range(2):
            try:
                r = requests.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/{model}",
                    headers={"Authorization": f"Bearer {tok}"}, files=fields, timeout=180)
            except requests.RequestException as e:
                last = f"{model}: {e}"
                time.sleep(5)
                continue
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and ctype.startswith("image"):
                raw = r.content
            elif r.status_code == 200:
                res = r.json().get("result") or {}
                b64 = res.get("image") if isinstance(res, dict) else None
                if not b64:
                    last = f"{model}: respuesta sin imagen {str(r.text)[:200]}"
                    break
                raw = base64.b64decode(b64)
            else:
                last = f"{model}: HTTP {r.status_code} {r.text[:300]}"
                # cupo agotado: no sirve probar otro modelo, el cupo es el mismo
                if r.status_code == 429 or "allocation" in r.text.lower() or "4006" in r.text:
                    raise ProviderError("cupo diario de Cloudflare agotado → " + last)
                if r.status_code >= 500:
                    time.sleep(5)
                    continue
                break
            short = model.split("/")[-1]
            log(f"   Cloudflare {short} (~{CF_NEURONS_ESTIMATE.get(short, '?')} neuronas)")
            return Image.open(io.BytesIO(raw)).convert("RGB")
    raise ProviderError(f"Cloudflare falló: {last}")


def _pollinations(prompt, cfg, seed):
    p = cfg["pollinations"]
    url = (
        "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
        + f"?width={p['width']}&height={p['height']}&model={p['model']}&seed={seed}&nologo=true&enhance=false"
    )
    headers = {}
    if os.environ.get("POLLINATIONS_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["POLLINATIONS_TOKEN"]
    last = None
    for attempt in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=180)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                return Image.open(io.BytesIO(r.content)).convert("RGB")
            last = f"{r.status_code}: {r.text[:200]}"
        except requests.RequestException as e:
            last = str(e)
        time.sleep(5 * (attempt + 1))
    raise ProviderError(f"Pollinations falló: {last}")


def _placeholder(prompt, cfg, seed):
    """Imagen de prueba (no realista). Solo para ensayar sin conexión."""
    rng = random.Random(seed)
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    c1 = (rng.randint(20, 90), rng.randint(60, 140), rng.randint(120, 200))
    c2 = (rng.randint(150, 230), rng.randint(120, 200), rng.randint(60, 120))
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)))
    for _ in range(14):
        x, y, r = rng.randint(0, w), rng.randint(0, h), rng.randint(80, 320)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(min(255, v + 40) for v in c2))
    # Silueta simple de un split
    d.rounded_rectangle([190, 620, 890, 860], 40, fill=(240, 244, 248))
    d.rectangle([230, 800, 850, 815], fill=(200, 208, 216))
    return img.filter(ImageFilter.GaussianBlur(6))


def generate_image(prompt, cfg, seed, log=print):
    errors = []
    for name in cfg["image_providers"]:
        try:
            if name == "cloudflare":
                img = _cloudflare(prompt, cfg, seed, log)
            elif name == "openai":
                img = _openai(prompt, cfg)
            elif name == "pollinations":
                img = _pollinations(prompt, cfg, seed)
            elif name == "placeholder":
                img = _placeholder(prompt, cfg, seed)
            else:
                continue
            log(f"   imagen generada con: {name}")
            return img, name
        except ProviderError as e:
            errors.append(f"{name}: {e}")
            log(f"   {name} no disponible → {e}")
    raise RuntimeError("Ningún generador de imágenes funcionó:\n" + "\n".join(errors))
