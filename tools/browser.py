"""Calls to Serpbit's cloud browser and the answers as Dify messages, shared by the browser tools.

The browser runs at Serpbit. The plugin sends it one instruction at a time through the API's MCP endpoint."""

import base64
import ipaddress
import re
from collections.abc import Generator
from typing import Any
from urllib.parse import urlsplit

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools import api

# A slow page can take Serpbit up to 150 seconds.
TIMEOUT = (10, 180)
TEXT_LENGTHS = (500, 100000)

_SCHEME = re.compile(r"([a-z][a-z0-9+.-]*):(?!\d)", re.I)
_SESSION = re.compile(r"s_[0-9a-f]{16}")
_LIVE_VIEW = re.compile(r"https://\S+/live\b")
_LIVE_VIEW_TEXT = re.compile(r" A person can watch it or take over at https://\S+/live\.| · live view: https://\S+/live\b")


def fetch(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    args = {**_browser(p), "url": _url(p), "max_chars": _text_length(p), "wait": p.get("wait"), "screenshot": _yes(p, "screenshot")}
    yield from _messages(tool, _call(tool, "browser_fetch", args))


def open_session(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    args = {**_browser(p), "url": _url(p), "profile": str(p.get("profile") or "").strip()}
    blocks = _call(tool, "browser_open", args)
    # The page's own text comes after the first line, so an ID or a link in it is never taken for the session's.
    first_line = next((b.get("text") or "" for b in blocks if b.get("type") == "text"), "").split("\n", 1)[0]
    session, live_view = _SESSION.search(first_line), _LIVE_VIEW.search(first_line)
    if not session:
        raise api.SerpbitError("Serpbit opened no browser session.")
    yield from _messages(tool, blocks, live_view=_yes(p, "show_live_view"))
    yield tool.create_variable_message("session_id", session[0])
    yield tool.create_variable_message("live_view_url", live_view[0] if live_view else "")


def navigate(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    args = {"session_id": _session(p), "url": _url(p), "max_chars": _text_length(p)}
    yield from _messages(tool, _call(tool, "browser_navigate", args))


def snapshot(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    yield from _messages(tool, _call(tool, "browser_snapshot", {"session_id": _session(p), "max_chars": _text_length(p)}))


def click(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    args = {"session_id": _session(p), "ref": _whole(p, "ref"), "max_chars": _text_length(p)}
    yield from _messages(tool, _call(tool, "browser_click", args))


def type_text(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    # An empty text is sent too: it clears the field.
    args = {"session_id": _session(p), "ref": _whole(p, "ref"), "submit": _yes(p, "submit"), "max_chars": _text_length(p)}
    text = p.get("text")
    yield from _messages(tool, _call(tool, "browser_type", args, text="" if text is None else str(text)))


def screenshot(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    yield from _messages(tool, _call(tool, "browser_screenshot", {"session_id": _session(p), "full_page": _yes(p, "full_page")}))


def close(tool: Tool, p: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
    yield from _messages(tool, _call(tool, "browser_close", {"session_id": _session(p)}))


def _call(tool: Tool, name: str, args: dict[str, Any], **always: Any) -> list[dict[str, Any]]:
    """The content blocks of one browser tool's answer. Arguments with no value are left out: the server's default applies."""
    arguments = {k: v for k, v in args.items() if v not in (None, "", False)} | always
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    credentials = tool.runtime.credentials
    # Once: a call that broke off may have opened a session, clicked or been billed already.
    response = api.call(credentials, "POST", "/mcp", once=True, timeout=TIMEOUT, json=request)
    api.refuse(response, credentials)
    answer = api.json_body(response)
    result = answer.get("result")
    if not isinstance(result, dict):
        error = answer.get("error")
        raise api.SerpbitError(api.masked((error.get("message") if isinstance(error, dict) else "") or "Serpbit gave no answer.", credentials))
    blocks = [b for b in result.get("content") or [] if isinstance(b, dict)]
    if result.get("isError"):
        text = _text(blocks) or "The browser call failed."
        if "open browser session" in text:
            text += ". Close the open session with Browser Close, or wait: a session nobody uses ends after 10 minutes."
        raise api.SerpbitError(api.masked(text, credentials))
    return blocks


def _messages(tool: Tool, blocks: list[dict[str, Any]], live_view: bool = False) -> Generator[ToolInvokeMessage, None, None]:
    """The page as text, and a screenshot as a file. Whoever has the live view link controls the browser, so it is in the
    text only where the app's author asked for it."""
    text = _text(blocks)
    if text:
        yield tool.create_text_message(text if live_view else _LIVE_VIEW_TEXT.sub("", text))
    for block in blocks:
        if block.get("type") == "image":
            picture = base64.b64decode(block.get("data") or "")
            kind = str(block.get("mimeType") or "image/png")
            yield tool.create_blob_message(picture, meta={"mime_type": kind, "filename": f"screenshot.{kind.rsplit('/', 1)[-1]}"})


def _text(blocks: list[dict[str, Any]]) -> str:
    return "\n\n".join(b["text"] for b in blocks if b.get("type") == "text" and b.get("text"))


def _browser(p: dict[str, Any]) -> dict[str, Any]:
    country = str(p.get("country") or "").strip().lower()
    if country and not re.fullmatch("[a-z]{2}", country):
        raise api.SerpbitError("country must be a two-letter code, such as us or de.")
    return {"country": country, "engine": p.get("engine")}


def _url(p: dict[str, Any]) -> str:
    """The address as the browser takes it: http or https, on a public host."""
    url = str(p.get("url") or "").strip()
    if not url:
        raise api.SerpbitError("url is empty.")
    scheme = _SCHEME.match(url)
    if not scheme:
        url = "https://" + url.lstrip("/")
    elif scheme[1].lower() not in ("http", "https"):
        raise api.SerpbitError("url must start with http:// or https://.")
    try:
        host = (urlsplit(url).hostname or "").rstrip(".")
    except ValueError:
        host = ""
    if not host or re.search(r"\s", host):
        raise api.SerpbitError("url is not a web address.")
    try:
        public = ipaddress.ip_address(host).is_global
    except ValueError:
        # A browser reads 0177.0.0.1 and 127.1 as IP addresses too. No public name ends in a number.
        public = "." in host and not re.search(r"\.(localhost|local|internal|\d+|0x[0-9a-f]*)$", host)
    if not public:
        raise api.SerpbitError("url must be on a public website.")
    return url


def _session(p: dict[str, Any]) -> str:
    session = str(p.get("session_id") or "").strip()
    if not _SESSION.fullmatch(session):
        raise api.SerpbitError("session_id must be the ID that Browser Open returned, such as s_0123456789abcdef.")
    return session


def _whole(p: dict[str, Any], name: str) -> int:
    try:
        return int(float(p.get(name)))  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        raise api.SerpbitError(f"{name} must be a whole number.") from None


def _text_length(p: dict[str, Any]) -> int | None:
    if p.get("page_text_length") in (None, ""):
        return None
    low, high = TEXT_LENGTHS
    return max(low, min(high, _whole(p, "page_text_length")))


def _yes(p: dict[str, Any], name: str) -> bool:
    return str(p.get(name)).lower() in ("true", "1", "yes")
