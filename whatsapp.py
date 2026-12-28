import os
import httpx

API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v22.0")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
BASE_URL = f"https://graph.facebook.com/{API_VERSION}/{PHONE_NUMBER_ID}"
HEADERS = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}


def send_text_message(to_phone: str, text: str) -> dict:
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": text},
    }
    r = httpx.post(f"{BASE_URL}/messages", headers=HEADERS, json=payload, timeout=20)
    r.raise_for_status()
    return r.json()


def send_audio_file(
    to_phone: str,
    file_path: str,
    filename: str = "track.m4a",
    mime_type: str = "audio/mp4",
) -> dict:
    with open(file_path, "rb") as f:
        audio_bytes = f.read()

    if len(audio_bytes) > 15 * 1024 * 1024:
        raise ValueError("Audio file exceeds WhatsApp's 16 MB limit.")

    files = {"file": (filename, audio_bytes, mime_type)}
    data = {"messaging_product": "whatsapp", "type": mime_type}
    upload_resp = httpx.post(
        f"{BASE_URL}/media", headers=HEADERS, files=files, data=data, timeout=60
    )
    upload_resp.raise_for_status()
    media_id = upload_resp.json()["id"]

    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "audio",
        "audio": {"id": media_id},
    }
    msg_resp = httpx.post(f"{BASE_URL}/messages", headers=HEADERS, json=payload, timeout=20)
    msg_resp.raise_for_status()
    return msg_resp.json()