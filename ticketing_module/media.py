from pathlib import Path
from datetime import timedelta
import logging

from django.core.exceptions import ValidationError
from django.utils import timezone

VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".flv", ".3gp", ".mpg", ".mpeg",
                    ".wmv", ".ts", ".ogv", ".vob", ".mts", ".3g2", ".asf", ".m2ts"}


def classify(file):
    ext = Path(file.name).suffix.lower()
    mime = getattr(file, "content_type", "") or ""
    file.seek(0)
    head = file.read(65536)
    file.seek(0)
    webm = head.startswith(b"\x1aE\xdf\xa3")
    mp4 = head[4:8] == b"ftyp"
    video = (mime.startswith("video/") or ext in VIDEO_EXTENSIONS or webm or mp4
             or head[8:12] == b"AVI " or head.startswith((b"FLV", b"\x00\x00\x01\xba")))
    if video and file.size > 20 * 1024 * 1024:
        raise ValidationError("حداکثر حجم مجاز ویدیو ۲۰ مگابایت است.")
    if webm and b"A_OPUS" in head and not any(codec in head for codec in (b"V_VP", b"V_AV1", b"V_MPEG")):
        return "audio"
    if ext == ".m4a" and b"vide" not in head:
        return "audio"
    if mime.startswith("audio/") and not (webm or mp4) and ext in {".webm", ".mp4"}:
        return "audio"
    if video:
        return "video"
    if mime.startswith("audio/") or ext in {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".opus"}:
        return "audio"
    return ""


class TicketMediaMixin:
    def clean_attachment(self):
        file = self.cleaned_data.get("attachment")
        self.media_kind = classify(file) if file else ""
        return file

    def clean(self):
        data = super().clean()
        if not data.get("content") and "attachment" not in self.errors:
            if data.get("attachment"):
                data["content"] = "پیام صوتی" if self.media_kind == "audio" else "پیوست"
            else:
                self.add_error("content", "متن پیام را بنویسید، فایل انتخاب کنید یا صدا ضبط کنید.")
        return data


def purge_videos():
    from .models import TicketMessage
    expired = TicketMessage.objects.filter(media_kind="video", created_at__lte=timezone.now()-timedelta(days=7))
    for message in expired.exclude(attachment="").exclude(attachment=None).iterator():
        try:
            message.attachment.delete(save=False)
        except OSError:
            logging.exception("Could not delete video for ticket message %s", message.pk)
            continue
        message.save(update_fields=["attachment"])
