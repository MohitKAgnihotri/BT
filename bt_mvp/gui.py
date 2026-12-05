"""Local-first HTTP shell for the collaborative workspace."""
import argparse
import asyncio
from dataclasses import dataclass, asdict
import json
import hashlib
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import uuid

from aiohttp import web

from bt_mvp.confluence import ConfluenceReadError, fetch_page, fetch_draft, fetch_rich_page
from bt_mvp.rich_document import normalize_rich_page, RichDocument
from bt_mvp.rich_rendering import validate_rich_document
from bt_mvp.rich_media import AssetStage
from bt_mvp.demo import DemoAgent
from bt_mvp.copilot import CopilotError
from bt_mvp.publishing import Publisher, bind_source
from bt_mvp.workspace import Workspace, render_workspace_report
from bt_mvp.workspace_api import register_routes


MAX_PAGE_CHARACTERS = 40000
AUTH_HEADER = "x-bt-workspace"
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1", "[::1]"}
_STATIC = Path(__file__).with_name("static")
_ASSETS = {"app.js", "api.js", "document.js", "discussion.js", "history.js", "workspace.css"}


@dataclass(frozen=True)
class ImportPreview:
    preview_id: str
    mode: str
    page: object
    publication_source: object
    rich_document: RichDocument | None
    asset_stage: AssetStage | None = None


def _read_rich_page(url, *, retrieve_images=False):
    page = fetch_rich_page(url)
    document = normalize_rich_page(page)
    validate_rich_document(document)
    stage = None
    try:
        if retrieve_images:
            from bt_mvp.rich_media import acquire_images
            stage = AssetStage()
            assets = acquire_images(page, document, stage=stage, deadline=time.monotonic() + 180)
            document = normalize_rich_page(page, assets=assets)
            validate_rich_document(document)
        return page, document, stage
    except BaseException:
        if stage:
            stage.discard()
        raise


def create_workspace(markdown, *, title, source, copilot):
    return Workspace(copilot, title=title, markdown=markdown, source=source)


def _read_page(url, *, include_html, allow_lossy=False):
    page = fetch_page(url, allow_lossy=allow_lossy)
    if len(page.body_markdown) > MAX_PAGE_CHARACTERS:
        raise ValueError("spec exceeds the 40000-character limit")
    html = None
    if include_html and page.content_type == "page" and not page.lossy_conversion:
        html = fetch_draft(url, draft=False)
        if page.version != html.published_version:
            raise ValueError("Source changed during import; reimport")
    return page, html


def _page_source(page):
    source = {"url": page.source_url, "page_id": page.page_id, "version": page.version,
              "type": page.content_type, "retrieved_at": page.retrieved_at.isoformat()}
    if page.lossy_conversion:
        source.update(text_only=True, lost_features=list(page.lost_features))
    return source


def make_app(workspace, *, token=None, extra_hosts=None, publisher=None,
             demo=False, store_path=None):
    allowed_hosts = LOCAL_HOSTNAMES | {h.lower() for h in (extra_hosts or set())}
    session = {"workspace": workspace}
    preview = None
    import_lock = asyncio.Lock()
    provider = None
    backend = None
    generation = 0
    workers = set()
    ephemeral_assets = None

    def current_workspace():
        return session["workspace"]

    @web.middleware
    async def host_guard(request, handler):
        try:
            host = request.url.host.lower()
        except ValueError:
            return web.json_response({"error": "invalid host"}, status=403)
        if host not in allowed_hosts:
            return web.json_response({"error": "untrusted host"}, status=403)
        response = await handler(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "style-src-attr 'unsafe-inline'; img-src blob:; "
            "frame-src 'none'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'")
        return response

    app = web.Application(middlewares=[host_guard], client_max_size=1024 * 1024)

    def authorized(request, *, events=False):
        expected = token or "1"
        if request.headers.get(AUTH_HEADER) == expected:
            return True
        return (events or bool(token)) and request.query.get("token") == expected

    async def index(request):
        return web.FileResponse(_STATIC / "workspace.html")

    async def asset(request):
        name = request.match_info["name"]
        if name not in _ASSETS:
            raise web.HTTPNotFound()
        return web.FileResponse(_STATIC / name)

    async def image_asset(request):
        if request.headers.get(AUTH_HEADER) != (token or "1"):
            return web.json_response({"error": "missing workspace header"}, status=403)
        asset_id = request.match_info["asset_id"]
        current = current_workspace()
        if (not re.fullmatch(r"[a-f0-9]{64}", asset_id) or current is None
                or current.document_kind != "rich" or current.asset_root is None):
            raise web.HTTPNotFound()
        member = next((a for a in current.document.assets
                       if a.asset_id == asset_id and a.status == "verified"), None)
        if member is None:
            raise web.HTTPNotFound()
        path = current.asset_root / asset_id
        try:
            if (current.asset_root.is_symlink() or path.is_symlink()
                    or not path.is_file() or path.stat().st_size != member.size_bytes):
                raise ValueError()
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != asset_id:
                raise ValueError()
        except (OSError, ValueError):
            return web.json_response({"error": "Stored image unavailable or changed"}, status=404)
        return web.Response(body=raw, content_type=member.mime_type,
                            headers={"Cache-Control": "private, no-store"})

    async def state(request):
        if token and not authorized(request):
            return web.json_response({"error": "missing workspace header"}, status=403)
        current = current_workspace()
        return web.json_response(current.snapshot() if current else
                                 {"needs_import": True, "demo": demo})

    async def report(request):
        if token and not authorized(request):
            return web.json_response({"error": "missing workspace header"}, status=403)
        current = current_workspace()
        if current is None:
            return web.json_response({"error": "Open a page first"}, status=409)
        return web.Response(text=render_workspace_report(current), content_type="text/markdown")

    async def events(request):
        if not authorized(request, events=True):
            return web.json_response({"error": "missing workspace header"}, status=403)
        current = current_workspace()
        if current is None:
            return web.json_response({"error": "Open a page first"}, status=409)
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream",
                                               "Cache-Control": "no-store"})
        await response.prepare(request)
        queue = current.subscribe()
        try:
            await response.write(("data: " + json.dumps(
                {"type": "snapshot", "state": current.snapshot()}) + "\n\n").encode())
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), 15)
                except asyncio.TimeoutError:
                    await response.write(b": keepalive\n\n")
                    continue
                await response.write(("data: " + json.dumps(event) + "\n\n").encode())
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            current.unsubscribe(queue)
        return response

    def invalidate_preview():
        nonlocal preview, generation
        generation += 1
        if preview and preview.asset_stage:
            preview.asset_stage.discard()
        preview = None

    async def preview_page(request):
        nonlocal preview
        if not authorized(request):
            return web.json_response({"error": "missing workspace header"}, status=403)
        async with import_lock:
            if current_workspace() is not None:
                return web.json_response({"error": "A review is already open; it cannot be replaced"},
                                         status=409)
            invalidate_preview()
            if request.method == "DELETE":
                return web.json_response({"ok": True})
            selected_generation = generation
        result = None
        try:
            data = await request.json()
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            if not isinstance(data.get("url"), str):
                raise ValueError("Provide a Confluence page URL")
            mode = data.get("mode", "markdown")
            if mode not in ("markdown", "rich"):
                raise ValueError("Review mode must be markdown or rich")
            retrieve = data.get("retrieve_images", False)
            if type(retrieve) is not bool:
                raise ValueError("Image retrieval consent must be boolean")
            if retrieve and mode != "rich":
                raise ValueError("Image retrieval is available only in rich review")
            worker = asyncio.create_task(asyncio.to_thread(
                _read_rich_page, data["url"], retrieve_images=retrieve) if mode == "rich" else
                asyncio.to_thread(_read_page, data["url"], include_html=not demo, allow_lossy=True))
            workers.add(worker)

            def finished(task):
                workers.discard(task)
                if not task.cancelled() and task.exception() is None:
                    result = task.result()
                    if mode == "rich" and selected_generation != generation and result[2]:
                        result[2].discard()
            worker.add_done_callback(finished)
            try:
                result = await asyncio.shield(worker)
            except asyncio.CancelledError:
                if selected_generation == generation:
                    invalidate_preview()
                raise
            async with import_lock:
                if (selected_generation != generation or current_workspace() is not None
                        or request.transport is None or request.transport.is_closing()):
                    if mode == "rich" and result[2]:
                        result[2].discard()
                    return web.json_response({"error": "Page preview changed; load again"}, status=409)
                page = result[0]
                document = result[1] if mode == "rich" else None
                preview = ImportPreview(uuid.uuid4().hex, mode, page,
                                        result[1] if mode == "markdown" else None,
                                        document, result[2] if mode == "rich" else None)
                payload = {"preview_id": preview.preview_id, "mode": mode, "title": page.title,
                           "source_url": page.source_url, "version": page.version,
                           "lost_features": page.lost_features, "type": page.content_type}
                if mode == "rich":
                    payload.update(read_only=True, fidelity=page.lossy_conversion,
                                   characters=sum(len(s.text) for s in document.sections),
                                   coverage=[asdict(c) for c in document.coverage],
                                   retrieve_images=retrieve)
                else:
                    payload.update(characters=len(page.body_markdown), text_only=page.lossy_conversion)
                return web.json_response(payload)
        except asyncio.CancelledError:
            if selected_generation == generation:
                invalidate_preview()
            if result is not None and mode == "rich" and result[2]:
                result[2].discard()
            raise
        except (ValueError, ConfluenceReadError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except OSError:
            return web.json_response({"error": "Native page read or storage unavailable"}, status=503)

    async def import_page(request):
        nonlocal preview, provider, backend, ephemeral_assets
        if not authorized(request):
            return web.json_response({"error": "missing workspace header"}, status=403)
        async with import_lock:
            if current_workspace() is not None:
                return web.json_response(
                    {"error": "A review is already open; it cannot be replaced"}, status=409)
            newly_adopted = ()
            imported = None
            adoption_attempted = False
            try:
                data = await request.json()
                if not isinstance(data, dict):
                    raise ValueError("JSON body must be an object")
                if preview is None or data.get("preview_id") != preview.preview_id:
                    return web.json_response(
                        {"error": "Page preview changed; load the page again"}, status=409)
                if not demo and data.get("allow_copilot") is not True:
                    raise ValueError("Confirm Copilot processing before starting the review")
                page, html = preview.page, preview.publication_source
                if preview.mode == "rich" and data.get("accept_rich_review") is not True:
                    raise ValueError("Acknowledge read-only rich review and coverage limitations")
                if (preview.mode == "markdown" and page.lossy_conversion
                        and data.get("accept_text_only") is not True):
                    raise ValueError("Acknowledge the incomplete text-only review before starting")
                if backend is None:
                    if demo:
                        backend = DemoAgent()
                    else:
                        from bt_mvp.copilot import CopilotAcpClient
                        client = CopilotAcpClient()
                        backend = await client.__aenter__()
                        provider = client
                asset_root = Path(str(store_path) + ".assets") if store_path else None
                if preview.asset_stage:
                    adoption_attempted = True
                    if asset_root is None:
                        if ephemeral_assets is None:
                            ephemeral_assets = tempfile.TemporaryDirectory(prefix="bt-workspace-assets-")
                        asset_root = Path(ephemeral_assets.name)
                    newly_adopted = preview.asset_stage.adopt(asset_root,
                                                              preview.rich_document.assets)
                imported = (Workspace(backend, title=page.title, source={},
                                      rich_document=preview.rich_document, asset_root=asset_root)
                            if preview.mode == "rich" else
                            create_workspace(page.body_markdown, title=page.title,
                                             source=_page_source(page), copilot=backend))
                imported.store_path = store_path
                if demo:
                    imported.source["demo"] = True
                if html:
                    bind_source(imported, html)
                if store_path:
                    imported._persist()
                session["workspace"] = imported
                invalidate_preview()
                imported.start()
                return web.json_response({"ok": True})
            except (ValueError, ConfluenceReadError) as exc:
                return web.json_response({"error": str(exc)}, status=400)
            except (OSError, CopilotError):
                return web.json_response(
                    {"error": "Could not open the review; check native approval, "
                              "authentication and workspace storage"}, status=503)
            finally:
                if imported is not current_workspace():
                    if imported is not None:
                        await imported.close()
                    for path in newly_adopted:
                        path.unlink(missing_ok=True)
                    if adoption_attempted:
                        invalidate_preview()

    async def cleanup(app):
        invalidate_preview()
        if workers:
            await asyncio.wait(tuple(workers), timeout=305)
        if workspace is None:
            current = current_workspace()
            if current is not None:
                await current.close()
            if provider is not None:
                await provider.__aexit__(None, None, None)
        if ephemeral_assets is not None:
            ephemeral_assets.cleanup()

    app.on_cleanup.append(cleanup)
    app.router.add_get("/", index)
    app.router.add_get("/static/{name}", asset)
    app.router.add_get("/api/state", state)
    app.router.add_get("/api/events", events)
    app.router.add_get("/api/report", report)
    app.router.add_get("/api/assets/{asset_id}", image_asset)
    app.router.add_post("/api/import/preview", preview_page)
    app.router.add_delete("/api/import/preview", preview_page)
    app.router.add_post("/api/import/confirm", import_page)
    register_routes(app, current_workspace, authorized, publisher=publisher)
    return app


async def serve(workspace, host, port, *, token=None, extra_hosts=None, publisher=None,
                demo=False, store_path=None):
    runner = web.AppRunner(make_app(workspace, token=token, extra_hosts=extra_hosts,
                                    publisher=publisher, demo=demo, store_path=store_path))
    await runner.setup()
    await web.TCPSite(runner, host, port).start()
    return runner


def _lock_store(path):
    if not path:
        return None
    handle = open(path + ".lock", "a+b")
    try:
        try:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except BaseException:
        handle.close()
        raise
    return handle


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collaborative spec workspace (local by default).")
    parser.add_argument("--host", default=os.environ.get("BT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("BT_PORT", "8377")))
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--spec")
    parser.add_argument("--page-url")
    parser.add_argument("--yes", action="store_true", help="confirm transfer to the agent backend")
    parser.add_argument("--store", help="private JSON workspace snapshot")
    args = parser.parse_args(argv)
    token = os.environ.get("BT_WORKSPACE_TOKEN") or None
    if args.host not in LOCAL_HOSTNAMES and not token:
        print("Refusing to bind a non-local address without BT_WORKSPACE_TOKEN set.")
        return 1
    restoring = bool(args.store and Path(args.store).exists())
    opening = not restoring and not args.spec and not args.page_url
    markdown, title, source = "", "Untitled spec", {}
    source_html = None
    try:
        if args.page_url:
            page, source_html = _read_page(args.page_url,
                                          include_html=not restoring and not args.demo)
            markdown, title = page.body_markdown, page.title
            source = _page_source(page)
        elif args.spec:
            markdown = Path(args.spec).read_text(encoding="utf-8")
            title, source = args.spec, {"file": args.spec}
        if len(markdown) > MAX_PAGE_CHARACTERS:
            raise ValueError("spec exceeds the 40000-character limit")
        if not opening and not args.demo and not args.yes:
            print("The spec and discussion will be sent to Copilot under your account policy.")
            if not sys.stdin.isatty() or input("Type y to continue: ") != "y":
                print("Transfer not confirmed; no Copilot session was started.")
                return 1
        lock = _lock_store(args.store)
    except (OSError, ValueError, ConfluenceReadError) as exc:
        print(f"Workspace startup failed ({type(exc).__name__}).")
        return 1

    async def run():
        if opening:
            backend = None
        elif args.demo:
            backend = DemoAgent()
        else:
            from bt_mvp.copilot import CopilotAcpClient
            backend = await CopilotAcpClient().__aenter__()
        try:
            workspace = (None if opening else
                         Workspace.restore(backend, args.store) if restoring else
                         create_workspace(markdown, title=title, source=source, copilot=backend))
            if workspace is not None:
                workspace.store_path = args.store
            if args.demo and workspace is not None:
                workspace.source = {**workspace.source, "demo": True}
            if source_html:
                bind_source(workspace, source_html)
            extra = {os.environ["BT_PUBLIC_HOST"]} if os.environ.get("BT_PUBLIC_HOST") else set()
            runner = await serve(workspace, args.host, args.port, token=token, extra_hosts=extra,
                                 publisher=Publisher() if not args.demo else None,
                                 demo=args.demo, store_path=args.store)
            print(f"Workspace running at http://{args.host}:{args.port}/ (Ctrl-C to stop)", flush=True)
            if workspace is not None and not workspace.messages:
                workspace.start()
            try:
                await asyncio.Event().wait()
            finally:
                if workspace is not None:
                    await workspace.close()
                await runner.cleanup()
        finally:
            if backend is not None and not args.demo:
                await backend.__aexit__(None, None, None)

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        return 0
    finally:
        if lock:
            lock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
