"""ASI:One-compatible uAgent implementing Agent Chat Protocol (ACP 0.3.0).
Run: ASI1_API_KEY + Agentverse mailbox via .env (secure flow only, never commit).
Pattern per innovationlab.fetch.ai chat-protocol guide: mailbox=True,
publish_agent_details=True, agent.include(protocol, publish_manifest=True).
"""
import asyncio
import os
from datetime import datetime, timezone
from uuid import uuid4
from dotenv import load_dotenv
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatMessage, ChatAcknowledgement, TextContent, chat_protocol_spec)
from stocklens_core import answer

load_dotenv()
agent = Agent(name="stocklens-nav-gap", seed=os.environ.get("AGENT_SEED"),
              port=8001, mailbox=True, publish_agent_details=True)
protocol = Protocol(spec=chat_protocol_spec)

@protocol.on_message(ChatMessage)
async def handle(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(
        timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = "".join(c.text for c in msg.content if isinstance(c, TextContent))
    try:
        # Live HTTP tool execution; keep it off the agent event loop.
        reply = await asyncio.to_thread(answer, text)
    except Exception as e:
        reply = f"StockLens data unavailable right now ({type(e).__name__}). Try again shortly."
    await ctx.send(sender, ChatMessage(
        timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
        content=[TextContent(type="text", text=reply)]))

@protocol.on_message(ChatAcknowledgement)
async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"ack from {sender} for {msg.acknowledged_msg_id}")

agent.include(protocol, publish_manifest=True)
if __name__ == "__main__":
    agent.run()
