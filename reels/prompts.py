"""Arma prompts fotorrealistas variados y coherentes con Tucumán."""
import random

SETTINGS = [
    "inside a typical middle-class house in San Miguel de Tucumán, Argentina",
    "inside a modern apartment in downtown San Miguel de Tucumán, Argentina",
    "inside a family home in Yerba Buena, Tucumán, with the green San Javier hills visible through the window",
    "inside a house in Tafí Viejo, Tucumán, Argentina, with brick walls and tiled floors",
    "in a home in northern Argentina (Tucumán) with simple furniture and warm colors",
    "in a bright Argentine home in Tucumán with large windows and plants",
]

OUTDOOR_SETTINGS = [
    "on the façade of a house in San Miguel de Tucumán, Argentina",
    "on a balcony of an apartment building in Tucumán, Argentina, with jacaranda and lapacho trees",
    "on the terrace of a house in Yerba Buena, Tucumán, with the San Javier mountains in the background",
]

LIGHT = [
    "warm late afternoon sunlight",
    "bright natural midday light",
    "soft golden hour light through the window",
    "even soft daylight",
    "warm evening interior lighting",
]

CAMERA = [
    "shot on Canon EOS R5, 35mm f/1.8, shallow depth of field",
    "shot on Sony A7 IV, 50mm f/1.4, natural colors",
    "candid documentary photo, Fujifilm X-T5, 23mm f/2",
    "smartphone photo taken by the homeowner, iPhone 15 Pro main camera, natural light",
    "editorial lifestyle photography, 35mm, available light",
]

PEOPLE = [
    "Argentine people",
    "a Latin American family",
    "an Argentine man in his 30s",
    "an Argentine woman in her 40s",
    "a young Argentine couple",
]

TECH = [
    "the technician is a Latin American man in his 30s",
    "the technician is a Latin American man in his 40s with a short beard",
    "the technician is a young Latin American man with short dark hair",
    "the technician is a Latin American man in his 50s with grey hair",
    "the technician is a young Latin American woman with her hair tied back",
]

COVERALL = [
    "wearing a navy blue one-piece work coverall (mameluco) with reflective stripes, no logos",
    "wearing a dark blue one-piece work coverall (mameluco) with sleeves rolled up, no logos",
    "wearing a grey and blue one-piece mechanic coverall (mameluco), tool belt, no logos",
]

STYLE = (
    "hyperrealistic RAW photo, indistinguishable from a real photograph, natural skin texture with pores and "
    "small imperfections, realistic hands with five fingers, accurate reflections and shadows, subtle film grain, "
    "true-to-life colors, sharp focus on the subject, everyday real home (not a showroom), "
    "vertical 9:16 composition, subject in the middle third with free space above and below, "
    "no text, no letters, no words, no logos, no brand names, no watermark, no illustration, no CGI, no 3D render"
)


def build_prompt(scene_prompt: str, rng: random.Random) -> str:
    sp = scene_prompt.lower()
    outdoor = any(k in sp for k in ("outdoor", "façade", "balcony", "street", "sun over", "terrace", "van"))
    place = rng.choice(OUTDOOR_SETTINGS if outdoor else SETTINGS)
    parts = [scene_prompt, place, rng.choice(LIGHT), rng.choice(CAMERA)]
    if "technician" in sp:
        parts.append(rng.choice(TECH) + ", " + rng.choice(COVERALL))
    elif "person" in sp or "family" in sp or "people" in sp:
        parts.append("the people are " + rng.choice(PEOPLE))
    parts.append(STYLE)
    return ", ".join(parts)
