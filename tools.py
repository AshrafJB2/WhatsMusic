import os
from typing import Annotated
import httpx
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from whatsapp import send_audio_from_url

JAMENDO_CLIENT_ID = os.getenv("JAMENDO_CLIENT_ID", "")


@tool
def search_music(query: str = "", tags: str = "", limit: int = 5) -> list[dict]:
    """Search Jamendo for free playable MP3 tracks by title/keyword (`query`)
    and/or mood/genre (`tags`, e.g., 'lofi', 'jazz', 'acoustic', 'rock+energetic').
    """
    params = {
        "client_id": JAMENDO_CLIENT_ID,
        "format": "json",
        "limit": min(limit, 10),
        "audioformat": "mp31",  # 96 kbps MP3 keeps files lightweight for WhatsApp
        "order": "popularity_total",
    }
    if query:
        params["namesearch"] = query
    if tags:
        params["tags"] = tags

    r = httpx.get("https://api.jamendo.com/v3.0/tracks/", params=params, timeout=20)
    r.raise_for_status()
    results = r.json().get("results", [])

    return [
        {
            "id": t["id"],
            "title": t["name"],
            "artist": t["artist_name"],
            "duration_sec": t["duration"],
            "audio_url": t["audio"],
        }
        for t in results
        if t.get("audio") and t.get("duration", 0) <= 600  # Skip tracks > 10 mins
    ]


@tool
def send_track_to_whatsapp(
    audio_url: str,
    title: str,
    artist: str,
    user_phone: Annotated[str, InjectedState("user_phone")],
) -> str:
    """Send a playable MP3 audio file directly to the user on WhatsApp."""
    safe_name = f"{artist} - {title}.mp3".replace("/", "_")
    send_audio_from_url(user_phone, audio_url, filename=safe_name)
    return f"Successfully sent playable MP3 '{title}' by {artist}."


TOOLS = [search_music, send_track_to_whatsapp]