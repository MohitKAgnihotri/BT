from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from typing import Callable
from urllib.parse import urlsplit, parse_qs

from .executables import NativeExecutableError, verified_executable


_CANONICAL_PAGE_PATH = re.compile(r"(?:/wiki)?/spaces/[^/]+/pages/([0-9]+)(?:/[^/]+)?/?$")


class ConfluenceReadError(Exception):
    """Raised when a page cannot be safely read from Confluence."""


@dataclass(frozen=True)
class ConfluenceDraft:
    page_id: str
    source_url: str
    published_version: str
    snapshot_token: str
    html: str
    metadata: dict


def _configured_native_command(command, runner, error_type):
    if runner is not None:
        return command, runner
    try:
        executable = verified_executable("twg")
    except NativeExecutableError as exc:
        raise error_type(
            "Native Confluence CLI is not approved; configure BT_NATIVE_EXECUTABLES "
            "with an explicitly approved local executable."
        ) from exc
    return [executable, *command[1:]], subprocess.run


def _native_json(command, runner=None):
    command, runner = _configured_native_command(command, runner, ValueError)
    try:
        result = runner(command, shell=False, capture_output=True, text=True,
                        check=False, timeout=120)
        if result.returncode:
            raise ValueError("Native Confluence operation failed; prepare again after checking the page")
        envelope = json.loads(result.stdout)
        if not isinstance(envelope, dict) or not isinstance(envelope.get("data"), dict):
            raise ValueError("Malformed native Confluence result")
        return envelope["data"]
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Native Confluence result unavailable; do not retry writes automatically") from exc


def fetch_draft(page_url, *, runner=None, draft=True):
    requested = _validate_page_url(page_url)
    with tempfile.TemporaryDirectory(prefix="bt-confluence-html-") as directory:
        output = Path(directory) / "page.html"
        command = ["twg", "confluence", "content", "get", requested,
                   "--detail", "full", "--format", "html", "--body-only",
                   "--output-file", str(output), "-o", "json", "--include-metadata"]
        if draft:
            command.append("--draft")
        data = _native_json(command, runner)
        body = data.get("body", {})
        if (not isinstance(body, dict) or body.get("format") != "html"
                or body.get("lossyConversion") is not False or body.get("lostFeatures")):
            raise ValueError("Lossless HTML required for publication")
        if "outputFile" in body:
            if body["outputFile"] != str(output):
                raise ValueError("Unexpected native body output path")
            html = output.read_text(encoding="utf-8")
        else:
            html = body.get("value")
        source = _validate_page_url(data.get("externalUrl", ""))
        metadata = data.get("metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError("Malformed native publication metadata")
        version = _version_string(metadata.get("version", data.get("version")))
        token = data.get("snapshotToken", "")
        if (data.get("type") != "page" or data.get("id") != _page_id_from_url(requested)
                or _page_id_from_url(source) != data.get("id")
                or _page_origin(source) != _page_origin(requested)
                or not isinstance(html, str) or not html.strip() or version is None
                or any(not isinstance(data.get(key), str) or not data[key]
                       for key in ("title", "status", "spaceId"))
                or not isinstance(token, str) or (draft and not token)):
            raise ValueError("Incomplete or mismatched native page identity/snapshot")
        known = {"id", "type", "externalUrl", "version", "body", "metadata", "detail",
                 "snapshotToken", "title", "status", "spaceId"}
        state = {key: data[key] for key in ("title", "status", "spaceId")}
        state["metadata"] = {key: value for key, value in metadata.items()
                             if key not in {"version", "author", "analytics", "hasSpaceInstructions"}}
        state["extra"] = {key: value for key, value in data.items() if key not in known}
        metadata = {**metadata, "spaceId": data["spaceId"], "publication_state": state}
        return ConfluenceDraft(data["id"], source, version, token, html, metadata)


def apply_native_edits(draft, edits, *, runner=None):
    with tempfile.TemporaryDirectory(prefix="bt-confluence-edits-") as directory:
        path = Path(directory) / "edits.json"
        path.touch(mode=0o600)
        path.write_text(json.dumps(edits), encoding="utf-8")
        return _native_json(["twg", "confluence", "content", "update", draft.source_url,
                             "--snapshot-token", draft.snapshot_token,
                             "--edits-file", str(path), "--ack-body-formats", "-y",
                             "-o", "json"], runner)


def fetch_space_instructions(draft, *, runner=None):
    if draft.metadata.get("hasSpaceInstructions") is False:
        return ""
    space_id = draft.metadata.get("spaceId")
    if not isinstance(space_id, str) or not space_id.isdigit():
        raise ValueError("Space instructions unavailable; publication blocked")
    data = _native_json(["twg", "confluence", "space", "instructions", "get",
                         "--id", space_id, "--site", urlsplit(draft.source_url).hostname,
                         "-o", "json"], runner)
    instructions = data.get("spaceInstructions")
    if not isinstance(instructions, str):
        raise ValueError("Space instructions unavailable; publication blocked")
    return instructions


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
    lost_features: tuple[str, ...] = ()


@dataclass(frozen=True)
class ConfluenceRichPage:
    source_url: str
    page_id: str
    title: str
    content_type: str
    version: str
    body_html: str
    retrieved_at: datetime
    adapter_id: str
    lossy_conversion: bool | None
    lost_features: tuple[str, ...] = ()

    @property
    def source_sha256(self):
        return hashlib.sha256(self.body_html.encode("utf-8")).hexdigest()


def fetch_rich_page(page_url: str, *, runner=None, timeout_seconds=120) -> ConfluenceRichPage:
    requested = _validate_page_url(page_url)
    if not 0 < timeout_seconds <= 120:
        raise ConfluenceReadError("Page read deadline exceeded")
    with tempfile.TemporaryDirectory(prefix="bt-confluence-rich-") as directory:
        output = Path(directory) / "page.html"
        command = ["twg", "confluence", "content", "get", requested,
                   "--detail", "full", "--format", "html", "--body-only",
                   "--output-file", str(output), "--include-metadata",
                   "--site", urlsplit(requested).hostname, "-o", "json"]
        command, native = _configured_native_command(command, runner, ConfluenceReadError)
        try:
            result = native(command, shell=False, capture_output=True, text=True,
                            check=False, timeout=timeout_seconds)
            if result.returncode:
                raise ConfluenceReadError("Confluence rich page read failed")
            envelope = json.loads(result.stdout)
            if not isinstance(envelope, dict) or not isinstance(envelope.get("data"), dict):
                raise ConfluenceReadError("Malformed rich page result")
            data = envelope["data"]
            body, metadata = data.get("body"), data.get("metadata")
            if not isinstance(body, dict) or not isinstance(metadata, dict):
                raise ConfluenceReadError("Malformed rich page metadata")
            external_url = data.get("externalUrl")
            if external_url is None:
                provenance = envelope.get("request")
                if not isinstance(provenance, dict) or provenance.get("urlOrId") != requested:
                    raise ConfluenceReadError("Confluence returned no matching request provenance")
                external_url = requested
            source = _validate_page_url(external_url)
            version = _version_string(metadata.get("version", data.get("version")))
            if (data.get("type") != "page" or data.get("id") != _page_id_from_url(requested)
                    or _page_id_from_url(source) != data.get("id")
                    or _page_origin(source) != _page_origin(requested)
                    or not version or not version.isascii() or not version.isdigit()
                    or int(version) < 1 or not isinstance(data.get("title"), str)
                    or not data["title"].strip() or body.get("format") != "html"
                    or body.get("outputFile") != str(output)):
                raise ConfluenceReadError("Incomplete or mismatched rich page identity/body")
            fidelity = body.get("lossyConversion")
            features = body.get("lostFeatures", [])
            if (fidelity is not None and type(fidelity) is not bool
                    or not isinstance(features, list)
                    or any(not isinstance(f, str) or not f.strip() for f in features)):
                raise ConfluenceReadError("Malformed rich page fidelity metadata")
            if output.is_symlink() or not output.is_file():
                raise ConfluenceReadError("Invalid rich page output")
            with output.open("rb") as stream:
                raw = stream.read(1_048_577)
            if len(raw) > 1_048_576:
                raise ConfluenceReadError("Rich HTML resource limit exceeded")
            html = raw.decode("utf-8")
            if not html.strip():
                raise ConfluenceReadError("Empty rich page body")
            return ConfluenceRichPage(
                source, data["id"], data["title"], "page", version, html,
                datetime.now(timezone.utc), "twg:confluence-content-get:html-v1",
                True if features else fidelity, tuple(features))
        except (OSError, UnicodeError, subprocess.TimeoutExpired, json.JSONDecodeError,
                TypeError, KeyError) as exc:
            raise ConfluenceReadError("Confluence rich page result unavailable or malformed") from None


def _attachment_json(command, *, timeout_seconds, runner):
    command, native = _configured_native_command(
        [*command, "-o", "json", "--output-summary", "none"], runner, ConfluenceReadError)
    if not 0 < timeout_seconds <= 120:
        raise ConfluenceReadError("Attachment acquisition deadline exceeded")
    try:
        result = native(command, shell=False, capture_output=True, text=True,
                        check=False, timeout=timeout_seconds)
        if result.returncode:
            raise ConfluenceReadError("Native attachment read failed")
        envelope = json.loads(result.stdout)
        if (not isinstance(envelope, dict) or envelope.get("error")
                or envelope.get("ok") is False or not isinstance(envelope.get("data"), dict)):
            raise ConfluenceReadError("Malformed native attachment result")
        return envelope["data"]
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
        raise ConfluenceReadError("Native attachment result unavailable or malformed") from None


def fetch_attachment_metadata(page: ConfluenceRichPage, *, timeout_seconds=120,
                              runner=None) -> tuple[dict, ...]:
    source = _validate_page_url(page.source_url)
    deadline = time.monotonic() + timeout_seconds
    records, cursors = [], set()
    cursor = None
    for _ in range(40):
        command = ["twg", "confluence", "content", "attachments", "list",
                   "--id", page.page_id, "--limit", "25", "--site", urlsplit(source).hostname]
        if cursor:
            command.extend(["--cursor", cursor])
        data = _attachment_json(command, timeout_seconds=min(120, deadline - time.monotonic()),
                                runner=runner)
        items = data.get("results")
        links = data.get("_links", {})
        if (not isinstance(items, list) or len(items) > 25
                or any(not isinstance(item, dict) for item in items)
                or not isinstance(links, dict)):
            raise ConfluenceReadError("Malformed attachment listing")
        records.extend(items)
        next_link = links.get("next")
        if not next_link:
            return tuple(records)
        if not isinstance(next_link, str):
            raise ConfluenceReadError("Malformed attachment pagination")
        values = parse_qs(urlsplit(next_link).query).get("cursor", [])
        if len(values) != 1 or not values[0] or values[0] in cursors:
            raise ConfluenceReadError("Incomplete attachment pagination")
        cursor = values[0]
        cursors.add(cursor)
    raise ConfluenceReadError("Attachment pagination limit exceeded")


def _attachment_command(operation, attachment_id, version, site):
    if (not isinstance(attachment_id, str)
            or not re.fullmatch(r"[A-Za-z0-9-]{1,128}", attachment_id)
            or not isinstance(version, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", version)
            or not isinstance(site, str) or not _hostname_is_allowed(site)
            or not re.fullmatch(r"[A-Za-z0-9.-]+", site)):
        raise ConfluenceReadError("Invalid attachment identity")
    return ["twg", "confluence", "content", "attachments", operation,
            "--attachment-id", attachment_id, "--at-version", version, "--site", site]


def read_attachment(attachment_id: str, version: str, *, site: str,
                    timeout_seconds=120, runner=None) -> dict:
    return _attachment_json(_attachment_command("get", attachment_id, version, site),
                            timeout_seconds=timeout_seconds, runner=runner)


def download_attachment(attachment_id: str, version: str, output: Path, *, site: str,
                        timeout_seconds=120, runner=None) -> None:
    command = _attachment_command("download", attachment_id, version, site)
    _attachment_json([*command, "--out", str(output)],
                     timeout_seconds=timeout_seconds, runner=runner)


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
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    allow_lossy: bool = False,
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
            "--site",
            urlsplit(requested_url).hostname,
        ]
        command, runner = _configured_native_command(command, runner, ConfluenceReadError)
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
        if (not isinstance(lost_features, list)
                or any(not isinstance(feature, str) or not feature.strip()
                       for feature in lost_features)):
            raise ConfluenceReadError("Confluence returned malformed conversion metadata")
        lossy_conversion = lossy_conversion or bool(lost_features)
        if lossy_conversion and allow_lossy is not True:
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
    if external_url is None:
        provenance = envelope.get("request")
        if not isinstance(provenance, dict) or provenance.get("urlOrId") != requested_url:
            raise ConfluenceReadError("Confluence returned no matching request provenance")
        external_url = requested_url
    if not isinstance(external_url, str):
        raise ConfluenceReadError("Confluence returned malformed page metadata")
    source_url = _validate_page_url(external_url)
    requested_page_id = _page_id_from_url(requested_url)
    source_page_id = _page_id_from_url(source_url)
    if (
        content_type not in {"page", "live_doc"}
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
        lost_features=tuple(lost_features),
    )
