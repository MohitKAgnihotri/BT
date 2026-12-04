"""Real HTTP workspace with an offline agent; used only by browser tests."""
import asyncio
from pathlib import Path
import sys

from aiohttp import web

from bt_mvp.gui import DemoAgent, create_workspace, make_app
from bt_mvp.publishing import Publisher, bind_source


async def main():
    workspace = create_workspace("# Goals\n\nHi 😀 hi hi. Build it.\n\n# Ops\n\nOwn it.\n",
                                 title="Browser spec", source={"demo": True},
                                 copilot=DemoAgent(delay=0.4))
    publisher = None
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
    runner = web.AppRunner(make_app(workspace, publisher=publisher))
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    Path(sys.argv[1], "ready").write_text(f"http://127.0.0.1:{port}/")
    try:
        await asyncio.Event().wait()
    finally:
        await workspace.close()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
