from __future__ import annotations

import json
import mimetypes
import uuid
from pathlib import Path
from urllib.request import Request, urlopen


DISCORD_API_BASE = "https://discord.com/api/v10"
USER_AGENT = "kbo-ranking-discord-automation/1.0"


class DiscordSendError(RuntimeError):
    pass


def send_image_message(
    bot_token: str,
    channel_id: str,
    content: str,
    image_path: Path,
    timeout: int = 30,
) -> str:
    if not image_path.exists() or image_path.stat().st_size <= 0:
        raise DiscordSendError(f"Attachment does not exist or is empty: {image_path}")

    boundary = f"----kbo-ranking-{uuid.uuid4().hex}"
    body = _build_multipart_body(boundary, content, image_path)
    request = Request(
        f"{DISCORD_API_BASE}/channels/{channel_id}/messages",
        data=body,
        headers={
            "Authorization": f"Bot {bot_token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        raw = response.read().decode("utf-8", errors="replace")
        if response.status < 200 or response.status >= 300:
            raise DiscordSendError(f"Discord send failed: HTTP {response.status} {raw}")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DiscordSendError(f"Discord response was not JSON: {raw}") from exc
    message_id = str(payload.get("id") or "")
    if not message_id:
        raise DiscordSendError(f"Discord response did not include a message id: {raw}")
    return message_id


def _build_multipart_body(boundary: str, content: str, image_path: Path) -> bytes:
    mime_type = mimetypes.guess_type(image_path.name)[0] or "application/octet-stream"
    payload_json = json.dumps({"content": content}, ensure_ascii=False).encode("utf-8")
    file_bytes = image_path.read_bytes()

    parts = [
        b"--" + boundary.encode("ascii"),
        b'Content-Disposition: form-data; name="payload_json"',
        b"Content-Type: application/json; charset=utf-8",
        b"",
        payload_json,
        b"--" + boundary.encode("ascii"),
        f'Content-Disposition: form-data; name="files[0]"; filename="{image_path.name}"'.encode("utf-8"),
        f"Content-Type: {mime_type}".encode("ascii"),
        b"",
        file_bytes,
        b"--" + boundary.encode("ascii") + b"--",
        b"",
    ]
    return b"\r\n".join(parts)
