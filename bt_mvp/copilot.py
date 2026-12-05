import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass
import tempfile
from typing import Any

from acp import PROTOCOL_VERSION, Client, RequestError, spawn_agent_process
from acp.schema import (
    AgentMessageChunk,
    ClientCapabilities,
    DeniedOutcome,
    Implementation,
    RequestPermissionResponse,
    TextContentBlock,
)
from pydantic import ValidationError

from .executables import NativeExecutableError, verified_executable


_INITIALIZATION_TIMEOUT_SECONDS = 30


class CopilotError(Exception):
    """Raised when a Copilot ACP role cannot complete successfully."""


@dataclass(frozen=True)
class CopilotReply:
    text: str
    stop_reason: str


class CopilotAcpClient(Client):
    def __init__(self) -> None:
        self._exit_stack: AsyncExitStack | None = None
        self._working_directory: tempfile.TemporaryDirectory[str] | None = None
        self._connection: Any = None
        self._process: Any = None
        self._session_text: dict[str, list[str]] = {}
        self._session_callbacks: dict[str, Any] = {}
        self.agent_name: str | None = None
        self.agent_version: str | None = None

    async def __aenter__(self) -> "CopilotAcpClient":
        self._exit_stack = AsyncExitStack()
        await self._exit_stack.__aenter__()
        self._working_directory = tempfile.TemporaryDirectory(prefix="bt-mvp-copilot-")
        self._exit_stack.callback(self._working_directory.cleanup)
        initialized = False
        try:
            executable = await asyncio.to_thread(verified_executable, "copilot")
            self._connection, self._process = await asyncio.wait_for(
                self._exit_stack.enter_async_context(
                    spawn_agent_process(
                        self,
                        executable,
                        "--acp",
                        "--available-tools",
                        "--no-custom-instructions",
                        cwd=self._working_directory.name,
                    )
                ),
                timeout=_INITIALIZATION_TIMEOUT_SECONDS,
            )
            initialize_response = await asyncio.wait_for(
                self._connection.initialize(
                    protocol_version=PROTOCOL_VERSION,
                    client_info=Implementation(name="BT local MVP", version="0.1.0"),
                    client_capabilities=ClientCapabilities(
                        _meta={"github.com/copilot": {"interactive": False}}
                    ),
                ),
                timeout=_INITIALIZATION_TIMEOUT_SECONDS,
            )
            agent_info = getattr(initialize_response, "agent_info", None)
            if agent_info is not None:
                self.agent_name = getattr(agent_info, "name", None)
                self.agent_version = getattr(agent_info, "version", None)
            initialized = True
        except NativeExecutableError as exc:
            raise CopilotError(
                "Copilot CLI is not approved; configure BT_NATIVE_EXECUTABLES "
                "with an explicitly approved local executable."
            ) from exc
        except asyncio.TimeoutError as exc:
            raise CopilotError("Copilot CLI initialization timed out") from exc
        except ValidationError as exc:
            raise CopilotError("Copilot CLI returned an invalid ACP initialization response") from exc
        except (OSError, RequestError) as exc:
            raise CopilotError(
                "Copilot CLI initialization failed; verify installation and existing authentication"
            ) from exc
        finally:
            if not initialized:
                await self._close()
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> bool:
        await self._close()
        return False

    async def _close(self) -> None:
        if self._exit_stack is not None:
            exit_stack = self._exit_stack
            self._exit_stack = None
            await exit_stack.aclose()
        self._connection = None
        self._process = None
        self._working_directory = None
        self._session_text.clear()
        self._session_callbacks.clear()

    async def request_permission(
        self, session_id: str, tool_call: Any, options: list[Any], **kwargs: Any
    ) -> RequestPermissionResponse:
        return RequestPermissionResponse(outcome=DeniedOutcome())

    async def session_update(self, session_id: str, update: Any, **kwargs: Any) -> None:
        if (
            session_id in self._session_text
            and isinstance(update, AgentMessageChunk)
            and isinstance(update.content, TextContentBlock)
        ):
            self._session_text[session_id].append(update.content.text)
            callback = self._session_callbacks.get(session_id)
            if callback is not None:
                callback(update.content.text)

    async def run_role(
        self, role_id: str, prompt: str, *, timeout_seconds: int,
        on_text: Any = None,
    ) -> CopilotReply:
        if self._connection is None or self._working_directory is None:
            raise CopilotError("Copilot ACP client is not open")
        if not role_id or not role_id.strip() or not prompt or not prompt.strip():
            raise CopilotError("Role ID and prompt must be non-empty")
        if timeout_seconds <= 0:
            raise CopilotError("Role timeout must be positive")

        session_state: dict[str, str] = {}

        async def run_prompt() -> CopilotReply:
            session = await self._connection.new_session(
                cwd=self._working_directory.name,
                mcp_servers=[],
            )
            session_state["session_id"] = session.session_id
            messages: list[str] = []
            self._session_text[session.session_id] = messages
            if on_text is not None:
                self._session_callbacks[session.session_id] = on_text
            try:
                response = await self._connection.prompt(
                    session_id=session.session_id,
                    prompt=[TextContentBlock(text=prompt)],
                )
            finally:
                self._session_text.pop(session.session_id, None)
                self._session_callbacks.pop(session.session_id, None)

            if response.stop_reason != "end_turn":
                raise CopilotError("Copilot role did not complete its turn")
            text = "".join(messages)
            if not text.strip():
                raise CopilotError("Copilot returned an empty role response")
            return CopilotReply(text=text, stop_reason=response.stop_reason)

        try:
            return await asyncio.wait_for(run_prompt(), timeout=timeout_seconds)
        except asyncio.TimeoutError as exc:
            session_id = session_state.get("session_id")
            if session_id is not None:
                try:
                    # Tell the agent to abandon the turn so it does not keep
                    # consuming model capacity after the role timed out.
                    await asyncio.wait_for(self._connection.cancel(session_id=session_id), timeout=5)
                except Exception:
                    pass
            raise CopilotError(f"Copilot role {role_id} timed out") from exc
        except ValidationError as exc:
            raise CopilotError(f"Copilot role {role_id} returned an invalid ACP response") from exc
        except (OSError, RequestError) as exc:
            raise CopilotError(
                f"Copilot role {role_id} failed; verify Copilot CLI availability and authentication"
            ) from exc
