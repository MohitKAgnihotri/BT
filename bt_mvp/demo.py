"""Scripted offline responses exercising the real workspace protocol."""
import asyncio
import json
from types import SimpleNamespace


class DemoAgent:
    agent_name = "bt-demo-agent"
    agent_version = "demo"

    def __init__(self, delay=0.4):
        self.delay = delay

    async def run_role(self, role_id, prompt, *, timeout_seconds, on_text=None):
        marker = "Spec sections (JSON): "
        sections = json.JSONDecoder().raw_decode(prompt.split(marker, 1)[1])[0]
        section = next((s for s in sections if s["heading"] == "Goals"), sections[0])
        messages = [
            {"kind": "finding", "section": section["id"],
             "body": f"Demo response from {role_id}: define measurable acceptance criteria."},
            {"kind": "question", "section": section["id"], "addressed_to": ["human"],
             "body": f"@human Who owns operations and the availability target? ({role_id})"},
        ]
        if "Read the other participants' messages" in prompt:
            messages = [
                {"kind": "challenge", "section": section["id"],
                 "body": f"Demo challenge from {role_id}: availability remains unsupported."},
                {"kind": "agreement", "section": section["id"],
                 "body": f"Demo agreement from {role_id}: define acceptance criteria."}]
        elif "Summarize the discussion for the human" in prompt:
            messages = [{"kind": "summary", "section": section["id"],
                         "body": "Demo synthesis: consensus on acceptance criteria; ownership "
                                 "and availability remain human decisions."}]
        elif role_id == "implementation-specialist":
            messages.append({
                "kind": "proposal", "section": section["id"],
                "body": "Add explicit acceptance criteria.",
                "suggestion": {"section_id": section["id"], "base_digest": section["digest"],
                               "replacement": section["markdown"].rstrip()
                               + "\n\nAcceptance criteria: availability and threat model stated.\n\n"}})
        text = json.dumps({"messages": messages})
        if on_text:
            for index in range(0, len(text), 80):
                await asyncio.sleep(self.delay / 10)
                on_text(text[index:index + 80])
        else:
            await asyncio.sleep(self.delay)
        return SimpleNamespace(text=text, stop_reason="end_turn")
