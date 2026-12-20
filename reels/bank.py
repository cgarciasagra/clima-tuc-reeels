"""Banco de imágenes: se generan por tandas (usando el cupo compartido con Nexsal)
y los reels las van consumiendo. Cada imagen se usa una sola vez.

Estructura:
  banco/<guion>/<escena>/<id>.jpg
  state/banco.json  → índice con prompt, fecha y si ya se usó
"""
import datetime as dt
import hashlib
import json
import random

from .config import ROOT, load_all
from .images import ProviderError, generate_image
from .prompts import build_prompt

BANK_DIR = ROOT / "banco"
INDEX = ROOT / "state" / "banco.json"


def load_index():
    if INDEX.exists():
        return json.loads(INDEX.read_text(encoding="utf-8"))
    return {"imagenes": []}


def save_index(idx):
    INDEX.write_text(json.dumps(idx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def disponibles(idx, tpl_id=None, escena=None, prompts_ok=None):
    """Imágenes sin usar. Con prompts_ok, solo las que se generaron para esas frases."""
    return [i for i in idx["imagenes"] if not i["usada"]
            and (tpl_id is None or i["guion"] == tpl_id)
            and (escena is None or i["escena"] == escena)
            and (prompts_ok is None or any(i["prompt"].startswith(p) for p in prompts_ok))]


def tomar(idx, tpl_id, escena, rng, prompts_ok=None):
    """Saca una imagen sin usar del banco que coincida con la frase elegida (o None si no hay)."""
    from PIL import Image
    opciones = disponibles(idx, tpl_id, escena, prompts_ok)
    if not opciones:
        return None
    elegida = rng.choice(opciones)
    elegida["usada"] = True
    elegida["usada_el"] = dt.date.today().isoformat()
    return Image.open(ROOT / elegida["archivo"]).convert("RGB"), elegida["prompt"]


def debe_llenar(idx, cfg):
    b = cfg["banco"]
    stock = len(disponibles(idx))
    estado = idx.get("llenando", True)
    if stock <= b["minimo"]:
        estado = True            # bajó del mínimo → arranca una tanda de llenado
    elif stock >= b["objetivo"]:
        estado = False           # llegó al objetivo → libera el cupo para Nexsal
    idx["llenando"] = estado
    return estado, stock


def llenar(max_imagenes=None, log=print):
    brand, templates, settings = load_all()
    b = settings["banco"]
    idx = load_index()
    llenar_ahora, stock = debe_llenar(idx, settings)
    if not llenar_ahora:
        log(f"⏸ Banco con {stock} imágenes (objetivo {b['objetivo']}). No se genera: el cupo queda para Nexsal.")
        save_index(idx)
        return 0
    n = max_imagenes or b["imagenes_por_dia"]
    log(f"▶ Llenando banco: hay {stock}, objetivo {b['objetivo']}, hoy hasta {n} imágenes")
    rng = random.Random()
    hechas = 0
    while hechas < n:
        # Prioriza las frases con menos imágenes en stock (solo escenas que usan los reels)
        candidatos = []
        for t in templates:
            for e, sc in enumerate(t["scenes"]):
                if "variantes" not in sc:
                    continue
                for v in sc["variantes"]:
                    stock = len(disponibles(idx, t["id"], e, v["prompts"]))
                    candidatos.append((stock, rng.random(), t, e, v["prompts"]))
        candidatos.sort(key=lambda c: (c[0], c[1]))
        _, _, t, e, prompts = candidatos[0]
        prompt = build_prompt(rng.choice(prompts), rng)
        seed = rng.randint(1, 2_000_000_000)
        try:
            img, prov = generate_image(prompt, {**settings, "image_providers": b["proveedores"]}, seed, log=log)
        except RuntimeError as err:
            log(f"✖ Se cortó la tanda ({hechas} generadas): {str(err).splitlines()[-1]}")
            break
        if prov == "placeholder":
            log("✖ Solo hay imágenes de prueba disponibles; no se guardan en el banco.")
            break
        h = hashlib.sha1(f"{seed}{prompt}".encode()).hexdigest()[:10]
        dest = BANK_DIR / t["id"] / str(e)
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / f"{h}.jpg"
        img.save(path, quality=86, optimize=False)
        idx["imagenes"].append({"archivo": str(path.relative_to(ROOT)), "guion": t["id"], "escena": e,
                                "prompt": prompt, "proveedor": prov, "creada": dt.date.today().isoformat(),
                                "usada": False})
        hechas += 1
        log(f"   + {t['id']}/escena {e + 1} ({hechas}/{n})")
        save_index(idx)
    debe_llenar(idx, settings)
    save_index(idx)
    log(f"✔ Banco: {len(disponibles(idx))} imágenes disponibles")
    return hechas


def limpiar_usadas(dias=7):
    """Borra del disco las imágenes ya usadas hace más de N días (el repo no crece sin fin)."""
    idx = load_index()
    limite = dt.date.today() - dt.timedelta(days=dias)
    quedan = []
    for i in idx["imagenes"]:
        if i["usada"] and i.get("usada_el") and dt.date.fromisoformat(i["usada_el"]) < limite:
            (ROOT / i["archivo"]).unlink(missing_ok=True)
        else:
            quedan.append(i)
    idx["imagenes"] = quedan
    save_index(idx)
