# 🎬 Clima Tuc: reels automáticos para Facebook e Instagram

Este sistema arma y publica **reels verticales cortos (1080x1920, de 7 a 9 segundos)** para *Clima Tuc, servicio técnico de aire acondicionado en Tucumán*, sin que tengas que hacer nada.

Cada reel:
- usa **imágenes hiperrealistas nuevas, generadas con IA** (Cloudflare FLUX.2) para ese reel. No usa fotos de stock y no repite imágenes.
- combina **frases e imágenes distintas en cada escena** (más de 12.000 combinaciones). La imagen siempre muestra lo que dice el texto: una familia con calor abanicándose, un técnico con mameluco revisando un split, un filtro sucio… No repite las frases ni las imágenes usadas hace poco.
- elige un **guion** distinto (no enfría, gotea, ruidos, limpieza, carga de gas, instalación, olor, factura de luz, comercios, etc.). Los de verano y los de invierno se activan según el mes.
- siempre muestra **"CLIMA TUC · TUCUMÁN"**, el teléfono **381 456-2329** y una zona (San Miguel de Tucumán, Yerba Buena, Tafí Viejo…).
- tiene **voz en off con acento rioplatense** (Tomás o Elena, voces argentinas) que lee cada frase y al final dice el teléfono pausado. Usa voseo: "llamanos", "escribinos", "anotá".
- lleva **música pop movida de fondo** (batería, bajo y acordes), compuesta para cada reel con otro tempo, tono y ritmo. No tiene derechos de autor, así que Facebook e Instagram no la silencian. Baja de volumen sola cuando habla la voz.
- tiene 2 imágenes (el problema y la solución) más la placa final. Si la voz se pasa de 9 segundos, se acelera un poco sin cambiar el tono.
- cierra con una **placa final**: "Llamanos, tenemos la solución" con el teléfono y el WhatsApp.
- cambia la paleta de colores, la animación, el movimiento de cámara y los hashtags.
- usa imágenes de un **banco** que se llena con el cupo sobrante de Nexsal
- se publica **todos los días, 2 veces** (11:17 y 19:43, hora de Tucumán) en la Página de Facebook y en Instagram.

---

## 1. Subir el proyecto a GitHub

1. Creá un repositorio nuevo (puede ser **privado**), por ejemplo `clima-tuc-reels`.
2. Subí todo el contenido de esta carpeta:
   ```bash
   git init && git add . && git commit -m "Sistema de reels Clima Tuc"
   git branch -M main
   git remote add origin https://github.com/TU_USUARIO/clima-tuc-reels.git
   git push -u origin main
   ```

## 2. Imágenes hiperrealistas: banco de imágenes con el cupo de Nexsal

Las imágenes se generan con **FLUX.2 klein 9B** en Cloudflare Workers AI, en la **misma cuenta que usa Nexsal**. Ese cupo gratuito es de **10.000 neuronas por día** y se reinicia a las **21:00 de Tucumán**.

**Cómo se reparte el cupo: banco de imágenes**
- Las imágenes **no se generan cuando se arma cada reel**: se generan por tandas y se guardan en `banco/`.
- El workflow **"Banco de imágenes"** corre a las **20:10**, justo antes del reinicio. Así Nexsal usa el cupo durante el día y Clima Tuc aprovecha lo que sobra, hasta 6 imágenes por noche (unas 9.300 neuronas).
- **Llenado automático:** cuando quedan **24 imágenes o menos**, Clima Tuc vuelve a generar. Cuando llega a **90**, para y el cupo queda 100% para Nexsal hasta que el banco vuelva a bajar.
- Los reels consumen **4 imágenes por día** (2 reels de 2 imágenes). Cada imagen se usa una sola vez. Las usadas se borran a los 7 días para que el repositorio no crezca sin fin.
- Si un día el banco no tiene imagen para una escena, el reel la genera en el momento. Eso se puede desactivar con `generar_en_vivo: false`.
- Todos los números se ajustan en `config/settings.yml`, sección `banco`.

**Primer llenado:** después de cargar los secretos, entrá a **Actions → Banco de imágenes → Run workflow**. Se puede correr varias veces el primer día, hasta agotar el cupo, para arrancar con stock.

**Datos de Cloudflare (cuenta de Nexsal)**
1. **Account ID:** en dash.cloudflare.com, entrá a la cuenta; aparece en la columna derecha.
2. **API Token:** *My Profile → API Tokens → Create Token → Custom token*, con el permiso **Account · Workers AI · Read**. Creá uno propio para Clima Tuc, así lo podés revocar sin tocar el de Nexsal.

## 3. Conectar Facebook e Instagram (una sola vez)

Requisitos: la cuenta de Instagram tiene que ser **Profesional (Empresa o Creador)** y estar **vinculada a la Página de Facebook** de Clima Tuc.

1. Entrá a https://developers.facebook.com → **Crear app** → tipo *Empresa*.
2. Agregá los productos **Facebook Login for Business** e **Instagram Graph API**.
3. En **Herramientas → Explorador de la API Graph**, elegí tu app y pedí estos permisos:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic`, `instagram_content_publish`, `business_management`.
4. Generá el token de usuario y convertilo en **token de larga duración**:
   ```
   GET https://graph.facebook.com/v27.0/oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID&client_secret=APP_SECRET&fb_exchange_token=TOKEN_CORTO
   ```
5. Con ese token, pedí el **token de Página**. Este no vence si viene de un token largo:
   ```
   GET https://graph.facebook.com/v27.0/me/accounts?access_token=TOKEN_LARGO
   ```
   → copiá el `access_token` y el `id` de la página Clima Tuc.
6. Obtené el ID de Instagram:
   ```
   GET https://graph.facebook.com/v27.0/PAGE_ID?fields=instagram_business_account&access_token=TOKEN_PAGINA
   ```

> La app puede quedar en modo *Desarrollo* mientras vos seas administrador de la Página. No hace falta la revisión de Meta para publicar en tus propias cuentas.

## 4. Cargar los secretos en GitHub

Repositorio → **Settings → Secrets and variables → Actions → New repository secret**:

| Nombre | Valor |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | Account ID de Cloudflare |
| `CLOUDFLARE_API_TOKEN` | token con permiso Workers AI |
| `OPENAI_API_KEY` | (opcional) respaldo pago |
| `AZURE_SPEECH_KEY` / `AZURE_SPEECH_REGION` | (opcional) respaldo de la voz |
| `META_PAGE_ACCESS_TOKEN` | token de Página (paso 5) |
| `FB_PAGE_ID` | id de la Página |
| `IG_USER_ID` | id de `instagram_business_account` |

## 5. Probar

1. Pestaña **Actions → Reels Clima Tuc → Run workflow**.
2. Dejá **publish** sin marcar. El sistema genera el reel sin publicarlo.
3. Cuando termine, descargá el video desde **Artifacts** (`reel-N`) y revisalo.
4. Si te gusta, corré otra vez con **publish** marcado. Desde ahí las ejecuciones programadas publican solas.

Para probar en tu compu (requiere Python 3.10+ y ffmpeg):
```bash
pip install -r requirements.txt
export CLOUDFLARE_ACCOUNT_ID=...  CLOUDFLARE_API_TOKEN=...
python -m reels            # genera en out/ sin publicar
python -m reels --list     # ver guiones
python -m reels --template gotea
```

---

## Personalizar

- **Guiones / mensajes** → `config/templates.yml`. En cada escena podés sumar frases en `texts` e ideas de imagen en `prompts`. Cuantas más cargues, más variedad.
- **Teléfono, zonas, colores, hashtags, frase final** → `config/brand.yml`
- **Horarios** → `cron` en `.github/workflows/reels.yml` (en hora UTC: Tucumán + 3 h).
- **Logo** → poné un `logo.png` con fondo transparente en `assets/logo/`. Aparece arriba y en la placa final.
- **Música** → por defecto se compone una base pop nueva en cada reel. Si preferís tus propios temas libres de derechos, ponelos en `assets/music/` y cambiá `musica.modo` a `"carpeta"` en `config/settings.yml`.
- **Voz** → en `config/settings.yml`, sección `voz`, podés elegir la voz (Tomás o Elena) y la velocidad. Lo que dice al final está en `cta_voz`, en `config/brand.yml`. El número se lee como figura en `phone_spoken`.
- **Duración** → en `config/settings.yml`: `min_total` y `max_total` (7 y 9 segundos) y `escenas_por_reel` (2).

## Cómo varían las imágenes

`reels/prompts.py` le suma a cada escena, al azar:
- un **lugar de Tucumán**: casa en San Miguel, departamento céntrico, Yerba Buena con el cerro San Javier, Tafí Viejo, balcón con lapachos…
- **luz** (siesta, atardecer, mediodía)
- **tipo de cámara y lente**
- **técnico o técnica** de distintas edades, con uniforme sin logos

Además, el prompt siempre pide *sin textos ni marcas* para que la imagen salga limpia.

## Estructura

```
.github/workflows/reels.yml   ← reels: genera y publica 2 veces por día
.github/workflows/banco.yml   ← banco: genera imágenes a las 20:10 si hace falta
config/brand.yml              ← datos de Clima Tuc
config/templates.yml          ← guiones de los reels
config/settings.yml           ← video, IA, Meta
reels/prompts.py              ← armado de prompts realistas
reels/bank.py                 ← banco de imágenes (llenado automático)
reels/images.py               ← generación de imágenes (Cloudflare Workers AI / OpenAI)
reels/render.py               ← edición del video (animaciones, textos, placa final)
reels/voice.py                ← locución rioplatense (voces es-AR)
reels/music.py                ← composición de música pop
reels/publish.py              ← publicación en Facebook Reels e Instagram Reels
state/history.json            ← historial para no repetir guiones
```

## Problemas comunes

- **"No se pudo generar la voz"** → la voz gratuita de Microsoft (edge-tts) no respondió en ese momento. El reel no se publica y se reintenta en el próximo horario. Si pasa seguido, creá un recurso *Speech* gratis en Azure (plan F0, con 500.000 caracteres por mes) y cargá los secretos `AZURE_SPEECH_KEY` y `AZURE_SPEECH_REGION`. Son las mismas voces argentinas, por el servicio oficial.

- **Error 190 / token inválido** → el token venció o se cambió la contraseña de Facebook. Repetí los pasos 4 y 5.
- **Error (#10) o (#200) de permisos** → falta algún permiso del paso 3, o la cuenta de IG no está vinculada a la Página.
- **Error "version deprecated"** → subí `graph_version` en `config/settings.yml` (por ejemplo, a la versión actual que figura en developers.facebook.com).
- **Las tareas programadas se pausaron** → GitHub las desactiva si el repositorio pasa 60 días sin actividad. El commit automático del historial lo mantiene activo; si aun así se pausan, entrá a Actions y reactivalas.
