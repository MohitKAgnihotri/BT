import argparse
import asyncio
import json
from pathlib import Path
import sys

from bt_mvp.confluence import ConfluenceReadError, ConfluencePage, fetch_page
from bt_mvp.copilot import CopilotAcpClient, CopilotError
from bt_mvp.report import render_report
from bt_mvp.workflow import WorkflowConfigurationError, run_review


_MAX_PAGE_CHARACTERS = 40000


async def _review_page(page: ConfluencePage):
    async with CopilotAcpClient() as copilot:
        return await run_review(page, copilot)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review one Confluence design page locally.")
    parser.add_argument("page_url", help="Canonical HTTPS Confluence page URL")
    parser.add_argument("--output", required=True, help="Local Markdown report path")
    args = parser.parse_args(argv)

    output_path = Path(args.output)
    if output_path.exists() or output_path.is_symlink():
        print("The requested output already exists; it was not overwritten.")
        return 1
    if not output_path.parent.is_dir():
        print("The requested output directory does not exist.")
        return 1

    try:
        page = fetch_page(args.page_url)
    except ConfluenceReadError as exc:
        print(f"Confluence read failed: {exc}")
        return 1

    print(f"Source URL: {json.dumps(page.source_url, ensure_ascii=True)}")
    print(f"Page title: {json.dumps(page.title, ensure_ascii=True)}")
    print(f"Page version: {json.dumps(page.version, ensure_ascii=True)}")
    print(f"Extracted characters: {len(page.body_markdown)}")
    if len(page.body_markdown) > _MAX_PAGE_CHARACTERS:
        print(f"Page exceeds the {_MAX_PAGE_CHARACTERS}-character limit; no Copilot session was started.")
        return 1
    print(
        "The full extracted Markdown will be sent to Copilot (GitHub Copilot CLI) under your account policy. "
        "Confirm that this page is authorized for that processing."
    )
    if not sys.stdin.isatty():
        print("Confirmation requires an interactive terminal; no Copilot session was started.")
        return 1
    try:
        confirmation = input("Type y to continue: ")
    except EOFError:
        confirmation = ""
    if confirmation != "y":
        print("Transfer not confirmed; no Copilot session was started.")
        return 1

    try:
        result = asyncio.run(_review_page(page))
        report = render_report(result)
        with output_path.open("x", encoding="utf-8") as file:
            file.write(report)
    except CopilotError as exc:
        print(f"Copilot review failed: {exc}")
        return 1
    except WorkflowConfigurationError as exc:
        print(f"Review configuration is invalid: {exc}")
        return 1
    except FileExistsError:
        print("The requested output already exists; it was not overwritten.")
        return 1
    except KeyboardInterrupt:
        print("Review interrupted; no report was written.")
        return 1
    except OSError:
        print("Could not write the local review report.")
        return 1
    except Exception as exc:
        print(f"Review failed unexpectedly ({type(exc).__name__}); no report was written.")
        return 1

    print(f"Review report written to {json.dumps(str(output_path), ensure_ascii=True)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
