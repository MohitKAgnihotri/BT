"""Real HTTP workspace with an offline agent; used only by browser tests."""
import asyncio
from pathlib import Path
import sys

from aiohttp import web

from bt_mvp.gui import DemoAgent, create_workspace, make_app


async def main():
    workspace = create_workspace("# Goals\n\nHi 😀 hi hi. Build it.\n\n# Ops\n\nOwn it.\n",
                                 title="Browser spec", source={"demo": True},
                                 copilot=DemoAgent(delay=0.02))
    runner = web.AppRunner(make_app(workspace))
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
