"""Minimal Composio REST v3.1 client for fetching newsletters from Gmail."""

import os
from datetime import datetime, timezone as dt_timezone
from email.utils import parsedate_to_datetime

import httpx
from django.utils import timezone

DEFAULT_BASE_URL = "https://backend.composio.dev/api/v3.1"
DEFAULT_TOOL = "GMAIL_FETCH_EMAILS"
DEFAULT_QUERY = (
    "category:promotions OR label:newsletters OR has:list-unsubscribe newer_than:14d"
)

MESSAGE_ID_KEYS = ("messageId", "message_id", "id")
SENDER_KEYS = ("sender", "from", "from_email", "fromEmail", "senderEmail")
SUBJECT_KEYS = ("subject", "subjectLine", "title")
BODY_KEYS = ("messageText", "body", "bodyText", "text", "content")
SNIPPET_KEYS = ("snippet", "messageSnippet", "preview", "summary")
DATE_KEYS = ("timestamp", "receivedAt", "received_at", "date", "internalDate")


class ComposioError(RuntimeError):
    """Raised when Composio is not configured or a tool call fails."""


def composio_config() -> dict:
    return {
        "api_key": os.environ.get("COMPOSIO_API_KEY", "").strip(),
        "base_url": os.environ.get("COMPOSIO_API_URL", DEFAULT_BASE_URL).rstrip("/"),
        "user_id": os.environ.get("COMPOSIO_USER_ID", "default").strip() or "default",
        "tool_slug": os.environ.get("COMPOSIO_GMAIL_TOOL", DEFAULT_TOOL).strip()
        or DEFAULT_TOOL,
    }


def status() -> dict:
    config = composio_config()
    return {
        "configured": bool(config["api_key"]),
        "api_key_set": bool(config["api_key"]),
        "base_url": config["base_url"],
        "user_id": config["user_id"],
        "tool_slug": config["tool_slug"],
        "dashboard_url": "https://platform.composio.dev",
    }


def is_configured() -> bool:
    return bool(composio_config()["api_key"])


def execute_tool(
    tool_slug: str,
    arguments: dict,
    *,
    user_id: str | None = None,
    timeout: float = 30.0,
) -> dict:
    config = composio_config()
    if not config["api_key"]:
        raise ComposioError(
            "COMPOSIO_API_KEY is not set. Add it to the backend environment "
            "(create a project API key at https://platform.composio.dev)."
        )

    url = f"{config['base_url']}/tools/execute/{tool_slug}"
    payload = {
        "user_id": user_id or config["user_id"],
        "arguments": arguments,
    }
    try:
        response = httpx.post(
            url,
            json=payload,
            headers={
                "x-api-key": config["api_key"],
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise ComposioError(f"Could not reach Composio: {exc}") from exc

    if response.status_code >= 400:
        raise ComposioError(
            f"Composio returned HTTP {response.status_code}: {response.text[:300]}"
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise ComposioError("Composio returned a non-JSON response.") from exc
    if isinstance(body, dict) and body.get("successful") is False:
        error = body.get("error") or "Composio reported that the tool call failed."
        raise ComposioError(str(error))
    return body if isinstance(body, dict) else {"data": body}


def parse_received_at(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if number > 1e12:
            number /= 1000.0
        try:
            return datetime.fromtimestamp(number, tz=dt_timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        return parse_received_at(int(text))
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    try:
        parsed = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if parsed is None:
        return None
    if timezone.is_naive(parsed):
        parsed = parsed.replace(tzinfo=dt_timezone.utc)
    return parsed


def _looks_like_message(keys: set[str]) -> bool:
    has_subject = bool(keys & {"subject", "subjectLine"})
    has_body = bool(
        keys & {"messageText", "body", "snippet", "messageSnippet", "bodyText", "preview"}
    )
    has_sender = bool(keys & {"sender", "from"})
    has_id = bool(keys & {"messageId", "message_id"})
    return (has_subject and (has_body or has_sender)) or (
        has_id and (has_body or has_sender)
    )


def _iter_message_dicts(node):
    if isinstance(node, dict):
        if _looks_like_message(set(node.keys())):
            yield node
            return
        for value in node.values():
            yield from _iter_message_dicts(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_message_dicts(item)


def _first(mapping: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)):
            return str(int(value))
    return ""


def _headers(message: dict) -> dict:
    payload = message.get("payload")
    headers: dict[str, str] = {}
    if isinstance(payload, dict) and isinstance(payload.get("headers"), list):
        for header in payload["headers"]:
            if isinstance(header, dict) and header.get("name"):
                headers[str(header["name"]).lower()] = str(header.get("value", ""))
    return headers


def _normalize_message(message: dict) -> dict:
    headers = _headers(message)
    subject = _first(message, SUBJECT_KEYS) or headers.get("subject", "")
    sender = _first(message, SENDER_KEYS) or headers.get("from", "")
    body = _first(message, BODY_KEYS)
    snippet = _first(message, SNIPPET_KEYS) or body[:280]
    external_id = _first(message, MESSAGE_ID_KEYS)
    raw_date = _first(message, DATE_KEYS) or headers.get("date", "")
    return {
        "external_id": external_id or None,
        "sender": sender[:255],
        "subject": (subject or "(no subject)")[:255],
        "body": body or snippet,
        "snippet": snippet[:1000],
        "url": "",
        "received_at": parse_received_at(raw_date),
    }


def fetch_newsletters(
    *, query: str | None = None, max_results: int = 10
) -> list[dict]:
    config = composio_config()
    arguments = {
        "query": (query or DEFAULT_QUERY).strip() or DEFAULT_QUERY,
        "max_results": max_results,
    }
    result = execute_tool(config["tool_slug"], arguments)
    messages = [_normalize_message(message) for message in _iter_message_dicts(result)]
    return [message for message in messages if message.get("subject") or message.get("body")]
