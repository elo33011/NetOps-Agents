"""A2A client: read an agent's card, send it a message, follow the task.

    python -m extension_a2a.client cards
    python -m extension_a2a.client ask dc-agent "What MTU is on your link to the branch?"
"""
import asyncio
import json
import sys
import uuid

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.client.errors import AgentCardResolutionError
from a2a.helpers import get_artifact_text, get_message_text
from a2a.types import AgentCard, Message, Part, Role, SendMessageRequest, TaskState
from google.protobuf.json_format import MessageToDict

from extension_a2a import registry
from step6_identity import identity

TIMEOUT = 600  # an agent can take minutes to answer


async def card(base_url: str, http: httpx.AsyncClient) -> AgentCard:
    return await A2ACardResolver(http, base_url).get_agent_card()


async def ask(base_url: str, text: str, token: str, context_id: str | None = None,
              on_step=None, http: httpx.AsyncClient | None = None) -> dict:
    """Send one message and wait for the task to end. The token says who is asking.
    The same context_id continues a conversation."""
    own = http is None
    http = http or httpx.AsyncClient(timeout=TIMEOUT)
    http.headers["Authorization"] = f"Bearer {token}"
    try:
        client = await create_client(base_url, ClientConfig(httpx_client=http))
        message = Message(role=Role.ROLE_USER, message_id=str(uuid.uuid4()),
                          context_id=context_id or str(uuid.uuid4()), parts=[Part(text=text)])
        result = {"state": "unknown", "answer": "", "task_id": None, "context_id": message.context_id}
        async for event in client.send_message(SendMessageRequest(message=message)):
            if event.HasField("task"):
                result["task_id"] = event.task.id
                status = event.task.status
            elif event.HasField("status_update"):
                status = event.status_update.status
            elif event.HasField("artifact_update"):
                result["answer"] += get_artifact_text(event.artifact_update.artifact)
                continue
            else:
                continue
            result["state"] = TaskState.Name(status.state).removeprefix("TASK_STATE_").lower()
            if status.HasField("message"):
                note = get_message_text(status.message)
                if result["state"] == "failed":
                    result["answer"] = note
                elif on_step:
                    on_step(note)
        return result
    finally:
        if own:
            await http.aclose()


async def main() -> int:
    args = sys.argv[1:]
    if args == ["cards"]:
        async with httpx.AsyncClient() as http:
            for name in registry.AGENTS:
                try:
                    print(json.dumps(MessageToDict(await card(registry.url(name), http)), indent=2))
                except AgentCardResolutionError:
                    print(f"{name} is not running. Start it: python -m extension_a2a.server {name}", file=sys.stderr)
        return 0
    if len(args) == 3 and args[0] == "ask" and args[1] in registry.AGENTS:
        result = await ask(registry.url(args[1]), args[2], identity.issue("operator", args[1]),
                           on_step=lambda note: print(f"  .. {note}", flush=True))
        print(f"[task {result['state']}]\n{result['answer']}")
        return 0 if result["state"] == "completed" else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
