"""The body of a text lesson: ProseMirror (Tiptap) JSON. Only what the editor can make and the
learner's page can show is kept (features/lesson/RichText.tsx)."""

from __future__ import annotations

import re
import uuid
from typing import Any
from urllib.parse import urlsplit

from xlearn_core.common.schemas import storable

type Node = dict[str, Any]

MAX_CHARS = 200_000
MAX_NODES = 20_000
_MAX_DEPTH = 24

_BLOCKS = frozenset(
    {
        "paragraph",
        "heading",
        "bulletList",
        "orderedList",
        "blockquote",
        "horizontalRule",
        "codeBlock",
        "callout",
        "table",
        "image",
    }
)
_INLINE = frozenset({"text", "hardBreak"})
_CHILDREN: dict[str, frozenset[str]] = {
    "doc": _BLOCKS,
    "paragraph": _INLINE,
    "heading": _INLINE,
    "codeBlock": frozenset({"text"}),
    "bulletList": frozenset({"listItem"}),
    "orderedList": frozenset({"listItem"}),
    "listItem": _BLOCKS,
    "blockquote": _BLOCKS,
    "callout": _BLOCKS,
    "table": frozenset({"tableRow"}),
    "tableRow": frozenset({"tableHeader", "tableCell"}),
    "tableHeader": _BLOCKS,
    "tableCell": _BLOCKS,
    "horizontalRule": frozenset(),
    "image": frozenset(),
    "hardBreak": frozenset(),
}
_MARKS = frozenset({"bold", "italic", "underline", "strike", "code", "link"})
_BLOCK_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")


class InvalidBodyError(ValueError):
    pass


def clean(body: Node) -> Node:
    """A copy with known nodes, marks and attributes only, each top-level block with its own
    ``attrs.id`` (reading positions and citations point at blocks)."""
    if body.get("type") != "doc":
        raise InvalidBodyError("not a document")
    doc = _Cleaner().node(body, 0)
    seen: set[str] = set()
    for source, block in zip(body.get("content") or [], doc["content"], strict=True):
        id_ = (source.get("attrs") or {}).get("id")
        if not isinstance(id_, str) or not _BLOCK_ID.fullmatch(id_) or id_ in seen:
            id_ = uuid.uuid4().hex[:12]
        seen.add(id_)
        block["attrs"] = {**block.get("attrs", {}), "id": id_}
    return doc


class _Cleaner:
    def __init__(self) -> None:
        self.chars = 0
        self.nodes = 0

    def node(self, node: Any, depth: int) -> Node:
        self.nodes += 1
        if not isinstance(node, dict) or depth > _MAX_DEPTH or self.nodes > MAX_NODES:
            raise InvalidBodyError("malformed or too large")
        kind = node.get("type")
        if kind == "text":
            return self._text(node)
        allowed = _CHILDREN.get(kind) if isinstance(kind, str) else None
        content = node.get("content") or []
        attrs = node.get("attrs") or {}
        if allowed is None or not isinstance(content, list) or not isinstance(attrs, dict):
            raise InvalidBodyError(f"unknown node {kind!r}")
        children = [self.node(child, depth + 1) for child in content]
        if any(child["type"] not in allowed for child in children):
            raise InvalidBodyError(f"{kind} cannot hold this")
        cleaned: Node = {"type": kind}
        if kept := _attrs(str(kind), attrs):
            cleaned["attrs"] = kept
        if children or kind == "doc":
            cleaned["content"] = children
        return cleaned

    def _text(self, node: Node) -> Node:
        text, marks = node.get("text"), node.get("marks") or []
        if not isinstance(text, str) or not text or not isinstance(marks, list):
            raise InvalidBodyError("empty text")
        self.chars += len(text)
        if self.chars > MAX_CHARS:
            raise InvalidBodyError("too long")
        cleaned: Node = {"type": "text", "text": storable(text)}
        if kept := [m for mark in marks if (m := _mark(mark))]:
            cleaned["marks"] = kept
        return cleaned


def _attrs(kind: str, attrs: Node) -> Node:
    if kind == "heading":
        return {"level": 3 if attrs.get("level") == 3 else 2}  # the page title is the h1
    if kind == "callout":
        return {"variant": "example" if attrs.get("variant") == "example" else "note"}
    if kind == "orderedList":
        return _positive(attrs, "start", 100_000)
    if kind == "image":
        return _image(attrs)
    if kind in ("tableHeader", "tableCell"):
        return _positive(attrs, "colspan", 50) | _positive(attrs, "rowspan", 500)
    return {}


def _image(attrs: Node) -> Node:
    """A mediaId (an upload of POST /lessons/{id}/images), never an address: signed ones
    expire, and the page signs them when it is read."""
    try:
        media_id = str(uuid.UUID(str(attrs.get("mediaId"))))
    except ValueError as exc:
        raise InvalidBodyError("image without mediaId") from exc
    kept: Node = {"mediaId": media_id}
    alt = attrs.get("alt")
    if isinstance(alt, str) and alt.strip():
        kept["alt"] = storable(alt.strip())[:300]
    for name in ("width", "height"):
        value = attrs.get(name)
        if type(value) is int and 0 < value <= 10_000:
            kept[name] = value
    return kept


def _positive(attrs: Node, name: str, most: int) -> Node:
    value = attrs.get(name)
    return {name: value} if type(value) is int and 1 < value <= most else {}


def _mark(mark: Any) -> Node | None:
    kind = mark.get("type") if isinstance(mark, dict) else None
    if kind not in _MARKS:
        raise InvalidBodyError(f"unknown mark {kind!r}")
    if kind != "link":
        return {"type": kind}
    href = (mark.get("attrs") or {}).get("href")
    # An address the learner's page would not follow: the words stay, the link goes.
    return {"type": "link", "attrs": {"href": href}} if _is_safe(href) else None


def _is_safe(href: Any) -> bool:
    if not isinstance(href, str) or len(href) > 2000:
        return False
    try:
        return urlsplit(storable(href)).scheme.lower() in ("http", "https", "mailto")
    except ValueError:
        return False


def plain_text(node: Node) -> str:
    """One line per block, for search and the AI tutor's index."""
    if node["type"] == "text":
        return str(node["text"])
    if node["type"] == "hardBreak":
        return "\n"
    if node["type"] == "image":
        return str((node.get("attrs") or {}).get("alt", ""))
    inline = node["type"] in ("paragraph", "heading", "codeBlock")
    return ("" if inline else "\n").join(plain_text(child) for child in node.get("content", []))
