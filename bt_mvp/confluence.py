from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from typing import Callable
from urllib.parse import urlsplit


class ConfluenceReadError(Exception):
    """Raised when a page cannot be safely read from Confluence."""


@dataclass(frozen=True)
class ConfluencePage:
    source_url: str
    page_id: str
    title: str
    content_type: str
    version: str | None
    body_markdown: str
    lossy_conversion: bool
    retrieved_at: datetime


def _validate_page_url(page_url: str) -> str:
    if not isinstance(page_url, str) or not page_url or page_url != page_url.strip():
        raise ConfluenceReadError("page URL must be a canonical HTTPS page URL")
    if any(character.isspace() or ord(character) < 32 for character in page_url):
        raise ConfluenceReadError("page URL must be a canonical HTTPS page URL")
    try:
        parts = urlsplit(page_url)
        hostname = parts.hostname
        parts.port
    except ValueError as exc:
        raise ConfluenceReadError("page URL must be a canonical HTTPS page URL") from exc
    if (
        parts.scheme != "https"
        or not parts.netloc
        or not hostname
        or parts.username is not None
        or parts.password is not None
        or "?" in page_url
        or "#" in page_url
        or not parts.path
        or parts.path == "/"
    ):
        raise ConfluenceReadError("page URL must be a canonical HTTPS page URL")
    return page_url


def _version_string(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, dict):
        value = value.get("number")
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ConfluenceReadError("Confluence returned malformed page metadata")
    version = str(value)
    if not version:
        raise ConfluenceReadError("Confluence returned malformed page metadata")
    return version


def fetch_page(
    page_url: str,
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> ConfluencePage:
    requested_url = _validate_page_url(page_url)
    command = [
        "twg",
        "confluence",
        "content",
        "get",
        requested_url,
        "--detail",
        "full",
        "--format",
        "md",
        "-o",
        "json",
        "--include-metadata",
    ]
    try:
        result = runner(command, shell=False, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise ConfluenceReadError("could not run the Confluence reader") from exc
    if result.returncode != 0:
        raise ConfluenceReadError("Confluence page read failed")

    try:
        envelope = json.loads(result.stdout)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ConfluenceReadError("Confluence returned malformed page data") from exc
    if not isinstance(envelope, dict) or not isinstance(envelope.get("data"), dict):
        raise ConfluenceReadError("Confluence returned malformed page data")

    data = envelope["data"]
    body = data.get("body")
    if not isinstance(body, dict):
        raise ConfluenceReadError("Confluence returned malformed page data")

    lossy_conversion = body.get("lossyConversion", False)
    if not isinstance(lossy_conversion, bool):
        raise ConfluenceReadError("Confluence returned malformed conversion metadata")
    if lossy_conversion:
        raise ConfluenceReadError("Confluence page Markdown conversion was lossy")

    if "outputFile" in body:
        output_file = body["outputFile"]
        if not isinstance(output_file, str) or not output_file:
            raise ConfluenceReadError("Confluence returned malformed page data")
        try:
            body_markdown = Path(output_file).read_text(encoding="utf-8")
        except OSError as exc:
            raise ConfluenceReadError("Confluence page body file could not be read") from exc
    else:
        body_markdown = body.get("value")
    if not isinstance(body_markdown, str) or not body_markdown.strip():
        raise ConfluenceReadError("Confluence returned an empty page body")

    page_id = data.get("id")
    title = data.get("title")
    content_type = data.get("type")
    if not all(isinstance(value, str) and value for value in (page_id, title, content_type)):
        raise ConfluenceReadError("Confluence returned malformed page metadata")

    external_url = data.get("externalUrl")
    if not isinstance(external_url, str):
        raise ConfluenceReadError("Confluence returned malformed page metadata")
    source_url = _validate_page_url(external_url)

    return ConfluencePage(
        source_url=source_url,
        page_id=page_id,
        title=title,
        content_type=content_type,
        version=_version_string(data.get("version")),
        body_markdown=body_markdown,
        lossy_conversion=lossy_conversion,
        retrieved_at=datetime.now(timezone.utc),
    )
