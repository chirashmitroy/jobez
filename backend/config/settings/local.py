"""
Run the backend with Python and PostgreSQL only — no Redis, no Docker.

This exists so the API can be started from a laptop with one command. It
changes nothing about how the API behaves; it only swaps the things that
would otherwise need extra services for single-process equivalents:

  cache          Redis            -> local memory
  channel layer  Redis            -> in memory (fine for one process)
  Celery         Redis broker     -> tasks run inline, as the test settings do
  PDF rendering  WeasyPrint/GTK   -> Pillow, only if GTK is missing

`daphne` is added at the front of INSTALLED_APPS so `runserver` serves ASGI.
Without it `runserver` is HTTP-only and every WebSocket answers 404, which
shows up as chat and notifications silently never arriving.

Use it with --settings=config.settings.local, or set
DJANGO_SETTINGS_MODULE=config.settings.local.

Not for production: in-memory channels do not work across processes, and
inline Celery means a slow task blocks the request that triggered it. Use
config.settings.prod (or docker compose) for anything real.
"""

import html as html_module
import io
import re
import sys
import types

from .dev import *  # noqa: F403

# runserver only speaks ASGI when daphne is installed ahead of staticfiles.
if "daphne" not in INSTALLED_APPS:  # noqa: F405
    INSTALLED_APPS = ["daphne", *INSTALLED_APPS]  # noqa: F405

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "jobez-local",
    }
}

CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# No broker, no worker: anything queued runs immediately, in-process. This is
# what makes the sandbox payment webhook land without `celery -A config worker`
# running alongside.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"


# ---------------------------------------------------------------------------
# PDF rendering without GTK
#
# apps/billing/pdf.py and apps/cases/pack.py import WeasyPrint at module top.
# WeasyPrint needs the GTK runtime, which ships with Linux and the Docker
# image but not with Python on Windows, where importing it raises:
#
#   OSError: cannot load library 'libgobject-2.0-0'
#
# That kills `seed_demo --with-cases` before it starts. Rather than ask every
# person who clones this to install MSYS2 and GTK, this registers a stand-in
# module under the name `weasyprint` *only when the real one cannot load*.
# Settings are imported before any app, so the stand-in is in place by the
# time those modules run their imports.
#
# The stand-in renders the document's text onto pages with Pillow (already a
# dependency) and saves a real, valid PDF. Invoices and evidence packs still
# download and open; they are plain text instead of the styled template, and
# each page says so. Install GTK, or use docker compose, for the real layout.
# ---------------------------------------------------------------------------

PAGE_SIZE = (794, 1123)
PAGE_MARGIN = 64
PAGE_LINE_HEIGHT = 17
PAGE_NOTICE = "Rendered without WeasyPrint - plain text only. See README."


def _pdf_text_lines(markup):
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    body = re.sub(r"(?i)<(br|/p|/div|/tr|/h[1-6]|/li)\s*/?>", "\n", body)
    body = re.sub(r"<[^>]+>", " ", body)
    body = html_module.unescape(body)
    lines = []
    for raw in body.split("\n"):
        collapsed = re.sub(r"[ \t\xa0]+", " ", raw).strip()
        if collapsed:
            lines.append(collapsed)
    return lines


def _pdf_wrapped(lines, font, measure, width):
    wrapped = []
    for line in lines:
        current = ""
        for word in line.split(" "):
            trial = f"{current} {word}".strip()
            if measure.textlength(trial, font=font) <= width:
                current = trial
            else:
                if current:
                    wrapped.append(current)
                current = word
        wrapped.append(current)
    return wrapped


def _pdf_from_html(markup):
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 13)
    except OSError:
        try:
            font = ImageFont.truetype("arial.ttf", 13)
        except OSError:
            font = ImageFont.load_default()

    measure = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    usable = PAGE_SIZE[0] - 2 * PAGE_MARGIN
    lines = _pdf_wrapped(_pdf_text_lines(markup), font, measure, usable)
    per_page = (PAGE_SIZE[1] - 2 * PAGE_MARGIN - 40) // PAGE_LINE_HEIGHT
    chunks = [lines[i : i + per_page] for i in range(0, len(lines), per_page)] or [[]]

    pages = []
    for chunk in chunks:
        page = Image.new("RGB", PAGE_SIZE, "white")
        draw = ImageDraw.Draw(page)
        y = PAGE_MARGIN
        draw.text((PAGE_MARGIN, y), PAGE_NOTICE, fill=(150, 150, 150), font=font)
        y += 40
        for line in chunk:
            draw.text((PAGE_MARGIN, y), line, fill=(17, 17, 17), font=font)
            y += PAGE_LINE_HEIGHT
        pages.append(page)

    buffer = io.BytesIO()
    pages[0].save(
        buffer, format="PDF", save_all=True, append_images=pages[1:], resolution=96.0
    )
    return buffer.getvalue()


def _install_pdf_fallback():
    class HTML:
        def __init__(self, string="", **kwargs):
            self._markup = string

        def write_pdf(self, *args, **kwargs):
            return _pdf_from_html(self._markup)

    module = types.ModuleType("weasyprint")
    module.HTML = HTML
    module.__version__ = "0-pillow-fallback"
    sys.modules["weasyprint"] = module


try:
    import weasyprint  # noqa: F401
except Exception:
    _install_pdf_fallback()


# ---------------------------------------------------------------------------
# File type detection without libmagic
#
# apps/core/validators.py imports python-magic, which wraps the libmagic C
# library. Linux and the Docker image have it; Windows does not, so the import
# raises "failed to find libmagic. Check your installation" and nothing starts.
#
# The proper fix is one command:  pip install python-magic-bin
# which ships the DLLs. This stand-in covers the case where that is not
# installed, so the project still runs out of the box.
#
# validators.py makes exactly one call, magic.from_buffer(sample, mime=True),
# and compares the answer against a fixed allow-list: pdf, jpeg, png, webp and
# zip (which also covers docx and xlsx). Those five are identified by their
# leading bytes, which is what libmagic does for them too. Anything else
# returns application/octet-stream and is therefore rejected, so an unknown
# file fails closed rather than being waved through.
# ---------------------------------------------------------------------------


def _sniff_mime(sample):
    if sample.startswith(b"%PDF-"):
        return "application/pdf"
    if sample.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if sample.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if sample.startswith(b"RIFF") and sample[8:12] == b"WEBP":
        return "image/webp"
    if sample.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return "application/zip"
    return "application/octet-stream"


def _install_magic_fallback():
    def from_buffer(buffer, mime=False):
        data = bytes(buffer[:32]) if buffer else b""
        detected = _sniff_mime(data)
        return detected if mime else detected.split("/")[-1]

    module = types.ModuleType("magic")
    module.from_buffer = from_buffer
    module.__version__ = "0-signature-fallback"
    sys.modules["magic"] = module


try:
    import magic  # noqa: F401
except Exception:
    _install_magic_fallback()
