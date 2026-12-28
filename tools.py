import base64
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Annotated
import imageio_ffmpeg
import yt_dlp
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from ytmusicapi import YTMusic
from whatsapp import send_audio_file

ytmusic = YTMusic()
FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()


@tool
def search_youtube_music(query: str, limit: int = 5) -> list[dict]:
    """Search YouTube Music for official songs by title, artist, lyrics, or mood."""
    results = ytmusic.search(query, filter="songs", limit=min(limit, 10))
    tracks = []
    for item in results:
        video_id = item.get("videoId")
        duration_sec = item.get("duration_seconds") or 0
        if not video_id or duration_sec > 600:  # Skip tracks longer than 10 minutes
            continue
        artists = ", ".join(a["name"] for a in item.get("artists", [])) or "Unknown"
        tracks.append(
            {
                "video_id": video_id,
                "title": item.get("title", "Unknown"),
                "artist": artists,
                "duration": item.get("duration", ""),
            }
        )
    return tracks


@tool
def send_youtube_track_to_whatsapp(
    video_id: str,
    title: str,
    artist: str,
    user_phone: Annotated[str, InjectedState("user_phone")],
) -> str:
    """Download a song from YouTube Music, convert it to standard MP3, and send it on WhatsApp."""
    url = f"https://music.youtube.com/watch?v={video_id}"
    safe_name = f"{artist} - {title}.mp3".replace("/", "_").replace("\\", "_").replace('"', "")

    with tempfile.TemporaryDirectory() as tmpdir:
        ydl_opts = {
            "format": "bestaudio[abr<=160]/bestaudio/best",
            "outtmpl": str(Path(tmpdir) / "%(id)s.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }

        cookies_b64 = os.getenv("YT_COOKIES_B64", "").strip()
        if cookies_b64:
            cookie_file = Path(tmpdir) / "cookies.txt"
            cookie_file.write_bytes(base64.b64decode(cookies_b64))
            ydl_opts["cookiefile"] = str(cookie_file)

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            raw_path = Path(ydl.prepare_filename(info))

        if not raw_path.exists():
            raise RuntimeError("Audio download did not produce a file.")

        mp3_path = Path(tmpdir) / f"{video_id}.mp3"
        subprocess.run(
            [
                FFMPEG_EXE,
                "-y",
                "-i",
                str(raw_path),
                "-vn",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "128k",
                str(mp3_path),
            ],
            check=True,
            capture_output=True,
        )

        send_audio_file(
            user_phone,
            str(mp3_path),
            filename=safe_name,
            mime_type="audio/mpeg",
        )

    return f"Successfully sent '{title}' by {artist} on WhatsApp."


TOOLS = [search_youtube_music, send_youtube_track_to_whatsapp]