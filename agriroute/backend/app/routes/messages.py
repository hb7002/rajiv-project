"""Signed Twilio form webhook and an authenticated local price preview."""
import base64
import hashlib
import hmac
import logging
import re
import secrets
import time
from urllib.parse import parse_qsl
from xml.etree import ElementTree as ET

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app import config, db
from app.auth import current_farmer
from app.services import messages

router = APIRouter(prefix="/messages", tags=["Farmer messages"])
PROVIDER_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError)
log = logging.getLogger(__name__)


def xml(text=None):
    root = ET.Element("Response")
    if text:
        ET.SubElement(root, "Message").text = text
    return Response(ET.tostring(root, encoding="utf-8"), media_type="application/xml")


def answer(farmer, text, lang):
    crop = messages.crop_from(text, lang)
    reply = messages.quote(farmer, crop) if crop else messages.HELP
    return messages.translate(reply, "en", lang)


@router.get("/preview")
def preview(text: str, language: str = "en", farmer: dict = Depends(current_farmer)):
    if language not in messages.LANGUAGES or len(text) > 250:
        raise HTTPException(422, "Use a supported language and up to 250 characters")
    try:
        return {"reply": answer(farmer, text, language)}
    except PROVIDER_ERRORS:
        raise HTTPException(502, "Check Sarvam translation settings")


def recording(url):
    prefix = f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_SID}/Messages/"
    if not url.startswith(prefix) or not re.fullmatch(r"(SM|MM)[a-fA-F0-9]{32}/Media/ME[a-fA-F0-9]{32}",
                                                      url[len(prefix):]):
        raise ValueError("Unexpected media URL")
    audio = bytearray()
    with httpx.stream("GET", url, auth=(config.TWILIO_SID, config.TWILIO_TOKEN),
                      follow_redirects=True, timeout=8) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            audio.extend(chunk)
            if len(audio) > 2_000_000:
                raise ValueError("Recording too large")
    return bytes(audio)


def voice_reply(farmer, form):
    media = None
    reply = "Voice unavailable. Send the crop name as text."
    try:
        audio = recording(form["MediaUrl0"])
        text, lang = messages.transcribe(audio, form["MediaContentType0"].split(";")[0])
        reply = answer(farmer, text, lang)
        mp3 = messages.speak(reply, lang)
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with db.connect() as conn:
            conn.execute("DELETE FROM replies WHERE expires<=?", (now,))
            conn.execute("INSERT INTO replies VALUES (?, ?, ?)", (token, now+600, mp3))
        media = f"{config.PUBLIC_BASE_URL}/messages/audio/{token}.mp3"
    except PROVIDER_ERRORS:
        log.warning("Could not process WhatsApp voice note")
    try:
        messages.send(form["From"], form["To"], reply, media)
    except PROVIDER_ERRORS:
        log.warning("WhatsApp submission failed")


@router.api_route("/audio/{token}.mp3", methods=["GET", "HEAD"], include_in_schema=False)
def audio_reply(token: str):
    with db.connect() as conn:
        row = conn.execute("SELECT audio FROM replies WHERE token=? AND expires>?",
                           (token, int(time.time()))).fetchone()
    if not row:
        raise HTTPException(404)
    return Response(row[0], media_type="audio/mpeg")


def handle(form, tasks):
    sender = form.get("From", "")
    whatsapp = sender.startswith("whatsapp:")
    phone = sender.removeprefix("whatsapp:").removeprefix("+91")
    if not re.fullmatch(r"[6-9]\d{9}", phone):
        return xml(messages.AUTH)
    text = form.get("Body", "").strip()
    with db.connect() as conn:
        farmer = conn.execute("SELECT f.*, COALESCE(p.language, 'en') AS language FROM farmers f "
                              "LEFT JOIN preferences p ON f.id=p.farmer_id WHERE phone=?", (phone,)).fetchone()
        if not farmer:
            return xml(messages.AUTH)
        key = farmer["id"]
        lang = farmer["language"]
        if text.upper() in ("STOP", "UNSUBSCRIBE", "CANCEL", "END", "QUIT") or form.get("OptOutType") == "STOP":
            conn.execute("UPDATE preferences SET sms_crop=NULL WHERE farmer_id=?", (key,))
            return xml(None if form.get("OptOutType") else "SMS alerts stopped.")
        if text.lower().startswith("lang "):
            code = text[5:].strip().lower()
            if code not in messages.LANGUAGES:
                return xml("LANG " + ", ".join(messages.LANGUAGES))
            if code != "en" and not config.SARVAM_API_KEY:
                return xml("Translation unavailable.")
            conn.execute("INSERT INTO preferences(farmer_id, language) VALUES (?, ?) "
                         "ON CONFLICT(farmer_id) DO UPDATE SET language=excluded.language", (key, code))
            return xml("Language: "+code)
    if whatsapp and form.get("MediaContentType0", "").startswith("audio/"):
        tasks.add_task(voice_reply, dict(farmer), form)
        return xml()
    try:
        if text.lower().startswith("alert "):
            if whatsapp:
                return xml("Send ALERT and the crop name by SMS to subscribe.")
            crop = messages.crop_from(text[6:], lang)
            if not crop:
                return xml(messages.HELP)
            with db.connect() as conn:
                conn.execute("INSERT INTO preferences(farmer_id, sms_crop) VALUES (?, ?) "
                             "ON CONFLICT(farmer_id) DO UPDATE SET sms_crop=excluded.sms_crop", (key, crop))
            return xml(f"Daily SMS enabled for {crop}. Reply STOP to cancel.")
        return xml(answer(farmer, text, lang))
    except PROVIDER_ERRORS:
        return xml("Translation unavailable. Send LANG en to use English.")


@router.post("/twilio")
async def webhook(request: Request, tasks: BackgroundTasks):
    if not (config.PUBLIC_BASE_URL.startswith("https://") and config.TWILIO_TOKEN and config.TWILIO_SID):
        raise HTTPException(503, "Configure Twilio and public HTTPS URL")
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise HTTPException(415)
    try:
        pairs = parse_qsl((await request.body()).decode(), keep_blank_values=True, max_num_fields=100)
    except ValueError:
        raise HTTPException(400)
    form = dict(pairs)
    if len(pairs) != len(form):
        raise HTTPException(400)
    signed = config.PUBLIC_BASE_URL + "/messages/twilio" + "".join(k+form[k] for k in sorted(form))
    expected = base64.b64encode(hmac.new(config.TWILIO_TOKEN.encode(), signed.encode(), hashlib.sha1).digest())
    if not hmac.compare_digest(expected, request.headers.get("x-twilio-signature", "").encode()):
        raise HTTPException(403)
    if form.get("AccountSid") != config.TWILIO_SID:
        raise HTTPException(403)
    return await run_in_threadpool(handle, form, tasks)
