"""
Uso:
  python -m reels                  # genera un reel en out/ (no publica)
  python -m reels --publish        # genera y publica en Facebook + Instagram
  python -m reels --template gotea # fuerza un guion
  python -m reels --list           # lista los guiones disponibles
"""
import argparse
import datetime as dt
import json
import random
import shutil
import sys

from .config import ASSETS, ROOT, load_all, load_state, now_tucuman, save_state
from . import bank
from .images import generate_image
from .prompts import build_prompt
from .publish import PublishError, publish_facebook, publish_instagram
from .music import compose
from .render import render_reel, total_estimado
from .voice import acelerar, locutar


def es_dia_clima_tuc(settings):
    """Alterna días sin cortes entre meses ni años.
    Usa la fecha UTC porque el cupo de Cloudflare se reinicia a las 00:00 UTC (21:00 en Tucumán)."""
    modo = settings.get("cupo_compartido", {}).get("dias_clima_tuc", "off")
    if modo == "off":
        return True
    paridad = dt.datetime.now(dt.timezone.utc).date().toordinal() % 2
    return paridad == (1 if modo == "odd" else 0)


def stock_escena(banco_idx, tpl, e, variante=None):
    """Cuántas imágenes del banco sirven para esa escena (o para una frase puntual)."""
    if banco_idx is None:
        return 0
    sc = tpl["scenes"][e]
    if "variantes" not in sc:
        return len(bank.disponibles(banco_idx, tpl["id"], e))
    vs = [variante] if variante else sc["variantes"]
    return sum(len(bank.disponibles(banco_idx, tpl["id"], e, v["prompts"])) for v in vs)


def pick_template(templates, state, settings, month, rng, forced=None, banco_idx=None):
    if forced:
        for t in templates:
            if t["id"] == forced:
                return t
        sys.exit(f"No existe el guion '{forced}'")
    pool = [t for t in templates if month in t.get("months", range(1, 13))]
    recent = state["templates"][-settings["avoid_last_templates"]:]
    fresh = [t for t in pool if t["id"] not in recent] or pool
    if banco_idx is not None:
        # 1º: guiones con imágenes guardadas para las dos escenas (no depende del cupo de hoy)
        for grupo in (fresh, pool):
            completos = [t for t in grupo if stock_escena(banco_idx, t, 0) and stock_escena(banco_idx, t, 2)]
            if completos:
                return rng.choice(completos)
        # 2º: guiones con al menos una escena en el banco
        for grupo in (fresh, pool):
            parciales = [t for t in grupo if stock_escena(banco_idx, t, 0) or stock_escena(banco_idx, t, 2)]
            if parciales:
                return rng.choice(parciales)
    return rng.choice(fresh)


def pick_fresh(options, recent, rng):
    """Elige una opción al azar evitando las usadas hace poco."""
    if isinstance(options, str):
        return options
    fresh = [o for o in options if o not in recent] or list(options)
    return rng.choice(fresh)


def choose_variants(tpl, state, rng, banco_idx=None):
    recent_t = set(state.get("textos", [])[-80:])
    recent_p = set(state.get("imagenes", [])[-120:])
    scenes = []
    for e, sc in enumerate(tpl["scenes"]):
        if "variantes" in sc:
            # Cada frase trae sus propias imágenes: la imagen siempre coincide con el texto
            vs = sc["variantes"]
            con_stock = [v for v in vs if stock_escena(banco_idx, tpl, e, v)] if banco_idx is not None else []
            base = con_stock or vs          # prioriza frases que ya tienen imagen en el banco
            frescas = [v for v in base if v["texto"] not in recent_t] or base
            v = rng.choice(frescas)
            prompt = pick_fresh(v["prompts"], recent_p, rng)
            scenes.append({"text": v["texto"], "prompt": prompt, "prompts_ok": list(v["prompts"])})
        else:
            text = pick_fresh(sc.get("texts") or sc.get("text"), recent_t, rng)
            prompt = pick_fresh(sc.get("prompts") or sc.get("prompt"), recent_p, rng)
            scenes.append({"text": text, "prompt": prompt, "prompts_ok": list(sc.get("prompts") or [prompt])})
    caption = pick_fresh(tpl.get("captions") or tpl.get("caption"), set(), rng)
    return scenes, caption


def build_caption(hook, body, brand, rng):
    tags = brand["hashtags"]["fixed"] + rng.sample(brand["hashtags"]["pool"], brand["hashtags"]["pool_count"])
    zones = ", ".join(brand["zones"][:4])
    return (
        f"{hook}\n\n"
        f"{body}\n\n"
        f"❄️ {brand['name']} — {brand['tagline']} en Tucumán\n"
        f"📍 {zones} y alrededores\n"
        f"📞 Llamadas y WhatsApp: {brand['phone_display']}\n"
        f"💬 {brand['whatsapp_link']}\n\n"
        + " ".join(tags)
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--template")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--llenar-banco", action="store_true", help="genera una tanda de imágenes para el banco")
    ap.add_argument("--max", type=int, help="máximo de imágenes para --llenar-banco")
    ap.add_argument("--respetar-cupo", action="store_true",
                    help="no genera nada si hoy es día de Nexsal (cupo de Cloudflare compartido)")
    args = ap.parse_args()

    brand, templates, settings = load_all()
    if args.list:
        for t in templates:
            first = t["scenes"][0]
            hooks = [v["texto"] for v in first["variantes"]] if "variantes" in first else (first.get("texts") or [first.get("text")])
            print(f"{t['id']:13s} {len(hooks)} ganchos · ej: {hooks[0]}")
        return

    if args.llenar_banco:
        bank.llenar(args.max)
        bank.limpiar_usadas(settings["banco"].get("borrar_usadas_tras_dias", 7))
        return

    now = now_tucuman()
    if args.respetar_cupo and not es_dia_clima_tuc(settings):
        print("⏸ Hoy le toca el cupo de Cloudflare a Nexsal. No se genera reel.")
        return
    seed = args.seed if args.seed is not None else int(now.timestamp())
    rng = random.Random(seed)
    state = load_state()
    banco_idx = bank.load_index() if settings.get("banco", {}).get("activo") else None
    tpl = pick_template(templates, state, settings, now.month, rng, args.template, banco_idx)
    print(f"▶ Guion: {tpl['id']} (seed {seed})")

    scenes, body = choose_variants(tpl, state, rng, banco_idx)
    n = settings["video"].get("escenas_por_reel", len(scenes))
    if n == 1:
        scenes = scenes[:1]
    elif n < len(scenes):
        scenes = [scenes[0]] + scenes[len(scenes) - (n - 1):]   # gancho + solución
    # Índice de cada escena elegida dentro del guion (para buscarla en el banco)
    n_total = len(tpl["scenes"])
    idx_escenas = [0] + list(range(n_total - (len(scenes) - 1), n_total)) if len(scenes) < n_total else list(range(n_total))
    images, prompts, providers = [], [], []
    for i, sc in enumerate(scenes):
        print(f" • Escena {i + 1}: {sc['text']}")
        desde_banco = bank.tomar(banco_idx, tpl["id"], idx_escenas[i], rng, sc["prompts_ok"]) if banco_idx else None
        if desde_banco:
            img, prompt = desde_banco
            prov = "banco"
            print("   imagen tomada del banco")
        else:
            if banco_idx is not None and not settings["banco"].get("generar_en_vivo", True):
                sys.exit("✖ El banco no tiene imágenes para esta escena y generar_en_vivo está desactivado.")
            prompt = build_prompt(sc["prompt"], rng)
            img, prov = generate_image(prompt, settings, seed=seed + i * 101)
        images.append(img)
        prompts.append(prompt)
        providers.append(prov)

    out_dir = ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    stamp = now.strftime("%Y%m%d-%H%M")
    video = out_dir / f"climatuc-{stamp}-{tpl['id']}.mp4"
    texts = [s["text"] for s in scenes]
    cta_line = rng.choice(brand["cta_lines"])

    # Voz rioplatense
    voz, voz_prov, voz_nombre = None, None, None
    tmp = out_dir / "_tmp"
    if settings["voz"].get("activa", True):
        cta_hablado = rng.choice(brand["cta_voz"]).format(cta=cta_line, tel=brand["phone_spoken"])
        provs = settings["voz"]["proveedores"] + ([] if args.publish else ["prueba"])
        try:
            voz, voz_prov, voz_nombre = locutar(texts + [cta_hablado], {"voz": {**settings["voz"], "proveedores": provs}},
                                                rng, tmp)
        except RuntimeError as e:
            if settings["voz"].get("obligatoria") and args.publish:
                sys.exit(f"✖ {e}\nNo se publica sin voz. Se reintenta en la próxima ejecución.")
            print(f"   ⚠ {e}")
        if voz:
            tot = total_estimado(len(texts), settings, voz)
            tope = settings["video"]["max_total"]
            if tot > tope:
                hablado = sum(d for _, d in voz)
                factor = min(1.35, hablado / max(0.1, hablado - (tot - tope)))
                voz = acelerar(voz, factor)
                print(f"   voz acelerada x{factor:.2f} para entrar en {tope:.0f} s")

    # Música tranquila
    propias = sorted([*(ASSETS / "music").glob("*.mp3"), *(ASSETS / "music").glob("*.m4a")])
    if settings.get("musica", {}).get("modo") == "carpeta" and propias:
        track = rng.choice(propias)
    else:
        tmp.mkdir(parents=True, exist_ok=True)
        track = compose(12, tmp / "musica.wav", rng)
    print(f"   música: {track.name}")

    info = render_reel(images, texts, brand, settings, video, rng, cta_line=cta_line, music=track, voz=voz)
    shutil.rmtree(tmp, ignore_errors=True)

    caption = build_caption(scenes[0]["text"], body, brand, rng)
    (out_dir / f"climatuc-{stamp}-{tpl['id']}.txt").write_text(caption, encoding="utf-8")
    for i, im in enumerate(images):
        im.save(out_dir / f"climatuc-{stamp}-escena{i + 1}.jpg", quality=88)
    print(f"✔ Video: {video.relative_to(ROOT)} ({info['duration']}s)")

    run = {"date": now.isoformat(timespec="minutes"), "template": tpl["id"], "seed": seed,
           "images": providers, "textos": [s["text"] for s in scenes], "voz": voz_nombre,
           "file": video.name, "published": {}}

    if voz_prov == "prueba" and args.publish:
        sys.exit("✖ La voz es de prueba. No se publica.")
    if "placeholder" in providers and args.publish:
        sys.exit("✖ No se pudieron generar imágenes hiperrealistas (¿cupo de Cloudflare agotado?). "
                 "No se publica para no subir imágenes de prueba. Se reintenta en la próxima ejecución.")

    errors = []
    if args.publish:
        meta = settings["meta"]
        if meta.get("publish_facebook"):
            try:
                run["published"]["facebook"] = publish_facebook(video, caption, settings)
            except (PublishError, KeyError) as e:
                errors.append(f"Facebook: {e}")
        if meta.get("publish_instagram"):
            try:
                run["published"]["instagram"] = publish_instagram(video, caption, settings)
            except (PublishError, KeyError) as e:
                errors.append(f"Instagram: {e}")

    if banco_idx is not None:
        bank.save_index(banco_idx)
    state["templates"].append(tpl["id"])
    state.setdefault("textos", []).extend(s["text"] for s in scenes)
    state.setdefault("imagenes", []).extend(s["prompt"] for s in scenes)
    state["runs"].append(run)
    save_state(state)
    print(json.dumps(run, ensure_ascii=False))
    if errors:
        print("✖ Errores al publicar:\n  " + "\n  ".join(errors))
        sys.exit(1)


if __name__ == "__main__":
    main()
