"""Locución con acento rioplatense (voces neuronales argentinas de Microsoft)."""
import asyncio
import os
import re
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

import requests


class VoiceError(Exception):
    pass


def para_hablar(texto: str) -> str:
    """Adapta el texto de pantalla para que suene natural al leerlo."""
    t = texto.replace("°", " grados").replace(" = ", ", ").replace("=", ", ")
    t = re.sub(r"\s+", " ", t).strip()
    if not t.endswith(("?", "!", ".")):
        t += "."
    return t


def normalizar(src: Path) -> Path:
    """Lleva la frase a -16 LUFS (nivel estándar de voz en reels) y recorta silencios del borde."""
    dst = src.with_suffix(".wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af",
                    "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                    "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                    "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "2", str(dst)], check=True)
    return dst


def duracion(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    return float(out.stdout.strip())


async def _edge_async(text, voice, rate, pitch, out):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


def _edge(text, voz, out):
    try:
        asyncio.run(_edge_async(text, voz["nombre"], voz.get("velocidad", "+0%"), voz.get("tono", "+0Hz"), out))
    except Exception as e:  # noqa: BLE001
        raise VoiceError(f"edge-tts: {e}")
    if not out.exists() or out.stat().st_size < 1000:
        raise VoiceError("edge-tts: audio vacío")


def _azure(text, voz, out):
    key, region = os.environ.get("AZURE_SPEECH_KEY"), os.environ.get("AZURE_SPEECH_REGION")
    if not key or not region:
        raise VoiceError("azure: faltan AZURE_SPEECH_KEY / AZURE_SPEECH_REGION")
    rate = voz.get("velocidad", "+0%")
    ssml = (f"<speak version='1.0' xml:lang='es-AR'><voice name='{voz['nombre']}'>"
            f"<prosody rate='{rate}'>{escape(text)}</prosody></voice></speak>")
    r = requests.post(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", data=ssml.encode(),
                      headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
                               "X-Microsoft-OutputFormat": "audio-24khz-96kbitrate-mono-mp3"}, timeout=60)
    if r.status_code != 200:
        raise VoiceError(f"azure HTTP {r.status_code}: {r.text[:200]}")
    out.write_bytes(r.content)


PIPER_MODEL = Path(__file__).resolve().parent.parent / "assets" / "voces" / "es_AR-daniela-high.onnx"


def _piper(text, voz, out):
    """Voz argentina (Daniela) que corre sin internet. Respaldo si falla la de Microsoft."""
    if not PIPER_MODEL.exists():
        raise VoiceError(f"piper: falta el modelo {PIPER_MODEL.name}")
    wav = out.with_suffix(".piper.wav")
    r = subprocess.run(["piper", "-m", str(PIPER_MODEL), "-f", str(wav), "--length-scale", "0.88"],
                       input=text, text=True, capture_output=True)
    if r.returncode != 0 or not wav.exists():
        raise VoiceError(f"piper: {r.stderr[-300:]}")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), str(out)], check=True)


def _prueba(text, voz, out):
    """Silencio con la duración aproximada de la frase. Solo para ensayos sin internet."""
    secs = max(1.2, len(text) / 14)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", f"{secs:.2f}", "-c:a", "libmp3lame", str(out)], check=True)


PROVIDERS = {"edge": _edge, "piper": _piper, "azure": _azure, "prueba": _prueba}


def locutar(lineas, cfg, rng, carpeta: Path, log=print):
    """Genera un audio por línea. Devuelve ([(ruta, duración)], proveedor, voz)."""
    vcfg = cfg["voz"]
    voz = rng.choice(vcfg["voces"])
    carpeta.mkdir(parents=True, exist_ok=True)
    errores = []
    for prov in vcfg["proveedores"]:
        try:
            clips = []
            for i, linea in enumerate(lineas):
                out = carpeta / f"voz_{i}.mp3"
                PROVIDERS[prov](para_hablar(linea), voz, out)
                wav = normalizar(out) if prov != "prueba" else out
                clips.append((wav, duracion(wav)))
            log(f"   voz: {voz['nombre']} ({prov})")
            return clips, prov, voz["nombre"]
        except (VoiceError, subprocess.CalledProcessError, ValueError) as e:
            errores.append(f"{prov}: {e}")
            log(f"   voz {prov} no disponible → {e}")
    raise RuntimeError("No se pudo generar la voz:\n" + "\n".join(errores))


def acelerar(clips, factor):
    """Acelera la voz (sin cambiar el tono) para que el reel entre en 9 segundos."""
    nuevos = []
    for path, _ in clips:
        dst = path.with_name(path.stem + "_r.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-af", f"atempo={factor:.3f}",
                        str(dst)], check=True)
        nuevos.append((dst, duracion(dst)))
    return nuevos
