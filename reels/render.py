"""Arma el video vertical (1080x1920) con efecto Ken Burns, textos animados y placa final."""
import math
import random
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import ASSETS

# ───────────────────────── tipografías ─────────────────────────
_SYSTEM_FONTS = {
    "black": [
        "/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "bold": [
        "/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
}
_WEIGHT_NAMES = {"black": ["ExtraBold", "Black", "Bold"], "bold": ["SemiBold", "Bold"]}
_LOCAL = {"black": ["*ExtraBold*.ttf", "*Black*.ttf", "*Bold*.ttf"], "bold": ["*SemiBold*.ttf", "*Bold*.ttf"]}
_cache = {}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key in _cache:
        return _cache[key]
    candidates = []
    for pat in _LOCAL[kind]:
        candidates += sorted((ASSETS / "fonts").glob(pat))
    candidates += [Path(p) for p in _SYSTEM_FONTS[kind]]
    for path in candidates:
        if not Path(path).exists():
            continue
        f = ImageFont.truetype(str(path), size)
        if "[wght]" in str(path):
            for wn in _WEIGHT_NAMES[kind]:
                try:
                    f.set_variation_by_name(wn)
                    break
                except Exception:
                    continue
        _cache[key] = f
        return f
    f = ImageFont.load_default(size)
    _cache[key] = f
    return f


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def wrap(text, fnt, max_w, draw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=fnt) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ease_out_back(t):
    t = max(0.0, min(1.0, t))
    c1, c3 = 1.4, 2.4
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


# ───────────────────────── capas RGBA ─────────────────────────
class Layer:
    """Capa RGBA pre-multiplicada lista para componer rápido."""

    def __init__(self, img: Image.Image, x=0, y=0):
        a = np.asarray(img.convert("RGBA"))
        self.rgb = a[..., :3].astype(np.uint16)
        self.alpha = a[..., 3].astype(np.uint16)
        self.x, self.y = x, y
        self.h, self.w = self.alpha.shape

    def draw(self, frame, opacity=1.0, dx=0, dy=0, scale=1.0):
        rgb, alpha = self.rgb, self.alpha
        h, w = self.h, self.w
        x, y = self.x + dx, self.y + dy
        if scale != 1.0:
            nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
            rgb = cv2.resize(rgb.astype(np.uint8), (nw, nh), interpolation=cv2.INTER_LINEAR).astype(np.uint16)
            alpha = cv2.resize(alpha.astype(np.uint8), (nw, nh), interpolation=cv2.INTER_LINEAR).astype(np.uint16)
            x, y = x + (w - nw) // 2, y + (h - nh) // 2
            w, h = nw, nh
        H, W = frame.shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if x0 >= x1 or y0 >= y1 or opacity <= 0:
            return
        sub_rgb = rgb[y0 - y:y1 - y, x0 - x:x1 - x]
        a = alpha[y0 - y:y1 - y, x0 - x:x1 - x]
        if opacity < 1:
            a = (a * int(opacity * 255)) // 255
        a3 = a[..., None]
        region = frame[y0:y1, x0:x1].astype(np.uint16)
        frame[y0:y1, x0:x1] = ((sub_rgb * a3 + region * (255 - a3)) // 255).astype(np.uint8)


def cover(img: Image.Image, w, h):
    s = max(w / img.width, h / img.height)
    img = img.resize((math.ceil(img.width * s), math.ceil(img.height * s)), Image.LANCZOS)
    l, t = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((l, t, l + w, t + h))


def pill(text, fnt, fg, bg, pad_x=34, pad_y=18, radius=None):
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    bbox = d.textbbox((0, 0), text, font=fnt)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    w, h = tw + 2 * pad_x, th + 2 * pad_y
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(im)
    dd.rounded_rectangle([0, 0, w - 1, h - 1], radius or h // 2, fill=bg)
    dd.text((pad_x - bbox[0], pad_y - bbox[1]), text, font=fnt, fill=fg)
    return im


def phone_icon(size, color):
    """Ícono de teléfono dibujado (no depende de emojis)."""
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = s // 7
    d.arc([s * 0.12, s * 0.12, s * 0.88, s * 0.88], 100, 260, fill=color, width=w)
    d.rounded_rectangle([s * 0.14, s * 0.08, s * 0.42, s * 0.30], s // 14, fill=color)
    d.rounded_rectangle([s * 0.14, s * 0.70, s * 0.42, s * 0.92], s // 14, fill=color)
    im = im.rotate(-35, resample=Image.BICUBIC)
    return im.resize((size, size), Image.LANCZOS)


def load_logo(max_w, max_h):
    for p in sorted((ASSETS / "logo").glob("*.png")):
        lg = Image.open(p).convert("RGBA")
        lg.thumbnail((max_w, max_h), Image.LANCZOS)
        return lg
    return None


# ───────────────────────── escenas ─────────────────────────
class PhotoScene:
    def __init__(self, img, text, duration, W, H, pal, brand, zone, rng, is_hook):
        self.W, self.H, self.duration = W, H, duration
        self.margin = 1.16
        self.src = np.asarray(cover(img, int(W * self.margin), int(H * self.margin)))
        self.zoom_in = rng.random() < 0.6
        self.pan = (rng.uniform(-1, 1), rng.uniform(-1, 1)), (rng.uniform(-1, 1), rng.uniform(-1, 1))
        self.static = Layer(self._static_layer(pal, brand, zone))
        self.head = self._headline(text, pal, is_hook)
        self.anim = rng.choice(["up", "left", "pop"])

    def _static_layer(self, pal, brand, zone):
        W, H = self.W, self.H
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        g = np.zeros((H, W, 4), np.uint8)
        dark = hex2rgb(pal["dark"])
        g[..., :3] = dark
        ys = np.arange(H)
        top = np.clip(1 - ys / 520, 0, 1) * 170
        bot = np.clip((ys - (H - 900)) / 900, 0, 1) ** 1.3 * 235
        g[..., 3] = np.maximum(top, bot).astype(np.uint8)[:, None]
        im = Image.alpha_composite(im, Image.fromarray(g, "RGBA"))

        # insignia superior
        badge = pill(f"{brand['name']}  ·  TUCUMÁN", font("black", 40), (255, 255, 255, 255),
                     hex2rgb(pal["primary"]) + (235,))
        logo = load_logo(150, 150)
        y = 110
        if logo:
            im.alpha_composite(logo, ((W - logo.width) // 2, y))
            y += logo.height + 20
        im.alpha_composite(badge, ((W - badge.width) // 2, y))

        # barra inferior con teléfono
        fbig = font("black", 78)
        icon = phone_icon(76, hex2rgb(pal["dark"]) + (255,))
        d = ImageDraw.Draw(im)
        tw = d.textlength(brand["phone_display"], font=fbig)
        bw, bh = int(tw + icon.width + 120), 130
        bx, by = (W - bw) // 2, H - 330
        bar = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bar)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], bh // 2, fill=hex2rgb(pal["accent"]) + (255,))
        bar.alpha_composite(icon, (40, (bh - icon.height) // 2))
        bb = bd.textbbox((0, 0), brand["phone_display"], font=fbig)
        bd.text((40 + icon.width + 30 - bb[0], (bh - (bb[3] - bb[1])) // 2 - bb[1]),
                brand["phone_display"], font=fbig, fill=hex2rgb(pal["dark"]))
        im.alpha_composite(bar, (bx, by))
        sub = f"Llamadas y WhatsApp · {zone}"
        fs = font("bold", 38)
        sw = d.textlength(sub, font=fs)
        d.text(((W - sw) / 2, by + bh + 26), sub, font=fs, fill=(255, 255, 255, 235))
        return im

    def _headline(self, text, pal, is_hook):
        W = self.W
        max_w = W - 160
        size = 96 if is_hook else 84
        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        while True:
            f = font("black", size)
            lines = wrap(text, f, max_w - 60, tmp)
            if len(lines) <= 3 or size <= 56:
                break
            size -= 6
        if is_hook:
            bg, fg = hex2rgb(pal["accent"]) + (255,), hex2rgb(pal["dark"]) + (255,)
        else:
            bg, fg = (255, 255, 255, 245), hex2rgb(pal["dark"]) + (255,)
        rows = [pill(ln, f, fg, bg, pad_x=30, pad_y=16, radius=22) for ln in lines]
        gap = 10
        h = sum(r.height for r in rows) + gap * (len(rows) - 1)
        w = max(r.width for r in rows)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        y = 0
        for r in rows:
            im.alpha_composite(r, ((w - r.width) // 2, y))
            y += r.height + gap
        # sombra suave
        sh = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
        sh.alpha_composite(Image.fromarray(np.dstack([np.zeros((h, w, 3), np.uint8),
                                                       (np.asarray(im)[..., 3] * 0.55).astype(np.uint8)]), "RGBA"),
                           (40, 52))
        sh = sh.filter(ImageFilter.GaussianBlur(18))
        sh.alpha_composite(im, (40, 40))
        return Layer(sh, (W - sh.width) // 2, self.H - 640 - sh.height)

    def frame(self, t):
        W, H = self.W, self.H
        p = ease(t / self.duration)
        m = self.margin
        k = (m - (m - 1) * p) if self.zoom_in else (1 + (m - 1) * p)  # tamaño del recorte relativo
        cw, ch = W * k, H * k
        Ws, Hs = self.src.shape[1], self.src.shape[0]
        (ax, ay), (bx, by) = self.pan
        px, py = ax + (bx - ax) * p, ay + (by - ay) * p
        cx = Ws / 2 + px * (Ws - cw) / 2
        cy = Hs / 2 + py * (Hs - ch) / 2
        s = 1 / k
        M = np.float32([[s, 0, W / 2 - s * cx], [0, s, H / 2 - s * cy]])
        fr = cv2.warpAffine(self.src, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        self.static.draw(fr)
        a = ease((t - 0.05) / 0.3)
        if self.anim == "up":
            self.head.draw(fr, a, dy=int((1 - a) * 90))
        elif self.anim == "left":
            self.head.draw(fr, a, dx=int((1 - a) * 160))
        else:
            sc = 0.6 + 0.4 * ease_out_back((t - 0.05) / 0.35) if t > 0.05 else 0.6
            self.head.draw(fr, a, scale=sc)
        return fr


class CTAScene:
    def __init__(self, bg_img, duration, W, H, pal, brand, cta_line, zones):
        self.W, self.H, self.duration = W, H, duration
        bg = cover(bg_img, W, H).filter(ImageFilter.GaussianBlur(28))
        base = np.asarray(bg).astype(np.uint16)
        dark = np.array(hex2rgb(pal["dark"]), np.uint16)
        self.bg = ((base * 70 + dark * 185) // 255).astype(np.uint8)
        acc, prim, white = hex2rgb(pal["accent"]), hex2rgb(pal["primary"]), (255, 255, 255)
        dk = hex2rgb(pal["dark"])

        logo = load_logo(320, 260)
        y = 330
        self.items = []
        if logo:
            self.items.append(Layer(logo, (W - logo.width) // 2, y - 60))
            y += logo.height - 20
        title = pill(brand["name"], font("black", 104), white + (255,), prim + (255,), pad_x=50, pad_y=26, radius=34)
        self.items.append(Layer(title, (W - title.width) // 2, y)); y += title.height + 40

        sub = self._text_block(brand["tagline"] + " en Tucumán", font("bold", 50), white, W - 180)
        self.items.append(Layer(sub, (W - sub.width) // 2, y)); y += sub.height + 110

        cta = self._text_block(cta_line, font("black", 66), acc, W - 160)
        self.items.append(Layer(cta, (W - cta.width) // 2, y)); y += cta.height + 50

        icon = phone_icon(110, dk + (255,))
        fp = font("black", 112)
        tw = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(brand["phone_display"], font=fp)
        bw, bh = int(tw + icon.width + 150), 190
        ph = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        d = ImageDraw.Draw(ph)
        d.rounded_rectangle([0, 0, bw - 1, bh - 1], bh // 2, fill=acc + (255,))
        ph.alpha_composite(icon, (50, (bh - icon.height) // 2))
        bb = d.textbbox((0, 0), brand["phone_display"], font=fp)
        d.text((50 + icon.width + 40 - bb[0], (bh - (bb[3] - bb[1])) // 2 - bb[1]), brand["phone_display"], font=fp, fill=dk)
        self.phone = Layer(ph, (W - bw) // 2, y); y += bh + 40

        wa = self._text_block("Llamadas y WhatsApp", font("bold", 46), white, W - 160)
        self.items.append(Layer(wa, (W - wa.width) // 2, y)); y += wa.height + 110

        zl = self._text_block("📍 " + " · ".join(zones), font("bold", 38), (220, 230, 240), W - 200, center=True)
        self.items.append(Layer(zl, (W - zl.width) // 2, min(y, H - 260)))

    @staticmethod
    def _text_block(text, fnt, color, max_w, center=True):
        d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        text = text.replace("📍 ", "")  # sin emojis: la fuente no los trae
        lines = wrap(text, fnt, max_w, d)
        asc, desc = fnt.getmetrics()
        lh = asc + desc + 8
        w = int(max(d.textlength(l, font=fnt) for l in lines)) + 10
        im = Image.new("RGBA", (w, lh * len(lines)), (0, 0, 0, 0))
        dd = ImageDraw.Draw(im)
        for i, l in enumerate(lines):
            lw = dd.textlength(l, font=fnt)
            dd.text(((w - lw) / 2 if center else 0, i * lh), l, font=fnt, fill=color + (255,))
        return im

    def frame(self, t):
        fr = self.bg.copy()
        n = len(self.items)
        for i, it in enumerate(self.items):
            a = ease((t - 0.05 - i * 0.07) / 0.25)
            it.draw(fr, a, dy=int((1 - a) * 50))
        a = ease((t - 0.2) / 0.25)
        pulse = 1 + 0.05 * math.sin(max(0, t - 0.6) * 7.0) if t > 0.6 else ease_out_back((t - 0.2) / 0.4) * 0.4 + 0.6
        self.phone.draw(fr, a, scale=pulse if t > 0.2 else 0.6)
        return fr


# ───────────────────────── render final ─────────────────────────
LEAD, TAIL, TAIL_CTA = 0.15, 0.25, 0.45


def escena_duraciones(n_fotos, settings, voz=None):
    """Duración de cada escena según lo que dura la voz, con el total entre min_total y max_total."""
    v = settings["video"]
    cf = v["crossfade_seconds"]
    durs = []
    for i in range(n_fotos + 1):
        cta = i == n_fotos
        if voz:
            d = max(1.6, LEAD + voz[i][1] + (TAIL_CTA if cta else TAIL))
        else:
            d = v["cta_seconds"] if cta else v["scene_seconds"]
        durs.append(d)
    total = sum(durs) - cf * n_fotos
    if total < v["min_total"]:
        extra = (v["min_total"] - total) / len(durs)
        durs = [d + extra for d in durs]
    return durs


def total_estimado(n_fotos, settings, voz):
    return sum(escena_duraciones(n_fotos, settings, voz)) - settings["video"]["crossfade_seconds"] * n_fotos
def _audio_args(total, music, voz, starts, offset):
    """Arma entradas y filtro de audio: música tranquila de fondo que baja cuando habla la voz."""
    args, filt, idx = [], [], 1
    fmt = "aformat=sample_rates=44100:channel_layouts=stereo"
    mus_label = None
    if music:
        args += ["-stream_loop", "-1", "-i", str(music)]
        filt.append(f"[{idx}:a]{fmt},volume=0.38,afade=t=in:d=0.15,"
                    f"afade=t=out:st={max(0, total - 0.7):.2f}:d=0.7,atrim=0:{total:.2f}[mus]")
        mus_label, idx = "[mus]", idx + 1
    voz_labels = []
    for i, (path, _dur) in enumerate(voz or []):
        ms = int((starts[i] + offset[i]) * 1000)
        args += ["-i", str(path)]
        filt.append(f"[{idx}:a]{fmt},adelay={ms}|{ms}[v{i}]")
        voz_labels.append(f"[v{i}]")
        idx += 1
    if voz_labels:
        filt.append("".join(voz_labels) + f"amix=inputs={len(voz_labels)}:normalize=0:duration=longest,"
                    f"apad,atrim=0:{total:.2f}[voz]")
    if mus_label and voz_labels:
        filt.append("[voz]asplit=2[vz][sc]")
        filt.append("[mus][sc]sidechaincompress=threshold=0.03:ratio=5:attack=15:release=250:makeup=1[duck]")
        filt.append("[duck][vz]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.9[aout]")
    elif voz_labels:
        filt.append("[voz]alimiter=limit=0.9[aout]")
    elif mus_label:
        filt.append("[mus]anull[aout]")
    else:
        args += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
        filt.append(f"[{idx}:a]anull[aout]")
    return args, ";".join(filt)


def render_reel(images, texts, brand, settings, out_path: Path, rng: random.Random,
                cta_line, music=None, voz=None, log=print):
    """voz: lista de (ruta_mp3, duración) para cada escena + la placa final (opcional)."""
    v = settings["video"]
    W, H, fps = v["width"], v["height"], v["fps"]
    cf = v["crossfade_seconds"]
    pal = rng.choice(brand["palettes"])
    zones = brand["zones"]
    lead = LEAD
    durs = escena_duraciones(len(texts), settings, voz)

    scenes = []
    for i, (img, txt) in enumerate(zip(images, texts)):
        scenes.append(PhotoScene(img, txt, durs[i], W, H, pal, brand, rng.choice(zones), rng, i == 0))
    cta_zones = [zones[0]] + rng.sample(zones[1:], k=min(3, len(zones) - 1))
    scenes.append(CTAScene(images[-1], durs[-1], W, H, pal, brand, cta_line, cta_zones))

    starts, t = [], 0.0
    for s in scenes:
        starts.append(t)
        t += s.duration - cf
    total = t + cf
    n_frames = int(total * fps)

    a_args, a_filter = _audio_args(total, music, voz, starts, [lead] * len(scenes))
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
    cmd += a_args + ["-filter_complex", a_filter, "-map", "0:v", "-map", "[aout]", "-t", f"{total:.2f}",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                     "-profile:v", "high", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
                     "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    log(f"   renderizando {n_frames} cuadros ({total:.1f}s)…")
    for fi in range(n_frames):
        t = fi / fps
        active = [(i, t - starts[i]) for i in range(len(scenes)) if starts[i] <= t < starts[i] + scenes[i].duration]
        if len(active) == 1:
            fr = scenes[active[0][0]].frame(active[0][1])
        else:
            (i0, t0), (i1, t1) = active[0], active[-1]
            a = ease(t1 / cf)
            fr = cv2.addWeighted(scenes[i0].frame(t0), 1 - a, scenes[i1].frame(t1), a, 0)
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg falló al codificar el video")
    return {"duration": round(total, 2), "palette": pal}
