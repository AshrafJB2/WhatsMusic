import os
from collections import deque
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from langchain_core.messages import HumanMessage

load_dotenv()

from agent import music_graph
from whatsapp import send_text_message

app = FastAPI()
VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "")
SEEN_MESSAGE_IDS: deque[str] = deque(maxlen=500)


def run_agent_and_reply(user_phone: str, text: str) -> None:
    try:
        result = music_graph.invoke(
            {
                "messages": [HumanMessage(content=text)],
                "user_phone": user_phone,
            },
            config={"configurable": {"thread_id": user_phone}},
        )
        final_msg = result["messages"][-1]
        reply_text = (
            final_msg.content
            if isinstance(final_msg.content, str)
            else "".join(
                block.get("text", "")
                for block in final_msg.content
                if isinstance(block, dict)
            )
        )
        if reply_text.strip():
            send_text_message(user_phone, reply_text.strip())
    except Exception as exc:
        send_text_message(user_phone, f"Couldn't fetch that track right now: {exc}")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/webhook")
def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    body = await request.json()
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                msg_id = msg.get("id")
                if not msg_id or msg_id in SEEN_MESSAGE_IDS:
                    continue
                SEEN_MESSAGE_IDS.append(msg_id)

                if msg.get("type") == "text":
                    user_phone = msg["from"]
                    user_text = msg["text"]["body"]
                    background_tasks.add_task(run_agent_and_reply, user_phone, user_text)

    return {"status": "received"}