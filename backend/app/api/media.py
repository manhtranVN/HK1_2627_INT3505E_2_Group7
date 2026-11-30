from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from flask import Blueprint, Response, current_app, request

from app.errors.exceptions import not_found

media_bp = Blueprint("media", __name__)

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_CHUNK_SIZE = 65536


def _parse_byte_range(range_header: str, file_size: int) -> tuple[int, int] | None:
    match = _RANGE_RE.match(range_header.strip())
    if not match or file_size <= 0:
        return None

    start_raw, end_raw = match.groups()
    if not start_raw and not end_raw:
        return None

    if not start_raw:
        suffix_length = int(end_raw)
        if suffix_length <= 0:
            return None
        start = max(0, file_size - suffix_length)
        end = file_size - 1
        return start, end

    start = int(start_raw)
    if start >= file_size:
        return None

    if not end_raw:
        end = file_size - 1
    else:
        end = min(int(end_raw), file_size - 1)

    if start > end:
        return None
    return start, end


def _stream_file_slice(file_path: Path, start: int, length: int):
    remaining = length
    with file_path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            chunk = fh.read(min(_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@media_bp.get("/media/<path:filename>")
def stream_media(filename: str):
    media_root = Path(current_app.config["MEDIA_DIR"]).resolve()
    target = (media_root / filename).resolve()

    if not target.is_relative_to(media_root) or not target.is_file():
        raise not_found("Không tìm thấy tệp video được yêu cầu.")

    file_size = target.stat().st_size
    mimetype = mimetypes.guess_type(target.name)[0] or "video/mp4"
    range_header = request.headers.get("Range")

    if not range_header:
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
            "Cache-Control": "public, max-age=3600",
        }
        return Response(
            _stream_file_slice(target, 0, file_size),
            status=200,
            mimetype=mimetype,
            headers=headers,
            direct_passthrough=True,
        )

    parsed = _parse_byte_range(range_header, file_size)
    if parsed is None:
        return Response(
            status=416,
            headers={
                "Content-Range": f"bytes */{file_size}",
                "Accept-Ranges": "bytes",
            },
        )

    start, end = parsed
    length = end - start + 1
    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Cache-Control": "public, max-age=3600",
    }
    return Response(
        _stream_file_slice(target, start, length),
        status=206,
        mimetype=mimetype,
        headers=headers,
        direct_passthrough=True,
    )
