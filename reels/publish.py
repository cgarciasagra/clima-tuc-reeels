"""Publicación de reels en Facebook (Página) e Instagram (cuenta profesional) vía Graph API."""
import os
import time
from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com"
RUPLOAD = "https://rupload.facebook.com"


class PublishError(Exception):
    pass


_PAGE_TOKEN = None


def page_token(cfg):
    """Usa META_PAGE_ACCESS_TOKEN. Si solo hay META_USER_TOKEN, pide a Meta el token de la página."""
    global _PAGE_TOKEN
    if _PAGE_TOKEN:
        return _PAGE_TOKEN
    tok = os.environ.get("META_PAGE_ACCESS_TOKEN")
    if not tok and os.environ.get("META_USER_TOKEN"):
        v = cfg["meta"]["graph_version"]
        r = requests.get(f"{GRAPH}/{v}/{os.environ['FB_PAGE_ID']}",
                         params={"fields": "access_token", "access_token": os.environ["META_USER_TOKEN"]}, timeout=30)
        tok = _check(r, "token de página desde META_USER_TOKEN").get("access_token")
    if not tok:
        raise PublishError("Falta META_PAGE_ACCESS_TOKEN (o META_USER_TOKEN) en los secretos de GitHub")
    _PAGE_TOKEN = tok
    return tok


def _check(r, what):
    if r.status_code >= 400:
        raise PublishError(f"{what} → HTTP {r.status_code}: {r.text[:500]}")
    return r.json()


def publish_facebook(video: Path, description: str, cfg, log=print):
    v = cfg["meta"]["graph_version"]
    page_id = os.environ["FB_PAGE_ID"]
    token = page_token(cfg)
    size = video.stat().st_size

    # 1) iniciar sesión de subida
    start = _check(requests.post(f"{GRAPH}/{v}/{page_id}/video_reels",
                                 data={"upload_phase": "start", "access_token": token}, timeout=60),
                   "FB start")
    video_id = start["video_id"]
    upload_url = start.get("upload_url") or f"{RUPLOAD}/video-upload/{v}/{video_id}"

    # 2) subir el archivo
    with open(video, "rb") as f:
        _check(requests.post(upload_url, data=f, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)}), "FB upload")

    # 3) publicar
    _check(requests.post(f"{GRAPH}/{v}/{page_id}/video_reels", data={
        "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
        "description": description, "access_token": token}, timeout=60), "FB finish")
    log(f"   Facebook: reel enviado (video_id={video_id})")
    return video_id


def publish_instagram(video: Path, caption: str, cfg, log=print):
    v = cfg["meta"]["graph_version"]
    ig_id = os.environ["IG_USER_ID"]
    token = page_token(cfg)
    size = video.stat().st_size

    # 1) crear contenedor con subida "resumable" (no requiere URL pública)
    c = _check(requests.post(f"{GRAPH}/{v}/{ig_id}/media", data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption,
        "share_to_feed": "true" if cfg["meta"].get("share_to_feed", True) else "false",
        "access_token": token}, timeout=60), "IG container")
    cid = c["id"]
    upload_url = c.get("uri") or f"{RUPLOAD}/ig-api-upload/{v}/{cid}"

    # 2) subir video
    with open(video, "rb") as f:
        _check(requests.post(upload_url, data=f, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)}), "IG upload")

    # 3) esperar a que Instagram procese
    for _ in range(60):
        st = _check(requests.get(f"{GRAPH}/{v}/{cid}", params={
            "fields": "status_code,status", "access_token": token}, timeout=30), "IG status")
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise PublishError(f"IG procesamiento: {st}")
        time.sleep(10)
    else:
        raise PublishError("IG: el video tardó demasiado en procesarse")

    # 4) publicar
    pub = _check(requests.post(f"{GRAPH}/{v}/{ig_id}/media_publish", data={
        "creation_id": cid, "access_token": token}, timeout=60), "IG publish")
    log(f"   Instagram: reel publicado (media_id={pub.get('id')})")
    return pub.get("id")
