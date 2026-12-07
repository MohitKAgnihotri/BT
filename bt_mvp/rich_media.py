"""Private, bounded raster evidence acquired only through native Confluence reads."""
from dataclasses import dataclass, replace
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
import time
from urllib.parse import urlsplit
import warnings

from PIL import Image, UnidentifiedImageError

from .confluence import (ConfluenceReadError, fetch_attachment_metadata,
                         read_attachment, download_attachment, fetch_rich_page)

MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_TOTAL_PIXELS = 40_000_000
MAX_REFERENCES = 20
IMAGE_DISCLOSURE = "Visible to people; image contents not reviewed by AI."
_FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}


@dataclass(frozen=True)
class RichAsset:
    node_id: str
    source_file_id: str
    asset_id: str
    attachment_id: str
    attachment_version: str
    source_binding: str
    mime_type: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    alt: str
    caption: str
    status: str
    reason: str
    ai_visibility: str = "metadata-only"


def verify_image(path: Path) -> tuple[str, int, int, int, str]:
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_IMAGE_BYTES:
        raise ValueError("Invalid or oversized image file")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                mime = _FORMATS.get(image.format)
                width, height = image.size
                if (not mime or not 0 < width * height <= MAX_IMAGE_PIXELS
                        or getattr(image, "n_frames", 1) != 1):
                    raise ValueError("Unsupported image format, animation or pixel limit")
                image.verify()
            with Image.open(path) as image:
                image.load()
        raw = path.read_bytes()
        return mime, width, height, len(raw), hashlib.sha256(raw).hexdigest()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombWarning,
            Image.DecompressionBombError, SyntaxError):
        raise ValueError("Image verification failed") from None


def validate_asset_manifest(assets):
    ids = set()
    total_bytes = total_pixels = verified = 0
    for asset in assets:
        if (not isinstance(asset, RichAsset) or asset.node_id in ids
                or not re.fullmatch(r"r-[a-f0-9]{24}", asset.node_id)
                or asset.status not in {"verified", "unavailable"}
                or asset.source_binding not in {"page-version", "current-at-import"}
                or asset.ai_visibility != "metadata-only"
                or any(not isinstance(v, str) or len(v) > 2000 for v in (
                    asset.source_file_id, asset.alt, asset.caption, asset.reason))):
            raise ValueError("Invalid image manifest")
        ids.add(asset.node_id)
        if asset.status == "unavailable":
            if (asset.asset_id or asset.sha256 or asset.size_bytes or asset.width or asset.height):
                raise ValueError("Unavailable image has verified data")
            continue
        if (not isinstance(asset.asset_id, str)
                or not re.fullmatch(r"[a-f0-9]{64}", asset.asset_id)
                or asset.asset_id != asset.sha256 or asset.mime_type not in _FORMATS.values()
                or any(type(v) is not int or v <= 0
                       for v in (asset.width, asset.height, asset.size_bytes))
                or asset.width * asset.height > MAX_IMAGE_PIXELS
                or asset.size_bytes > MAX_IMAGE_BYTES
                or not re.fullmatch(r"[A-Za-z0-9-]{1,128}", asset.attachment_id)
                or not re.fullmatch(r"[1-9][0-9]{0,19}", asset.attachment_version)):
            raise ValueError("Invalid verified image manifest")
        total_bytes += asset.size_bytes
        total_pixels += asset.width * asset.height
        verified += 1
    if verified > MAX_REFERENCES or total_bytes > MAX_TOTAL_BYTES or total_pixels > MAX_TOTAL_PIXELS:
        raise ValueError("Image manifest resource limit exceeded")


def verify_assets(assets, root: Path) -> None:
    validate_asset_manifest(assets)
    root = Path(root)
    if root.is_symlink():
        raise ValueError("Invalid asset root")
    if any(asset.status == "verified" for asset in assets):
        if not root.is_dir() or stat.S_IMODE(root.stat().st_mode) != 0o700:
            raise ValueError("Stored image directory must have private 0700 permissions")
    for asset in assets:
        if asset.status != "verified":
            continue
        path = root / asset.asset_id
        if (path.is_symlink() or not path.is_file()
                or stat.S_IMODE(path.stat().st_mode) != 0o600):
            raise ValueError("Stored image file must have private 0600 permissions")
        if verify_image(path) != (asset.mime_type, asset.width, asset.height,
                                  asset.size_bytes, asset.sha256):
            raise ValueError("Stored image evidence mismatch")


class AssetStage:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="bt-rich-assets-"))
        self.root.chmod(0o700)
        self.files = {}
        self.discarded = False

    def adopt(self, root: Path, assets) -> tuple[Path, ...]:
        root = Path(root)
        validate_asset_manifest(assets)
        if root.is_symlink():
            raise ValueError("Invalid asset root")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        root.chmod(0o700)
        created = []
        try:
            for asset in assets:
                if asset.status != "verified":
                    continue
                target = root / asset.asset_id
                if target.exists() or target.is_symlink():
                    verify_assets((asset,), root)
                    continue
                source = self.files.get(asset.asset_id)
                if self.discarded or source is None:
                    raise ValueError("Image stage is unavailable")
                verify_assets((asset,), self.root)
                fd, temporary = tempfile.mkstemp(prefix=".adopt-", dir=root)
                temporary = Path(temporary)
                try:
                    with os.fdopen(fd, "wb") as stream, source.open("rb") as incoming:
                        shutil.copyfileobj(incoming, stream)
                        stream.flush()
                        os.fsync(stream.fileno())
                    try:
                        os.link(temporary, target)
                        created.append(target)
                    except FileExistsError:
                        verify_assets((asset,), root)
                finally:
                    temporary.unlink(missing_ok=True)
            verify_assets(assets, root)
            return tuple(created)
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            raise

    def discard(self):
        if not self.discarded:
            shutil.rmtree(self.root)
            self.discarded = True


def acquire_images(page, document, *, stage: AssetStage, deadline: float, runner=None):
    def nodes(items):
        for node in items:
            yield node
            yield from nodes(node.children)
    references = [n for n in nodes(document.nodes) if n.kind == "image"]
    if not references:
        return ()

    def remaining():
        value = min(120, deadline - time.monotonic())
        if value <= 0:
            raise ValueError("Image acquisition deadline exceeded")
        return value

    try:
        metadata = fetch_attachment_metadata(page, timeout_seconds=remaining(), runner=runner)
        listing_error = ""
    except (ConfluenceReadError, ValueError):
        metadata, listing_error = (), "Attachment listing unavailable or acquisition deadline exceeded"
    total_bytes = total_pixels = 0
    result = []
    for index, node in enumerate(references):
        attrs = dict(node.attrs)
        file_id = attrs["source_file_id"]
        alt, caption = attrs["alt"], attrs["caption"]
        attachment_id = version = ""
        try:
            if listing_error:
                raise ValueError(listing_error)
            if index >= MAX_REFERENCES:
                raise ValueError("Image reference limit exceeded")
            remaining()
            matches = [r for r in metadata if r.get("fileId") == file_id and file_id]
            if len(matches) != 1 or matches[0].get("contentId") != page.page_id:
                raise ValueError("Image attachment missing, foreign or ambiguous")
            record = matches[0]
            attachment_id = record.get("id")
            version = str(record.get("version", {}).get("number", ""))
            size = record.get("fileSize")
            if (type(size) is not int or not 0 < size <= MAX_IMAGE_BYTES
                    or total_bytes + size > MAX_TOTAL_BYTES
                    or record.get("mediaType") not in _FORMATS.values()):
                raise ValueError("Unsupported attachment type or byte budget")
            site = urlsplit(page.source_url).hostname
            pinned = read_attachment(attachment_id, version, site=site,
                                     timeout_seconds=remaining(), runner=runner)
            keys = ("id", "fileId", "contentId", "version", "fileSize", "mediaType")
            if any(pinned.get(k) != record.get(k) for k in keys):
                raise ValueError("Attachment metadata changed")
            path = stage.root / ("download-" + str(index))
            download_attachment(attachment_id, version, path, site=site,
                                timeout_seconds=remaining(), runner=runner)
            remaining()
            mime, width, height, actual, digest = verify_image(path)
            if mime != record["mediaType"] or actual != size:
                raise ValueError("Downloaded attachment metadata mismatch")
            if (total_bytes + actual > MAX_TOTAL_BYTES
                    or total_pixels + width * height > MAX_TOTAL_PIXELS):
                raise ValueError("Aggregate image resource limit exceeded")
            after = read_attachment(attachment_id, version, site=site,
                                    timeout_seconds=remaining(), runner=runner)
            if any(after.get(k) != record.get(k) for k in keys):
                raise ValueError("Attachment metadata changed during download")
            path.chmod(0o600)
            final = stage.root / digest
            if final.exists():
                path.unlink()
            else:
                path.rename(final)
            stage.files[digest] = final
            total_bytes += actual
            total_pixels += width * height
            result.append(RichAsset(node.id, file_id, digest, attachment_id, version,
                                    "current-at-import", mime, width, height, actual, digest,
                                    alt, caption, "verified", IMAGE_DISCLOSURE))
        except (ConfluenceReadError, ValueError, OSError, TypeError, AttributeError):
            result.append(RichAsset(node.id, file_id, "", "", "", "current-at-import",
                                    "", 0, 0, 0, "", alt, caption, "unavailable",
                                    "Image unavailable: denied, ambiguous, changed or resource limit"))
    if any(a.status == "verified" for a in result):
        try:
            checked = fetch_rich_page(page.source_url, timeout_seconds=remaining(), runner=runner)
            remaining()
            # Native HTML exports regenerate local IDs, even for one published version.
            if ((checked.source_url, checked.page_id, checked.version)
                    != (page.source_url, page.page_id, page.version)):
                raise ValueError("Page changed during image acquisition")
        except (ValueError, ConfluenceReadError):
            result = [replace(a, asset_id="", attachment_id="", attachment_version="",
                              mime_type="", width=0, height=0, size_bytes=0, sha256="",
                              status="unavailable",
                              reason="Image unavailable: page changed or could not be revalidated")
                      if a.status == "verified" else a for a in result]
    validate_asset_manifest(tuple(result))
    return tuple(result)
