from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Callable
from urllib.parse import urlsplit


_CANONICAL_PAGE_PATH = re.compile(r"(?:/wiki)?/spaces/[^/]+/pages/([0-9]+)(?:/[^/]+)?/?$")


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


def _allowed_confluence_hosts() -> tuple[str, ...]:
    """Hostnames Confluence pages may be read from.

    Defaults to Confluence Cloud (*.atlassian.net). Self-hosted instances are
    enabled by setting BT_CONFLUENCE_ALLOWED_HOSTS to a comma-separated list of
    exact hostnames; the cloud default is then replaced, so include cloud hosts
    explicitly when both are needed.
    """
    configured = os.environ.get("BT_CONFLUENCE_ALLOWED_HOSTS", "").strip()
    if configured:
        return tuple(
            (host.strip().lower(), False)
            for host in configured.split(",")
            if host.strip()
        )
    # The Confluence Cloud default matches any tenant subdomain.
    return (("atlassian.net", True),)


def _hostname_is_allowed(hostname: str) -> bool:
    hostname = hostname.lower()
    for allowed, include_subdomains in _allowed_confluence_hosts():
        if hostname == allowed:
            return True
        if include_subdomains and hostname.endswith("." + allowed):
            return True
    return False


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
        or _CANONICAL_PAGE_PATH.fullmatch(parts.path) is None
    ):
        raise ConfluenceReadError("page URL must be a canonical HTTPS Confluence page URL")
    if not _hostname_is_allowed(hostname):
        raise ConfluenceReadError(
            "page URL host is not an allowed Confluence host; set "
            "BT_CONFLUENCE_ALLOWED_HOSTS for self-hosted instances"
        )
    return page_url


def _page_id_from_url(page_url: str) -> str:
    match = _CANONICAL_PAGE_PATH.fullmatch(urlsplit(page_url).path)
    if match is None:
        raise ConfluenceReadError("page URL must be a canonical HTTPS Confluence page URL")
    return match.group(1)


def _page_origin(page_url: str) -> tuple[str, str, int]:
    parts = urlsplit(page_url)
    port = parts.port if parts.port is not None else 443
    return parts.scheme.lower(), (parts.hostname or "").lower(), port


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
    with tempfile.TemporaryDirectory(prefix="bt-confluence-") as output_directory:
        body_output = Path(output_directory) / "page.md"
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
            "--body-only",
            "--output-file",
            str(body_output),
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

        body_format = body.get("format")
        if not isinstance(body_format, str) or body_format.lower() not in {"md", "markdown"}:
            raise ConfluenceReadError("Confluence returned a non-Markdown page body")

        lossy_conversion = body.get("lossyConversion")
        if not isinstance(lossy_conversion, bool):
            raise ConfluenceReadError("Confluence returned malformed conversion metadata")
        lost_features = body.get("lostFeatures", [])
        if lost_features is None:
            lost_features = []
        if not isinstance(lost_features, list):
            raise ConfluenceReadError("Confluence returned malformed conversion metadata")
        if lossy_conversion or lost_features:
            raise ConfluenceReadError("Confluence page Markdown conversion was lossy")

        if "outputFile" in body:
            output_file = body["outputFile"]
            if not isinstance(output_file, str) or Path(output_file) != body_output:
                raise ConfluenceReadError("Confluence returned malformed page data")
            try:
                body_markdown = body_output.read_bytes().decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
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
    requested_page_id = _page_id_from_url(requested_url)
    source_page_id = _page_id_from_url(source_url)
    if (
        content_type != "page"
        or page_id != requested_page_id
        or page_id != source_page_id
        or _page_origin(requested_url) != _page_origin(source_url)
    ):
        raise ConfluenceReadError("Confluence returned a different page than requested")

    metadata = data.get("metadata")
    metadata_version = metadata.get("version") if isinstance(metadata, dict) else None
    version = _version_string(metadata_version if metadata_version is not None else data.get("version"))

    return ConfluencePage(
        source_url=source_url,
        page_id=page_id,
        title=title,
        content_type=content_type,
        version=version,
        body_markdown=body_markdown,
        lossy_conversion=lossy_conversion,
        retrieved_at=datetime.now(timezone.utc),
    )
