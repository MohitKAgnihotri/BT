"""Validated HTTP operations for a single collaborative workspace."""
from dataclasses import asdict
import json

from aiohttp import web

from bt_mvp.rendering import diff_text
from bt_mvp.workspace import WorkspaceConflict


def register_routes(app, get_workspace, authorized, *, publisher=None):
    async def dispatch(request):
        if not authorized(request):
            return web.json_response({"error": "missing workspace header"}, status=403)
        workspace = get_workspace()
        if workspace is None:
            return web.json_response({"error": "Open a page first"}, status=409)
        try:
            data = await request.json() if request.can_read_body else {}
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            for key, value in data.items():
                if key in {"body", "markdown", "note", "kind", "display_name", "reaction",
                           "outcome", "rationale", "status", "reason", "participant_id"}:
                    if not isinstance(value, str):
                        raise ValueError(f"{key} must be a string")
            actor = data.get("participant_id", "human")
            action = request.match_info.get("action", "")
            entity_id = request.match_info.get("id")
            path = request.path
            if (path == "/api/spec" or path.startswith("/api/publish/")
                    or ("/edit/" in path and action == "apply")):
                workspace._require_editable()
            if entity_id is not None:
                collection = workspace.threads if "/threads/" in path else {
                    m.id: m for m in workspace.messages}
                if entity_id not in collection:
                    raise web.HTTPNotFound()
            if path == "/api/messages":
                if "recipients" in data and not isinstance(data["recipients"], list):
                    raise ValueError("recipients must be a list of known agent IDs")
                result = workspace.post_human_message(
                    data.get("body", ""), thread_id=data.get("thread_id"),
                    section=data.get("section"), kind=data.get("kind", "comment"),
                    participant_id=actor, anchor=data.get("anchor"),
                    replies_to=data.get("replies_to"), recipients=data.get("recipients"))
            elif path == "/api/spec":
                version = data.get("expected_version")
                if type(version) is not int:
                    raise ValueError("expected_version is required")
                result = workspace.edit_spec(data.get("markdown", ""), data.get("note", ""),
                                             expected_version=version, participant_id=actor)
            elif path == "/api/participants":
                result = workspace.register_participant(data.get("display_name", ""))
            elif path == "/api/collaboration":
                result = workspace.set_peer_collaboration(data.get("enabled"), actor)
            elif path == "/api/debate":
                workspace.start_debate_round()
                result = {"ok": True}
            elif path == "/api/synthesize":
                workspace.request_synthesis()
                result = {"ok": True}
            elif path == "/api/decision":
                version = data.get("expected_version")
                if type(version) is not int:
                    raise ValueError("expected_version is required")
                if version != workspace.spec.version:
                    raise WorkspaceConflict("decision is based on an old spec")
                result = workspace.record_decision(data.get("outcome", ""),
                                                    data.get("rationale", ""), participant_id=actor)
            elif path.endswith("/reaction"):
                result = workspace.set_reaction(entity_id, actor, data.get("reaction", ""))
            elif path.endswith("/answer"):
                result = workspace.answer_question(entity_id, actor)
            elif "/threads/" in path:
                result = workspace.set_thread_status(entity_id, data.get("status", ""), actor,
                                                      data.get("reason", ""))
            elif "/edit/" in path:
                if action not in {"apply", "reject"}:
                    raise web.HTTPNotFound()
                if type(data.get("expected_version")) is not int:
                    raise ValueError("expected_version is required")
                result = workspace.resolve_edit(entity_id, "applied" if action == "apply" else "rejected",
                                                 expected_version=data["expected_version"],
                                                 participant_id=actor)
            elif path == "/api/history":
                result = {"versions": workspace.snapshot()["spec_versions"]}
            elif path == "/api/history/compare":
                versions = {s.version: s for s in workspace.specs}
                old = versions[int(request.query["from"])]
                new = versions[int(request.query["to"])]
                result = {"from": old.version, "to": new.version,
                          "diff": diff_text(old.markdown, new.markdown)}
            elif path == "/api/publish/prepare" and publisher is not None:
                result = await publisher.prepare(workspace)
            elif path == "/api/publish/confirm" and publisher is not None:
                result = await publisher.confirm(workspace, data.get("preparation_id", ""), actor)
            else:
                raise web.HTTPNotFound()
            return web.json_response(asdict(result) if hasattr(result, "__dataclass_fields__") else result)
        except WorkspaceConflict as exc:
            return web.json_response({"error": str(exc)}, status=409)
        except (ValueError, KeyError, TypeError) as exc:
            return web.json_response({"error": str(exc) if isinstance(exc, ValueError)
                                     else "invalid request fields"}, status=400)
        except OSError:
            return web.json_response({"error": "local workspace operation failed"}, status=503)

    for path in ("/api/messages", "/api/participants", "/api/collaboration", "/api/debate", "/api/synthesize",
                 "/api/decision", "/api/messages/{id}/reaction", "/api/messages/{id}/answer",
                 "/api/threads/{id}/status", "/api/messages/{id}/edit/{action}",
                 "/api/publish/prepare", "/api/publish/confirm"):
        app.router.add_post(path, dispatch)
    app.router.add_put("/api/spec", dispatch)
    app.router.add_get("/api/history", dispatch)
    app.router.add_get("/api/history/compare", dispatch)
