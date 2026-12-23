from datetime import timedelta
from mimetypes import guess_extension
from pathlib import Path
import re

from django.core.exceptions import ValidationError
from django.http import FileResponse, HttpResponse


ATTACHMENT_LIMIT = 30 * 1024 * 1024
VIDEO_LIFETIME = timedelta(days=7)
VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".mpeg", ".mpg", ".m4v",
    ".3gp", ".3g2", ".ogv", ".wmv", ".flv", ".ts", ".m2ts", ".vob",
}
AUDIO_EXTENSIONS = {".weba", ".m4a", ".ogg", ".opus", ".wav", ".mp3", ".aac", ".flac"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def attachment_kind(filename):
    extension = Path(filename).suffix.lower()
    if extension in VIDEO_EXTENSIONS:
        return "video"
    if extension in AUDIO_EXTENSIONS:
        return "audio"
    if extension in IMAGE_EXTENSIONS:
        return "image"
    return "file"


def validate_ticket_attachment(attachment):
    if not attachment:
        return attachment
    if attachment.size > ATTACHMENT_LIMIT:
        raise ValidationError("حجم پیوست نباید بیشتر از ۳۰ مگابایت باشد.")
    content_type = (getattr(attachment, "content_type", None) or "").lower().split(";")[0]
    if content_type.startswith("video/") and attachment_kind(attachment.name) != "video":
        extension = guess_extension(content_type)
        attachment.name += extension if extension in VIDEO_EXTENSIONS else ".mp4"
    return attachment


def attachment_response(request, stream, *, filename, download, content_type):
    response = FileResponse(stream, as_attachment=download, filename=filename, content_type=content_type)
    size = int(response["Content-Length"])
    response["Accept-Ranges"] = "bytes"
    requested = request.headers.get("Range")
    if not requested:
        return response
    match = re.fullmatch(r"bytes=([0-9]{0,19})-([0-9]{0,19})", requested)
    start, end = size, -1
    if match:
        first, last = match.groups()
        if first:
            start, end = int(first), min(int(last), size - 1) if last else size - 1
        elif last and int(last):
            start, end = max(0, size - int(last)), size - 1
    if start > end:
        response.close()
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
    response.status_code = 206
    response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Content-Length"] = end - start + 1
    stream.seek(start)

    def chunks():
        remaining = end - start + 1
        while remaining:
            data = stream.read(min(65536, remaining))
            if not data:
                break
            yield data
            remaining -= len(data)

    response.streaming_content = chunks()
    return response
