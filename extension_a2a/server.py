"""Serve one agent over A2A: an agent card to discover it, JSON-RPC to send it tasks.

    python -m extension_a2a.server wan-agent
"""
import json
import sys
import time

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import (AgentCapabilities, AgentCard, AgentInterface, AgentSkill, HTTPAuthSecurityScheme, Part,
                       SecurityRequirement, SecurityScheme, StringList, Task, TaskState, TaskStatus)
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import JSONResponse

from extension_a2a import brain, registry
from step6_identity import identity


def card(name: str) -> AgentCard:
    spec = registry.AGENTS[name]
    return AgentCard(
        name=name, description=spec["description"], version="0.1.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain"], default_output_modes=["text/plain"],
        skills=[AgentSkill(id="troubleshoot", name="Troubleshoot " + ", ".join(spec["devices"]),
                           description=spec["description"], tags=spec["tags"], examples=[spec["example"]])],
        supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", protocol_version="1.0",
                                             url=f"{registry.url(name)}/a2a")],
        # the card tells a caller how to prove who it is
        security_schemes={"agent-token": SecurityScheme(http_auth_security_scheme=HTTPAuthSecurityScheme(
            scheme="Bearer", bearer_format="JWT", description="Signed with the calling agent's own key"))},
        security_requirements=[SecurityRequirement(schemes={"agent-token": StringList()})])


def authenticate(headers: dict, me: str) -> dict:
    """Who is calling, and may they ask this agent? Returns the verified claims."""
    scheme, _, token = headers.get("authorization", "").partition(" ")
    claims = identity.verify(token if scheme == "Bearer" else "", audience=me)
    if me not in identity.REGISTER[claims["sub"]].get("may_ask", []):
        raise identity.Refused(f"{claims['sub']} may not ask {me}")
    return claims


class RequireIdentity:
    """Turn away any task request without a valid token. The agent card stays public."""

    def __init__(self, app, name: str):
        self.app, self.name = app, name

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/a2a":
            headers = {key.decode(): value.decode("latin-1") for key, value in scope["headers"]}
            try:
                authenticate(headers, self.name)
            except identity.Refused as refusal:
                identity.record("unverified", f"ask {self.name}", "deny", reason=str(refusal))
                return await JSONResponse({"error": f"Refused: {refusal}"}, 401)(scope, receive, send)
        await self.app(scope, receive, send)


def log(**entry) -> None:
    """Every message in and out, so the conversation between agents can be read afterwards."""
    registry.LOG.parent.mkdir(exist_ok=True)
    with registry.LOG.open("a") as out:
        out.write(json.dumps({"time": time.time(), **entry}) + "\n")


class Executor(AgentExecutor):
    """Turns an A2A task into a run of the agent behind it."""

    def __init__(self, name: str, run=brain.run):
        self.name, self.run = name, run
        # (caller, A2A contextId) -> the agent's memory of that conversation. One caller cannot resume another's
        self.sessions: dict[tuple[str, str], str] = {}

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        # from the signed token, never from what the message says about itself
        claims = authenticate(context.call_context.state["headers"], self.name)
        sender, hops = claims["sub"], int(claims.get("hop", 0))
        identity.record(sender, f"ask {self.name}", "allow", token=claims["jti"])
        task_id, context_id, question = context.task_id, context.context_id, context.get_user_input()
        about = {"agent": self.name, "peer": sender, "task_id": task_id, "context_id": context_id}
        log(kind="request", text=question, **about)

        if context.current_task is None:
            await event_queue.enqueue_event(Task(
                id=task_id, context_id=context_id, history=[context.message],
                status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED)))
        updater = TaskUpdater(event_queue, task_id, context_id)
        await updater.start_work()

        async for kind, value in self.run(self.name, question, hops, context_id, self.sessions.get((sender, context_id))):
            if kind == "step":
                log(kind="step", text=value, **about)
                await updater.start_work(updater.new_agent_message([Part(text=value)]))
            elif kind == "done":
                self.sessions[sender, context_id] = value["session_id"]
                log(kind="reply", text=value["answer"], tokens=value["tokens"], cost_usd=value["cost_usd"], **about)
                await updater.add_artifact([Part(text=value["answer"])], name="answer")
                await updater.complete()
            else:
                log(kind="error", text=value, **about)
                await updater.failed(updater.new_agent_message([Part(text=value)]))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        await TaskUpdater(event_queue, context.task_id, context.context_id).cancel()


def app(name: str, run=brain.run) -> Starlette:
    agent_card = card(name)
    handler = DefaultRequestHandler(agent_executor=Executor(name, run), task_store=InMemoryTaskStore(),
                                    agent_card=agent_card)
    return Starlette(routes=create_agent_card_routes(agent_card) + create_jsonrpc_routes(handler, rpc_url="/a2a"),
                     middleware=[Middleware(RequireIdentity, name=name)])


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in registry.AGENTS:
        sys.exit(f"Usage: python -m extension_a2a.server <{' | '.join(registry.AGENTS)}>")
    # Local only: callers are authenticated, but the traffic is not encrypted
    uvicorn.run(app(sys.argv[1]), host="127.0.0.1", port=registry.AGENTS[sys.argv[1]]["port"], log_level="warning")
