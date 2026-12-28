# WhatsMusic

WhatsMusic is a WhatsApp music bot. Send it a text message naming a song, artist, or mood; a Gemini-powered LangGraph agent searches YouTube Music, downloads a matching track, converts it to MP3, and sends the audio back through the WhatsApp Cloud API.

## How it works

1. Meta sends incoming WhatsApp messages and delivery statuses to the FastAPI `/webhook` endpoint.
2. The app verifies the webhook and schedules new text messages for background processing.
3. The LangGraph agent uses YouTube Music search to find matching songs.
4. `yt-dlp` downloads a selected track. `imageio-ffmpeg` converts it to 128 kbps MP3.
5. The WhatsApp Cloud API uploads and sends the audio, and the agent replies with a confirmation.

Conversation state is kept in an in-memory LangGraph checkpointer, keyed by the sender's phone number. It is not persistent across process restarts.

## Requirements

- Python 3.10 or newer
- A Meta WhatsApp Cloud API phone number and access token
- A Google Gemini API key
- Deno, used by `yt-dlp` as a JavaScript runtime for YouTube extraction
- A publicly reachable HTTPS URL for Meta webhooks when running outside a local tunnel

The Python dependencies, including `deno` and `imageio-ffmpeg`, are listed in [`requirements.txt`](requirements.txt).

## Run locally

From the project directory, create and activate a virtual environment, then install dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a `.env` file in the project root:

```dotenv
GEMINI_API_KEY=your-google-gemini-api-key
WHATSAPP_TOKEN=your-meta-whatsapp-access-token
WHATSAPP_PHONE_NUMBER_ID=your-meta-phone-number-id
WEBHOOK_VERIFY_TOKEN=choose-a-secret-verification-token

# Optional; defaults to v22.0
WHATSAPP_API_VERSION=v22.0

# Optional; needed when YouTube requires an authenticated session
YT_COOKIES_B64=
```

Start the API:

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Check that it is running at `http://localhost:8000/health`. The app does not define a root (`/`) route.

To receive real Meta webhooks locally, expose the server through an HTTPS tunnel such as ngrok and configure the public URL ending in `/webhook` as the callback URL in the Meta app. Use the same `WEBHOOK_VERIFY_TOKEN` value when verifying the webhook, then subscribe the WhatsApp webhook to the `messages` field.

## Deploy to Railway

1. Deploy this repository as a Railway service.
2. Set the environment variables listed above in the service's **Variables** settings. Set `YT_COOKIES_B64` as a Railway variable if YouTube downloads require session cookies.
3. Set the start command to:

   ```text
   uvicorn main:app --host 0.0.0.0 --port $PORT
   ```

4. In Meta's WhatsApp webhook configuration, use the Railway public HTTPS URL with `/webhook` appended, verify it with `WEBHOOK_VERIFY_TOKEN`, and subscribe to `messages`.
5. Use `/health` as the service health-check path if configuring one. `/` is not an implemented endpoint.
6. To troubleshoot, check Railway **Deploy Logs** for the application's flushed trace output, in addition to HTTP/request logs.

### YouTube cookies

If YouTube blocks downloads from a cloud/datacenter IP, export cookies for YouTube in **Netscape HTTP Cookie File** format. The file should have the Netscape header and tab-separated cookie columns; a copied `Cookie:` request header is not a valid cookie file for `yt-dlp`.

Base64-encode the exported file, then save the resulting single-line value as `YT_COOKIES_B64` in Railway's Variables (or in the local `.env` for development). For example, from PowerShell:

```powershell
$bytes = [System.IO.File]::ReadAllBytes(".\cookies.txt")
[Convert]::ToBase64String($bytes)
```

The app decodes this value to a temporary cookie file at download time. Treat exported cookies and the encoded value as credentials: do not commit them or publish them in logs.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Basic service health response |
| `GET` | `/webhook` | Meta webhook verification |
| `POST` | `/webhook` | Incoming WhatsApp messages and delivery statuses |

## Troubleshooting lessons

These are issues encountered while bringing the bot up locally and on Railway, and the fixes used to diagnose or resolve them.

### Silent failures behind `POST /webhook 200 OK`

**Problem:** Incoming messages reached `/webhook` and the endpoint returned `200 OK`, but the bot did not reply. Standard `logging` output was not appearing cleanly under Uvicorn, and Meta's asynchronous `statuses` error webhooks were not being inspected.

**Fix:** Added `print(..., flush=True)` tracing for incoming messages, LangGraph messages, replies, Meta delivery statuses, and full tracebacks. Checked Railway **Deploy Logs**, not only HTTP or Network logs. An HTTP `200` from the webhook only confirms receipt; it does not prove that the agent or WhatsApp send succeeded.

### Gemini model hanging silently (`gemini-3.8-flash`)

**Problem:** The agent logged `[AGENT START]` and a warning that `temperature` was ignored by `gemini-3.8-flash`, then appeared to hang in `llm.invoke()`. The client had no timeout configured.

**Fix:** Switched to `gemini-3.5-flash-lite`, removed the unused `temperature` setting, and limited calls with a 30-second timeout and one retry so failures surface promptly.

**Current-code note:** In this checkout, [`agent.py`](agent.py) uses `gemini-3.5-flash-lite` and `max_retries=1`, but still passes `temperature=0.3` and does not set `timeout=30`. Apply those two configuration changes in the code if the documented timeout behavior is required.

### Wrong songs or missing tracks in the music library

**Problem:** The initial Jamendo source worked end-to-end but did not have many mainstream songs, resulting in poor or missing matches.

**Fix:** Replaced Jamendo with `ytmusicapi` song search (`ytmusic.search(..., filter="songs")`) and `yt-dlp` to download a selected YouTube Music track for delivery through the WhatsApp Media API.

### WhatsApp media error `131053` and false "sent" confirmation

**Problem:** Uploading a raw YouTube `.m4a` stream as `audio/mp4` initially returned `200 OK`, so the bot reported success. Meta later rejected the media asynchronously with error `131053`, reporting that the uploaded `audio/mp4` was processed as `application/octet-stream`.

**Fix:** Added `imageio-ffmpeg` so FFmpeg is bundled through Python dependencies, converted downloads to standard 128 kbps MP3 using `libmp3lame`, and uploaded them as `audio/mpeg`.

### Cookies exported in the wrong format

**Problem:** The first YouTube cookie export was a semicolon-separated HTTP `Cookie:` header, which `yt-dlp` cannot use as a cookie file.

**Fix:** Exported a proper Netscape HTTP Cookie File (including its header and seven tab-separated columns), Base64-encoded it, and supplied it as `YT_COOKIES_B64`. `tools.py` decodes it into a temporary `cookies.txt` for `yt-dlp`.

### Worked locally with ngrok, failed on Railway

**Problem:** The bot worked through ngrok locally but did not reply after deployment. Initial HTTP logs showed webhook verification requests and a startup `GET /` with `502`, but no `POST /webhook`; YouTube also restricts some cloud/datacenter IPs without session cookies.

**Fix:** Verified that Meta was delivering webhook requests to the Railway URL, then added the Base64-encoded Netscape cookies as the Railway `YT_COOKIES_B64` variable. For health checks, use `/health`; this app does not provide a `/` route. Check Railway Deploy Logs to follow webhook processing and the agent.

## Security and usage notes

- Keep `.env`, WhatsApp access tokens, Gemini API keys, and YouTube cookies private. Never commit secrets.
- Cookie-based YouTube downloads depend on a valid session and may stop working when cookies expire.
- Respect the applicable terms and rights for music search, downloading, and sharing.
