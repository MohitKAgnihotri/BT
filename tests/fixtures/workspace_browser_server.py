"""Real HTTP workspace with an offline agent; used only by browser tests."""
import asyncio
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import json
import io
import subprocess
import sys
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web

from bt_mvp.gui import DemoAgent, create_workspace, make_app
from bt_mvp.publishing import Publisher, bind_source
from bt_mvp.confluence import ConfluencePage, ConfluenceReadError, fetch_rich_page


async def main():
    patches = ExitStack()
    workspace = create_workspace("# Goals\n\nHi 😀 hi hi. Build it.\n\n# Ops\n\nOwn it.\n",
                                 title="Browser spec", source={"demo": True},
                                 copilot=DemoAgent(delay=0.4))
    publisher = None
    store_path = None
    if "--import-fixture" in sys.argv:
        workspace = None
        store_path = str(Path(sys.argv[1], "workspace.json"))

        def fetch(url, *, allow_lossy=False):
            if url.endswith("/Unavailable"):
                raise ConfluenceReadError("Page unavailable; check access and try again")
            page = ConfluencePage(url, "12345", "Imported design", "live_doc", "7",
                                  "# Goals\n\nBuild it.\n", False, datetime.now(timezone.utc))
            if url.endswith("/Rich"):
                return replace(page, lossy_conversion=True,
                               lost_features=("media", "macro:nested-table"))
            return page

        provider = MagicMock()
        provider.__aenter__ = AsyncMock(return_value=DemoAgent(delay=0.1))
        provider.__aexit__ = AsyncMock()
        patches.enter_context(patch("bt_mvp.gui.fetch_page", side_effect=fetch))
        def rich_native(args, **kwargs):
            if args[3] == "attachments":
                from PIL import Image
                stream = io.BytesIO()
                Image.new("RGB", (240, 120), "skyblue").save(stream, "PNG")
                raw = stream.getvalue()
                record = {"id": "att1", "fileId": "browser-image", "contentId": "12345",
                          "version": {"number": 2}, "mediaType": "image/png", "fileSize": len(raw)}
                if args[4] == "list":
                    data = {"results": [record], "_links": {}}
                elif args[4] == "get":
                    data = record
                else:
                    Path(args[args.index("--out") + 1]).write_bytes(raw)
                    data = {}
                return subprocess.CompletedProcess(args, 0, json.dumps({"data": data}), "")
            output = Path(args[args.index("--output-file") + 1])
            body = Path(__file__).with_name("confluence-rich.html").read_text()
            body = body.replace("<td>A</td>", "<td>😀 cell cell</td>")
            body += ('<script>alert("bad")</script><img src="https://invalid.example/media">'
                     '<p onclick="alert(1)"><a href="javascript:alert(1)">Unsafe link</a></p>')
            body += "<pre>\ncode\r\nnext</pre><table><tr>" + "<td>Wide</td>" * 30 + "</tr></table>"
            body += ("<p><strong>Do</strong> <em>not</em> deploy.</p>"
                     "<p>A <span>normal</span> inline word.</p>")
            if args[4].endswith("/Fidelity"):
                body += (
                    '<h1>Fidelity</h1>'
                    '<p>😀 A <strong>quoted</strong> phrase / A <strong>quoted</strong> phrase 😀.</p>'
                    '<div data-type="panel-info"><p>Body text</p></div>'
                    '<div data-type="layout-two-equal"><div data-type="column">Left</div>'
                    '<div data-type="column">Right</div></div>'
                    '<table data-layout="center"><tr><td>Centered layout</td></tr></table>'
                    '<table data-layout="wide"><tr><td>Wide layout</td></tr></table>'
                    '<table data-layout="full-width"><tr><td>Full width layout</td></tr></table>'
                    '<details><summary>Outer</summary><details><summary>Inner</summary>'
                    '<p>Deep quoted phrase</p></details></details>'
                    '<p>Before <span data-type="media-inline" data-media-id="browser-image" '
                    'data-alt="inline diagram"></span> after.</p>'
                    '<figure data-type="media-single" data-width="50" data-width-type="percentage" '
                    'data-layout="center">'
                    '<div data-type="media" data-id="browser-image" data-alt="Block diagram"></div>'
                    '<figcaption>Image caption</figcaption></figure>')
            output.write_text(body)
            return subprocess.CompletedProcess(args, 0, json.dumps({"request": {"urlOrId": args[4]}, "data": {
                "id": "12345", "title": "Imported rich design", "type": "page",
                "metadata": {"version": {"number": 7}},
                "body": {"format": "html", "outputFile": str(output)}}}), "")

        patches.enter_context(patch("bt_mvp.gui.fetch_rich_page",
            side_effect=lambda url: fetch_rich_page(url, runner=rich_native)))
        patches.enter_context(patch("bt_mvp.confluence._configured_native_command",
                                    side_effect=lambda command, runner, error: (command, rich_native)))
        patches.enter_context(patch("bt_mvp.copilot.CopilotAcpClient", return_value=provider))
    if "--publish-fixture" in sys.argv:
        from tests.test_mvp_publishing import NativeFixture, URL
        native = NativeFixture()
        native.html = ('<h1 data-local-id="000000000001">Goals</h1>'
                       '<p data-local-id="000000000002">Hi 😀 hi hi. Build it.</p>'
                       '<h1 data-local-id="000000000003">Ops</h1>'
                       '<p data-local-id="000000000004">Own it.</p>')
        workspace.source = {"url": URL, "page_id": "12345", "version": "7"}
        bind_source(workspace, native.fetch(URL, draft=False))
        publisher = Publisher(adapter=native)
    runner = web.AppRunner(make_app(workspace, publisher=publisher, store_path=store_path))
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    Path(sys.argv[1], "ready").write_text(f"http://127.0.0.1:{port}/")
    try:
        await asyncio.Event().wait()
    finally:
        if workspace is not None:
            await workspace.close()
        await runner.cleanup()
        patches.close()


if __name__ == "__main__":
    asyncio.run(main())
