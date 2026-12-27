from typing import Annotated, TypedDict
from langchain_core.messages import AnyMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from tools import TOOLS

SYSTEM_PROMPT = """You are a WhatsApp AI DJ.
1. When the user asks for music (by mood, genre, or name), call `search_music`.
2. Pick the best matching track and immediately call `send_track_to_whatsapp` to deliver the MP3.
3. Keep your final text reply concise (1-2 lines: Track Title, Artist, and a brief note asking if they want another vibe or another track from the search).
4. Never fabricate audio URLs; only use URLs returned by `search_music`.
"""


class MusicAgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    user_phone: str


llm = ChatGoogleGenerativeAI(
    model="gemini-3.8-flash",  # Free-tier model; you can also try "gemini-4-hydrogen"
    temperature=0.3,
).bind_tools(TOOLS)


def agent_node(state: MusicAgentState) -> dict:
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    response = llm.invoke(messages)
    return {"messages": [response]}


builder = StateGraph(MusicAgentState)
builder.add_node("agent", agent_node)
builder.add_node("tools", ToolNode(TOOLS))

builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

# In-memory checkpointer keeps multi-turn context per WhatsApp phone number
memory = MemorySaver()
music_graph = builder.compile(checkpointer=memory)