"""Price queries use precomputed road distances. No geocoding in the webhook."""
import base64
import re

import httpx

from app import config, db
from app.services import distance, intelligence, markets
from app.services.forecaster import predict

LANGUAGES = ("en", "hi", "mr", "gu", "pa", "bn", "ta", "te", "kn", "ml")
HELP = "Send one crop: onion, tomato, potato, wheat, maize, rice or arhar."
AUTH = "Register your phone and save your address in AgriRoute first."


def sarvam(path, **kwargs):
    if not config.SARVAM_API_KEY:
        raise ValueError("Speech and translation require SARVAM_API_KEY")
    response = httpx.post("https://api.sarvam.ai/" + path,
                          headers={"api-subscription-key": config.SARVAM_API_KEY},
                          timeout=8, **kwargs)
    response.raise_for_status()
    return response.json()


def translate(text, source, target):
    if source == target:
        return text
    result = sarvam("translate", json={"input": text, "model": "mayura:v1",
                     "source_language_code": source+"-IN", "target_language_code": target+"-IN"})
    return result["translated_text"]


def transcribe(audio, mime):
    ext = {"audio/mpeg": "mp3", "audio/ogg": "ogg", "audio/wav": "wav",
           "audio/mp4": "mp4", "audio/aac": "aac"}.get(mime)
    if not ext:
        raise ValueError("Unsupported recording")
    result = sarvam("speech-to-text", files={"file": ("message."+ext, audio, mime)},
                    data={"model": "saaras:v4", "mode": "translate"})
    lang = (result.get("language_code") or "en").split("-")[0]
    return result["transcript"], lang if lang in LANGUAGES else "en"


def speak(text, lang):
    result = sarvam("text-to-speech", json={"text": text, "language_code": lang+"-IN",
                    "model": "bulbul:v3", "output_audio_codec": "mp3"})
    return base64.b64decode(result["audios"][0], validate=True)


def crop_from(text, lang):
    if not text.isascii() and lang != "en":
        text = translate(text, lang, "en")
    words = set(re.findall("[a-z]+", text.lower()))
    aliases = {"arhar": markets.CROPS[-1], "tur": markets.CROPS[-1], "corn": "Maize",
               "tomatoes": "Tomato", "potatoes": "Potato", "onions": "Onion"}
    aliases.update({c.lower(): c for c in markets.CROPS})
    matches = {aliases[w] for w in words if w in aliases}
    return matches.pop() if len(matches) == 1 else None


def quote(farmer, crop):
    with db.connect() as conn:
        roads = {r["market_id"]: r for r in conn.execute(
            "SELECT * FROM distances WHERE origin=? AND km BETWEEN 0 AND 50",
            (distance.address_key(farmer),))}
    nearby = [m for m in markets.in_state(farmer["state"], crop)
              if not m["stale"] and m["market_id"] in roads and not m["is_sample"]]
    if not nearby:
        return "No recent prices on saved routes within 50 km. Check your address and refresh road distances."
    best = max(nearby, key=lambda m: (m["price_per_kg"], -roads[m["market_id"]]["km"]))
    road = roads[best["market_id"]]
    series = intelligence.history(crop, best["market_id"])
    today = config.today()
    past = [p for d, p in series if 7 <= (today-d).days <= 10]
    price = best["price_per_kg"]
    trend = f"Week {price-past[-1]:+.2f}/kg." if past else "No weekly trend."
    week = predict(series, today, 7)
    advice = "Check trip costs before selling."
    if week and week["low"] > price:
        advice = "Check storage costs before holding."
    elif week and week["expected"] <= price:
        advice = "Consider selling if costs allow."
    approx = "~" if road["approximate"] else ""
    return (f"{crop} {best['market']} {approx}{road['km']} km: Rs {price}/kg "
            f"({best['price_date']}). {trend} {advice}")


def send(to, sender, text, media=None):
    if not (config.TWILIO_SID and config.TWILIO_TOKEN and sender):
        raise ValueError("Incomplete Twilio settings")
    data = {"To": to, "From": sender, "Body": text}
    if media:
        data["MediaUrl"] = media
    response = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_SID}/Messages.json",
                          auth=(config.TWILIO_SID, config.TWILIO_TOKEN), data=data, timeout=10)
    response.raise_for_status()
