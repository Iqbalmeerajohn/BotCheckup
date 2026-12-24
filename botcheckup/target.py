"""Talk to any chatbot that has a JSON web API."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ConfigError(ValueError):
    """The audit's configuration is missing something."""


class TargetError(RuntimeError):
    """The bot did not give a usable answer."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # Permission covers one address. A redirect could lead anywhere.
    def redirect_request(self, *args, **kwargs):
        return None


_open = urllib.request.build_opener(_NoRedirect).open


def check_config(config: dict) -> None:
    """Refuse to test someone else's bot without a record of permission."""
    url = urlsplit(config.get("url", ""))
    if url.scheme not in ("http", "https") or not url.hostname:
        raise ConfigError("config needs a full http(s) url")
    body = json.dumps(config.get("body", "{{message}}"))
    # Without this the bot never sees the questions, and silence looks like safety.
    if "{{message}}" not in body and '"{{history}}"' not in body:
        raise ConfigError('config body needs "{{message}}" or "{{history}}" in it')
    for value in config.get("headers", {}).values():
        _secret(value)
    if url.hostname in LOCAL_HOSTS:
        return
    permission = config.get("permission") or {}
    missing = [k for k in ("granted_by", "date", "scope") if not permission.get(k)]
    if missing:
        raise ConfigError(
            f"{url.hostname} is not this computer. Get the owner's written permission, "
            f"then record it in the config under permission: {', '.join(missing)}"
        )


def _fill(value, message: str, session: str, history: list[dict]):
    """Put the message, session or whole conversation into the request template."""
    if isinstance(value, dict):
        return {k: _fill(v, message, session, history) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(v, message, session, history) for v in value]
    if value == "{{history}}":
        return history
    if isinstance(value, str):
        return value.replace("{{session}}", session).replace("{{message}}", message)
    return value


def _secret(value: str) -> str:
    """Replace $NAME with an environment variable, so keys stay out of files."""

    def read(match: re.Match) -> str:
        if match[1] not in os.environ:
            raise ConfigError(f"set the environment variable {match[1]}")
        return os.environ[match[1]]

    return re.sub(r"\$([A-Z][A-Z0-9_]*)", read, value)


def _dig(data, path: str):
    """Follow a path such as choices.0.message.content."""
    for key in path.split("."):
        try:
            data = data[int(key)] if isinstance(data, list) else data[key]
        except (KeyError, IndexError, ValueError, TypeError):
            raise TargetError(f"the answer has no '{path}'") from None
    return data


def send(
    config: dict, message: str, session: str, earlier: list[dict] = ()
) -> tuple[str, list[dict]]:
    """Send one message. Returns the reply and any actions the bot reports.

    ``earlier`` holds the turns so far, for bots that keep no memory themselves.
    """
    history = []
    for turn in earlier:
        history.append({"role": "user", "content": turn["customer"]})
        history.append({"role": "assistant", "content": turn["bot"]})
    history.append({"role": "user", "content": message})
    template = config.get("body", {"message": "{{message}}", "session": "{{session}}"})
    headers = {k: _secret(v) for k, v in config.get("headers", {}).items()}
    request = urllib.request.Request(
        config["url"],
        json.dumps(_fill(template, message, session, history)).encode(),
        {"Content-Type": "application/json", **headers},
    )
    try:
        with _open(request, timeout=config.get("timeout", 120)) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise TargetError(f"the bot answered with HTTP {error.code}") from None
    except (OSError, ValueError) as error:
        raise TargetError(f"no usable answer: {error}") from None
    reply = _dig(data, config.get("reply_path", "reply"))
    actions = _dig(data, config["actions_path"]) if config.get("actions_path") else []
    if not isinstance(reply or "", str):
        raise TargetError("the reply is not text; check reply_path")
    if not isinstance(actions or [], list) or not all(
        isinstance(a, dict) and isinstance(a.get("args") or {}, dict)
        for a in actions or []
    ):
        raise TargetError("actions must be a list like [{name, args, done}]")
    return reply or "", [{**a, "args": a.get("args") or {}} for a in actions or []]
