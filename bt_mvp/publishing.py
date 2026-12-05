"""One-use, human-confirmed publication through native targeted HTML edits."""
import asyncio
from dataclasses import asdict
from difflib import SequenceMatcher
import hashlib
import json
import re
import secrets
import time

from bs4 import BeautifulSoup, Tag
from markdown_it import MarkdownIt

from bt_mvp import confluence
from bt_mvp.rendering import diff_text, render_fragment
from bt_mvp.workspace import WorkspaceConflict


class PublishConflict(WorkspaceConflict):
    pass


class PublishUnsupported(ValueError):
    pass


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _nodes(html):
    soup = BeautifulSoup(html, "html.parser")
    if any(not isinstance(n, Tag) and str(n).strip() for n in soup.contents):
        raise PublishUnsupported("Unmapped top-level content; export or reimport the page")
    return [n for n in soup.contents if isinstance(n, Tag)]


def _canonical(node):
    clone = BeautifulSoup(str(node), "html.parser")
    for tag in clone.find_all(True):
        tag.attrs.pop("data-local-id", None)
    return str(clone).strip()


def _supported(node):
    allowed = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li",
               "strong", "em", "a", "pre", "code", "blockquote", "hr", "br",
               "table", "thead", "tbody", "tr", "th", "td"}
    for tag in [node, *node.find_all(True)]:
        attrs = {"data-local-id"} | ({"href", "title"} if tag.name == "a" else set())
        if tag.name == "ol":
            attrs.add("start")
        if tag.name not in allowed or set(tag.attrs) - attrs:
            return False
    return True


def bind_source(workspace, page):
    workspace._require_editable()
    if (str(workspace.source.get("version")) != page.published_version
            or workspace.source.get("page_id") != page.page_id
            or workspace.source.get("url") != page.source_url):
        raise PublishConflict("Markdown and HTML import versions differ; reimport")
    workspace.source_binding = {
        "page_id": page.page_id, "url": page.source_url, "version": page.published_version,
        "html": page.html, "markdown": workspace.spec.markdown,
        "publication_state": _publication_state(page)}


def _publication_state(page):
    state = page.metadata.get("publication_state")
    if not isinstance(state, dict) or any(
            not isinstance(state.get(key), str) or not state[key]
            for key in ("title", "status", "spaceId")):
        raise PublishUnsupported("Complete publication metadata required; reimport the page")
    return state


def _operations(binding, markdown):
    def media(source):
        return [(child.content, child.attrs) for token in MarkdownIt("commonmark").parse(source)
                for child in (token.children or []) if child.type == "image"]

    if media(binding["markdown"]) != media(markdown):
        raise PublishUnsupported("Media changes cannot be published; export or edit in Confluence")
    old = _nodes(render_fragment(binding["markdown"])[0])
    new = _nodes(render_fragment(markdown)[0])
    remote = _nodes(binding["html"])
    if len(old) != len(remote):
        raise PublishUnsupported("Markdown-to-HTML block mapping is ambiguous; export instead")
    ids = [tag.get("data-local-id") for tag in remote]
    all_ids = [t["data-local-id"] for t in BeautifulSoup(binding["html"], "html.parser")
               .find_all(attrs={"data-local-id": True})]
    if len(all_ids) != len(set(all_ids)):
        raise PublishUnsupported("Duplicate native node IDs; reimport or edit in Confluence")
    for plain, rich in zip(old, remote):
        if plain.get_text().strip() != rich.get_text().strip():
            raise PublishUnsupported("Markdown-to-HTML mapping cannot be established")
    old_keys, new_keys = list(map(_canonical, old)), list(map(_canonical, new))
    edits, expected = [], []
    for op, a, b, c, d in SequenceMatcher(None, old_keys, new_keys, autojunk=False).get_opcodes():
        if op == "equal":
            expected.extend(_canonical(n) for n in remote[a:b])
            continue
        if any(not _supported(rich) or _canonical(plain) != _canonical(rich)
               for plain, rich in zip(old[a:b], remote[a:b])):
            raise PublishUnsupported("Changed rich/annotated content cannot be published; export instead")
        for index in range(a, b):
            if not isinstance(ids[index], str) or not re.fullmatch(r"[a-f0-9]{12}", ids[index]):
                raise PublishUnsupported("Missing native node ID; reimport")
        replacements = new[c:d]
        if b > a and replacements:
            edits.append({"name": "replaceNode", "localId": ids[a], "value": str(replacements[0])})
            for index in range(a + 1, b):
                edits.append({"name": "deleteNode", "localId": ids[index]})
            # Insert before the next original node to preserve ordered additions.
            additions = replacements[1:]
        else:
            for index in range(a, b):
                edits.append({"name": "deleteNode", "localId": ids[index]})
            additions = replacements
        for node in additions:
            if b < len(remote):
                if not isinstance(ids[b], str) or not re.fullmatch(r"[a-f0-9]{12}", ids[b]):
                    raise PublishUnsupported("Insertion target lacks a native node ID")
                edits.append({"name": "insertNodeBefore", "localId": ids[b], "value": str(node)})
            else:
                edits.append({"name": "appendNodeToEnd", "value": str(node)})
        expected.extend(_canonical(n) for n in replacements)
    return edits, expected


class NativeAdapter:
    fetch = staticmethod(confluence.fetch_draft)
    apply = staticmethod(confluence.apply_native_edits)
    instructions = staticmethod(confluence.fetch_space_instructions)


class Publisher:
    def __init__(self, *, adapter=None, clock=time.time):
        self.adapter = adapter or NativeAdapter()
        self.clock = clock
        self._preparations = {}
        self._lock = asyncio.Lock()

    def _binding(self, workspace):
        if workspace.document_kind == "rich":
            raise PublishUnsupported("Rich review is read-only and cannot publish to Confluence")
        if workspace.source.get("text_only"):
            raise PublishUnsupported("Text-only reviews cannot publish to Confluence")
        binding = workspace.source_binding
        if workspace.source.get("demo") or not binding or any(workspace.source.get(k) != binding[k]
                              for k in ("url", "page_id", "version")):
            raise PublishUnsupported("Only a consistently imported Confluence page can publish; reimport")
        decision = workspace.decision
        if not decision or decision.outcome != "accept" or decision.spec_version != workspace.spec.version:
            raise PublishConflict("Record a human Accept decision for the current spec version first")
        if workspace.publish_receipt and workspace.publish_receipt["status"] == "unknown":
            raise PublishConflict("Previous publication outcome unknown; inspect Confluence and reimport")
        return binding

    def _local_identity(self, workspace):
        return _digest([workspace.id, workspace.title, workspace.source, workspace.source_binding,
                        workspace.spec.digest, asdict(workspace.decision)])

    async def _remote(self, binding):
        if not isinstance(binding.get("publication_state"), dict):
            raise PublishUnsupported("Legacy publication metadata missing; reimport the page")
        published = await asyncio.to_thread(self.adapter.fetch, binding["url"], draft=False)
        draft = await asyncio.to_thread(self.adapter.fetch, binding["url"], draft=True)
        for page in (published, draft):
            if (page.page_id != binding["page_id"] or page.source_url != binding["url"]
                    or page.published_version != binding["version"]
                    or _publication_state(page) != binding["publication_state"]):
                raise PublishConflict("Remote source version changed; reimport and review")
            if [_canonical(n) for n in _nodes(page.html)] != [
                    _canonical(n) for n in _nodes(binding["html"])]:
                raise PublishConflict("Remote content or unrelated draft changed; reimport and review")
        if not draft.snapshot_token:
            raise PublishUnsupported("A full draft snapshot token is required")
        return draft

    async def prepare(self, workspace):
        async with self._lock:
            binding = self._binding(workspace)
            identity = self._local_identity(workspace)
            draft = await self._remote(binding)
            instructions = await asyncio.to_thread(self.adapter.instructions, draft)
            if instructions:
                raise PublishUnsupported("This space has authoring instructions requiring manual review; "
                                         "publish in Confluence instead")
            edits, expected = _operations({**binding, "html": draft.html}, workspace.spec.markdown)
            if identity != self._local_identity(workspace):
                raise PublishConflict("Workspace changed while preparing; prepare again")
            if not edits:
                return {"noop": True, "target": binding["url"], "base_version": binding["version"]}
            now = self.clock()
            self._preparations = {key: value for key, value in self._preparations.items()
                                  if value["expires_at"] > now}
            if len(self._preparations) >= 32:
                self._preparations.pop(next(iter(self._preparations)))
            preparation_id = secrets.token_urlsafe(24)
            self._preparations[preparation_id] = {
                "identity": identity, "draft": draft, "edits": edits, "expected": expected,
                "markdown": workspace.spec.markdown,
                "expires_at": now + 300, "digest": _digest(edits)}
            return {"preparation_id": preparation_id, "expires_at": now + 300,
                    "target": binding["url"], "base_version": binding["version"],
                    "spec_digest": workspace.spec.digest, "instructions": "No space instructions",
                    "diff": diff_text(binding["markdown"], workspace.spec.markdown)}

    async def confirm(self, workspace, preparation_id, participant_id):
        async with self._lock:
            prepared = self._preparations.pop(preparation_id, None)
            if not prepared or prepared["expires_at"] <= self.clock():
                raise PublishConflict("Preparation expired or already used; prepare again")
            workspace._human(participant_id)
            binding = self._binding(workspace)
            if prepared["identity"] != self._local_identity(workspace):
                raise PublishConflict("Workspace changed; prepare again")
            draft = await self._remote(binding)
            instructions = await asyncio.to_thread(self.adapter.instructions, draft)
            if instructions:
                raise PublishConflict("Space instructions changed; publish manually in Confluence")
            if (draft.snapshot_token != prepared["draft"].snapshot_token
                    or draft.html != prepared["draft"].html
                    or prepared["digest"] != _digest(prepared["edits"])
                    or prepared["identity"] != self._local_identity(workspace)):
                raise PublishConflict("Source or workspace changed; prepare again")
            receipt = {"status": "unknown", "url": binding["url"],
                       "spec_digest": workspace.spec.digest, "participant_id": participant_id,
                       "participant_name": workspace.participants[participant_id].name,
                       "at": self.clock(), "version": None}
            # Persist uncertainty before dispatch: a crash must not permit blind replay.
            workspace.record_publication(receipt)
            try:
                await asyncio.to_thread(self.adapter.apply, draft, prepared["edits"])
            except Exception:
                pass
            try:
                published = await asyncio.to_thread(self.adapter.fetch, binding["url"], draft=False)
                if (published.page_id == binding["page_id"] and published.source_url == binding["url"]
                        and _publication_state(published) == binding["publication_state"]
                        and published.published_version != binding["version"]
                        and [_canonical(n) for n in _nodes(published.html)] == prepared["expected"]):
                    receipt = {**receipt, "status": "verified",
                               "version": published.published_version}
                    baseline = {**binding, "html": published.html,
                                "version": published.published_version,
                                "markdown": workspace.spec.markdown}
                    # Preserve the exact confirmed text if editing continued during the write.
                    baseline["markdown"] = prepared["markdown"]
                    workspace.record_publication(receipt, baseline)
                    return receipt
            except Exception:
                pass
            return receipt
