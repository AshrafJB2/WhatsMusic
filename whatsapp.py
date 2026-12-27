import os
import httpx

API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v22.0")  # Match your Meta App Dashboard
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


def send_audio_from_url(to_phone: str, audio_url: str, filename: str = "track.mp3") -> dict:
    # 1. Fetch MP3 bytes (following Jamendo redirects)
    audio_resp = httpx.get(audio_url, follow_redirects=True, timeout=60)
    audio_resp.raise_for_status()

    # Enforce WhatsApp's 16 MB audio ceiling
    if len(audio_resp.content) > 15 * 1024 * 1024:
        raise ValueError("Audio file exceeds WhatsApp's 16 MB limit.")

    # 2. Upload MP3 to Meta Media API
    files = {"file": (filename, audio_resp.content, "audio/mpeg")}
    data = {"messaging_product": "whatsapp", "type": "audio/mpeg"}
    upload_resp = httpx.post(
        f"{BASE_URL}/media", headers=HEADERS, files=files, data=data, timeout=60
    )
    upload_resp.raise_for_status()
    media_id = upload_resp.json()["id"]

    # 3. Send playable audio message using the returned media_id
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "audio",
        "audio": {"id": media_id},
    }
    msg_resp = httpx.post(f"{BASE_URL}/messages", headers=HEADERS, json=payload, timeout=20)
    msg_resp.raise_for_status()
    return msg_resp.json()