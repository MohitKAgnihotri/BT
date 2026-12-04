import asyncio
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from acp import PROTOCOL_VERSION, Agent, InitializeResponse, NewSessionResponse, PromptResponse, run_agent
from acp.schema import AgentMessageChunk, PermissionOption, TextContentBlock, ToolCallUpdate


HOME = Path.home()
CONFIG_PATH = HOME / "fake-acp-config.json"
LOG_PATH = HOME / "fake-acp.jsonl"


def record(event, **fields):
    with LOG_PATH.open("a", encoding="utf-8") as log:
        log.write(json.dumps({"event": event, **fields}) + "\n")


def model_data(value):
    return value.model_dump(mode="json", by_alias=True) if value is not None else None


def mode():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["mode"]


class FakeAgent(Agent):
    def on_connect(self, conn):
        self.conn = conn

    async def initialize(
        self,
        protocol_version,
        client_info=None,
        client_capabilities=None,
        **kwargs,
    ):
        record(
            "initialize",
            protocol_version=protocol_version,
            client_info=model_data(client_info),
            client_capabilities=model_data(client_capabilities),
        )
        current_mode = mode()
        if current_mode == "process_failure":
            raise SystemExit(17)
        if current_mode == "auth_failure":
            raise RuntimeError("Copilot authentication required")
        if current_mode == "initialize_slow":
            await asyncio.sleep(0.3)
        return InitializeResponse(protocol_version=PROTOCOL_VERSION)

    async def new_session(self, cwd, mcp_servers=None, **kwargs):
        session_id = uuid4().hex
        record("session", session_id=session_id, cwd=cwd, mcp_servers=mcp_servers)
        return NewSessionResponse(session_id=session_id)

    async def prompt(self, session_id, prompt, **kwargs):
        current_mode = mode()
        prompt_text = "".join(block.text for block in prompt if isinstance(block, TextContentBlock))
        record("prompt", session_id=session_id, text=prompt_text, argv=sys.argv[1:])

        if current_mode == "permission":
            response = await self.conn.request_permission(
                session_id=session_id,
                options=[
                    PermissionOption(option_id="allow", name="Allow", kind="allow_once"),
                    PermissionOption(option_id="deny", name="Deny", kind="reject_once"),
                ],
                tool_call=ToolCallUpdate(tool_call_id="fake-tool-call", title="Run a tool"),
            )
            record("permission", outcome=response.outcome.outcome)

        if current_mode == "slow":
            await asyncio.sleep(1)
        if current_mode == "other_session":
            await self.conn.session_update(
                session_id="unrequested-session",
                update=AgentMessageChunk(
                    content=TextContentBlock(text="Text from another session")
                ),
            )

        if current_mode != "empty":
            text = "Reply for requested session"
            if current_mode == "reply":
                text = prompt_text
            await self.conn.session_update(
                session_id=session_id,
                update=AgentMessageChunk(content=TextContentBlock(text=text)),
            )

        stop_reason = "max_tokens" if current_mode == "incomplete" else "end_turn"
        return PromptResponse(stop_reason=stop_reason)

    async def cancel(self, session_id, **kwargs):
        record("cancel", session_id=session_id)


record(
    "process",
    argv=sys.argv[1:],
    cwd=os.getcwd(),
    cwd_entries=os.listdir(),
)
asyncio.run(run_agent(FakeAgent()))
