import os
import traceback
from collections import deque
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from langchain_core.messages import HumanMessage

load_dotenv()

from agent import music_graph
from whatsapp import send_text_message

app = FastAPI()
VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "")
SEEN_MESSAGE_IDS: deque[str] = deque(maxlen=500)


def run_agent_and_reply(user_phone: str, text: str) -> None:
    print(f"[AGENT START] from={user_phone} text={text!r}", flush=True)
    try:
        result = music_graph.invoke(
            {
                "messages": [HumanMessage(content=text)],
                "user_phone": user_phone,
            },
            config={"configurable": {"thread_id": user_phone}},
        )

        # Print the LangGraph trace so you can see every tool call and tool result
        for m in result["messages"][-4:]:
            print(f"  [GRAPH MSG] {m.type}: {str(m.content)[:200]}", flush=True)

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
        print(f"[AGENT REPLY] {reply_text!r}", flush=True)
        if reply_text.strip():
            resp = send_text_message(user_phone, reply_text.strip())
            print(f"[WHATSAPP SENT] {resp}", flush=True)
    except Exception as exc:
        resp_body = getattr(getattr(exc, "response", None), "text", "")
        print(f"[AGENT ERROR] {exc} | body={resp_body}", flush=True)
        traceback.print_exc()
        try:
            resp = send_text_message(user_phone, f"Couldn't fetch that track right now: {exc}")
            print(f"[WHATSAPP ERROR SENT] {resp}", flush=True)
        except Exception as send_exc:
            send_body = getattr(getattr(send_exc, "response", None), "text", "")
            print(f"[WHATSAPP SEND FAILED] {send_exc} | body={send_body}", flush=True)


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

            for status in value.get("statuses", []):
                print(
                    f"[META STATUS] status={status.get('status')} "
                    f"recipient={status.get('recipient_id')} errors={status.get('errors')}",
                    flush=True,
                )

            for msg in value.get("messages", []):
                msg_id = msg.get("id")
                print(
                    f"[INCOMING MSG] id={msg_id} type={msg.get('type')} from={msg.get('from')}",
                    flush=True,
                )
                if not msg_id or msg_id in SEEN_MESSAGE_IDS:
                    continue
                SEEN_MESSAGE_IDS.append(msg_id)

                if msg.get("type") == "text":
                    user_phone = msg["from"]
                    user_text = msg["text"]["body"]
                    background_tasks.add_task(run_agent_and_reply, user_phone, user_text)

    return {"status": "received"}