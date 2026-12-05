"""Local-first HTTP shell for the collaborative workspace."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

from aiohttp import web

from bt_mvp.confluence import ConfluenceReadError, fetch_page, fetch_draft
from bt_mvp.demo import DemoAgent
from bt_mvp.workspace import Workspace, render_workspace_report
from bt_mvp.workspace_api import register_routes


MAX_PAGE_CHARACTERS = 40000
AUTH_HEADER = "x-bt-workspace"
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1", "[::1]"}
_STATIC = Path(__file__).with_name("static")
_ASSETS = {"app.js", "api.js", "document.js", "discussion.js", "history.js", "workspace.css"}


def create_workspace(markdown, *, title, source, copilot):
    return Workspace(copilot, title=title, markdown=markdown, source=source)


def make_app(workspace, *, token=None, extra_hosts=None, publisher=None):
    allowed_hosts = LOCAL_HOSTNAMES | {h.lower() for h in (extra_hosts or set())}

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
            "img-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; "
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

    async def state(request):
        if token and not authorized(request):
            return web.json_response({"error": "missing workspace header"}, status=403)
        return web.json_response(workspace.snapshot())

    async def report(request):
        if token and not authorized(request):
            return web.json_response({"error": "missing workspace header"}, status=403)
        return web.Response(text=render_workspace_report(workspace), content_type="text/markdown")

    async def events(request):
        if not authorized(request, events=True):
            return web.json_response({"error": "missing workspace header"}, status=403)
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream",
                                               "Cache-Control": "no-store"})
        await response.prepare(request)
        queue = workspace.subscribe()
        try:
            await response.write(("data: " + json.dumps(
                {"type": "snapshot", "state": workspace.snapshot()}) + "\n\n").encode())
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
            workspace.unsubscribe(queue)
        return response

    app.router.add_get("/", index)
    app.router.add_get("/static/{name}", asset)
    app.router.add_get("/api/state", state)
    app.router.add_get("/api/events", events)
    app.router.add_get("/api/report", report)
    register_routes(app, workspace, authorized, publisher=publisher)
    return app


async def serve(workspace, host, port, *, token=None, extra_hosts=None, publisher=None):
    runner = web.AppRunner(make_app(workspace, token=token, extra_hosts=extra_hosts,
                                    publisher=publisher))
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
    markdown, title, source = "", "Untitled spec", {}
    source_html = None
    try:
        if args.page_url:
            page = fetch_page(args.page_url)
            markdown, title = page.body_markdown, page.title
            source = {"url": page.source_url, "page_id": page.page_id, "version": page.version,
                      "type": page.content_type,
                      "retrieved_at": page.retrieved_at.isoformat()}
            if not restoring and not args.demo and page.content_type == "page":
                source_html = fetch_draft(args.page_url, draft=False)
                if page.version != source_html.published_version:
                    raise ValueError("Source changed during import; reimport")
        elif args.spec:
            markdown = Path(args.spec).read_text(encoding="utf-8")
            title, source = args.spec, {"file": args.spec}
        elif not restoring:
            print("Provide --spec or --page-url.")
            return 1
        if len(markdown) > MAX_PAGE_CHARACTERS:
            raise ValueError("spec exceeds the 40000-character limit")
        if not args.demo and not args.yes:
            print("The spec and discussion will be sent to Copilot under your account policy.")
            if not sys.stdin.isatty() or input("Type y to continue: ") != "y":
                print("Transfer not confirmed; no Copilot session was started.")
                return 1
        lock = _lock_store(args.store)
    except (OSError, ValueError, ConfluenceReadError) as exc:
        print(f"Workspace startup failed ({type(exc).__name__}).")
        return 1

    async def run():
        if args.demo:
            backend = DemoAgent()
        else:
            from bt_mvp.copilot import CopilotAcpClient
            backend = await CopilotAcpClient().__aenter__()
        try:
            workspace = (Workspace.restore(backend, args.store) if restoring else
                         create_workspace(markdown, title=title, source=source, copilot=backend))
            workspace.store_path = args.store
            if args.demo:
                workspace.source = {**workspace.source, "demo": True}
            from bt_mvp.publishing import Publisher, bind_source
            if source_html:
                bind_source(workspace, source_html)
            extra = {os.environ["BT_PUBLIC_HOST"]} if os.environ.get("BT_PUBLIC_HOST") else set()
            runner = await serve(workspace, args.host, args.port, token=token, extra_hosts=extra,
                                 publisher=Publisher() if not args.demo else None)
            print(f"Workspace running at http://{args.host}:{args.port}/ (Ctrl-C to stop)", flush=True)
            if not workspace.messages:
                workspace.start()
            try:
                await asyncio.Event().wait()
            finally:
                await workspace.close()
                await runner.cleanup()
        finally:
            if not args.demo:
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
