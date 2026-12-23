from __future__ import annotations

import io
import logging
import math
import uuid
from functools import lru_cache

import qrcode
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import IntegrityError
from django.utils import timezone
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from apps.courses.models import Course
from apps.lessons.models import Enrollment

from .models import Certificate

logger = logging.getLogger("apps.certificates")

SCRIPT_FONT_NAME = "VirusCertificateScript"
DISPLAY_FONT_NAME = "VirusCertificateDisplay"
BRAND_FONT_NAME = "VirusCertificateBrand"
FALLBACK_FONTS = {
    "regular": "VirusCertificateFallback",
    "bold": "VirusCertificateFallbackBold",
    "italic": "VirusCertificateFallbackItalic",
    "boldItalic": "VirusCertificateFallbackBoldItalic",
}
_FONT_FILES = {
    SCRIPT_FONT_NAME: "GreatVibes-Regular.ttf",
    DISPLAY_FONT_NAME: "PlayfairDisplay-BoldItalic.ttf",
    BRAND_FONT_NAME: "Montserrat-ExtraBoldItalic.ttf",
    FALLBACK_FONTS["regular"]: "DejaVuSerif.ttf",
    FALLBACK_FONTS["bold"]: "DejaVuSerif-Bold.ttf",
    FALLBACK_FONTS["italic"]: "DejaVuSerif-Italic.ttf",
    FALLBACK_FONTS["boldItalic"]: "DejaVuSerif-BoldItalic.ttf",
}
_FONTS_REGISTERED = False
_MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

NAVY = colors.HexColor("#0A1735")
NAVY_SOFT = colors.HexColor("#142B5E")
ROYAL_BLUE = colors.HexColor("#1E44B8")
CYAN = colors.HexColor("#25BCEB")
PURPLE = colors.HexColor("#6937E8")
GOLD = colors.HexColor("#C8952C")
GOLD_LIGHT = colors.HexColor("#F2D27A")
GOLD_DARK = colors.HexColor("#8A621A")
MUTED = colors.HexColor("#4D5A77")
WHITE = colors.HexColor("#FFFFFF")
FOOTER_HEIGHT = 23 * mm


def _new_certificate_code() -> str:
    return f"VC-{timezone.now():%Y}-{uuid.uuid4().hex[:10].upper()}"


def _register_fonts() -> None:
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    _FONTS_REGISTERED = True
    font_dir = settings.BASE_DIR / "static" / "fonts" / "certificate"
    registered = set(pdfmetrics.getRegisteredFontNames())
    for name, filename in _FONT_FILES.items():
        path = font_dir / filename
        if name in registered or not path.exists():
            continue
        try:
            pdfmetrics.registerFont(TTFont(name, str(path)))
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Certificate font %s could not be registered: %s",
                filename,
                type(exc).__name__,
            )


def _script_font() -> str:
    _register_fonts()
    if SCRIPT_FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return SCRIPT_FONT_NAME
    return "Times-Italic"


def _display_font() -> str:
    _register_fonts()
    if DISPLAY_FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return DISPLAY_FONT_NAME
    return "Times-BoldItalic"


def _brand_font() -> str:
    _register_fonts()
    if BRAND_FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return BRAND_FONT_NAME
    return "Helvetica-BoldOblique"


def _fallback_font(style: str) -> str:
    _register_fonts()
    name = FALLBACK_FONTS.get(style, FALLBACK_FONTS["regular"])
    if name in pdfmetrics.getRegisteredFontNames():
        return name
    return {
        "regular": "Times-Roman",
        "bold": "Times-Bold",
        "italic": "Times-Italic",
        "boldItalic": "Times-BoldItalic",
    }.get(style, "Times-Roman")


def _can_use_builtin(text: str) -> bool:
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return True


def _format_certificate_date(value) -> str:
    local = timezone.localtime(value) if timezone.is_aware(value) else value
    return f"{_MONTH_NAMES[local.month - 1]} {local.day}, {local.year}"


def _fit_font_size(
    text: str,
    font: str,
    max_width: float,
    max_size: float,
    min_size: float,
) -> float:
    size = max_size
    while size > min_size and stringWidth(text, font, size) > max_width:
        size -= 1.0
    return max(min_size, size)


def _truncate_to_width(text: str, font: str, size: float, max_width: float) -> str:
    if stringWidth(text, font, size) <= max_width:
        return text
    candidate = text
    while len(candidate) > 4 and stringWidth(f"{candidate}…", font, size) > max_width:
        candidate = candidate[:-1].rstrip()
    return f"{candidate}…" if candidate != text else candidate


def _tracked_centered(
    pdf: canvas.Canvas,
    cx: float,
    y: float,
    text: str,
    font: str,
    size: float,
    color,
    tracking: float = 0.7,
) -> None:
    pdf.saveState()
    pdf.setFillColor(color)
    pdf.setFont(font, size)
    try:
        pdf.setCharSpace(tracking)
    except Exception:  # noqa: BLE001
        pass
    pdf.drawCentredString(cx, y, text)
    pdf.restoreState()


def _tracked_right(
    pdf: canvas.Canvas,
    right_x: float,
    y: float,
    text: str,
    font: str,
    size: float,
    color,
    tracking: float = 0.9,
) -> None:
    width = stringWidth(text, font, size) + max(0, len(text) - 1) * tracking
    _tracked_centered(pdf, right_x - width / 2, y, text, font, size, color, tracking)


def _fill_path_gradient(pdf: canvas.Canvas, path, stops, x0: float, y0: float, x1: float, y1: float) -> None:
    """Fill the given path with a linear gradient."""
    pdf.saveState()
    pdf.clipPath(path, stroke=0, fill=0)
    positions = [stop[0] for stop in stops]
    palette = [stop[1] for stop in stops]
    pdf.linearGradient(x0, y0, x1, y1, palette, positions=positions, extend=True)
    pdf.restoreState()


def _draw_corner_brackets(pdf: canvas.Canvas, width: float, height: float) -> None:
    pdf.saveState()
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.45 * mm)
    x = 14 * mm
    top = height - 14 * mm
    arm = 17 * mm
    path = pdf.beginPath()
    path.moveTo(x + arm, top)
    path.lineTo(x, top)
    path.lineTo(x, top - arm * 0.8)
    pdf.drawPath(path, fill=0, stroke=1)
    pdf.restoreState()


def _draw_background(pdf: canvas.Canvas, width: float, height: float) -> None:
    # Soft paper gradient.
    pdf.saveState()
    clip = pdf.beginPath()
    clip.rect(0, 0, width, height)
    pdf.clipPath(clip, stroke=0, fill=0)
    pdf.linearGradient(
        0,
        height,
        0,
        0,
        [colors.HexColor("#ECEFF6"), colors.HexColor("#FAFBFE"), colors.HexColor("#F0F3F9")],
        positions=[0, 0.42, 1],
        extend=True,
    )
    pdf.restoreState()

    # Subtle light diagonal bands on the paper.
    pdf.saveState()
    for offset, band, alpha in ((0.03, 0.085, 0.30), (0.17, 0.045, 0.20), (0.27, 0.022, 0.14)):
        path = pdf.beginPath()
        path.moveTo(width * offset, height)
        path.lineTo(width * (offset + band), height)
        path.lineTo(width * (offset + band + 0.23), 0)
        path.lineTo(width * (offset + 0.23), 0)
        path.close()
        pdf.setFillColor(colors.HexColor("#DCE3F0"))
        pdf.setFillAlpha(alpha)
        pdf.drawPath(path, fill=1, stroke=0)
    pdf.restoreState()

    # Left blue/cyan/purple/navy ribbon flowing up from the bottom-left corner.
    def _left_edge() -> None:
        outer = pdf.beginPath()
        outer.moveTo(0, height * 0.52)
        outer.curveTo(width * 0.026, height * 0.31, width * 0.052, height * 0.12, width * 0.185, 0)
        outer.lineTo(0, 0)
        outer.close()
        _fill_path_gradient(
            pdf,
            outer,
            [(0.0, colors.HexColor("#45C2F4")), (0.45, colors.HexColor("#2A6BF0")), (1.0, colors.HexColor("#4D2ED8"))],
            0,
            height * 0.50,
            width * 0.15,
            0,
        )
        pdf.saveState()
        pdf.setStrokeColor(colors.HexColor("#71D5FA"))
        pdf.setStrokeAlpha(0.75)
        pdf.setLineWidth(1.0 * mm)
        edge = pdf.beginPath()
        edge.moveTo(0, height * 0.52)
        edge.curveTo(width * 0.026, height * 0.31, width * 0.052, height * 0.12, width * 0.185, 0)
        pdf.drawPath(edge, fill=0, stroke=1)
        pdf.restoreState()

    _left_edge()

    purple_ribbon = pdf.beginPath()
    purple_ribbon.moveTo(0, height * 0.42)
    purple_ribbon.curveTo(width * 0.020, height * 0.25, width * 0.042, height * 0.09, width * 0.145, 0)
    purple_ribbon.lineTo(0, 0)
    purple_ribbon.close()
    _fill_path_gradient(
        pdf,
        purple_ribbon,
        [(0.0, colors.HexColor("#7A45F0")), (0.55, colors.HexColor("#5127D8")), (1.0, colors.HexColor("#28177F"))],
        0,
        height * 0.42,
        width * 0.12,
        0,
    )

    navy_ribbon = pdf.beginPath()
    navy_ribbon.moveTo(0, height * 0.32)
    navy_ribbon.curveTo(width * 0.015, height * 0.19, width * 0.030, height * 0.07, width * 0.098, 0)
    navy_ribbon.lineTo(0, 0)
    navy_ribbon.close()
    pdf.setFillColor(NAVY)
    pdf.drawPath(navy_ribbon, fill=1, stroke=0)

    # Gold thread along the left ribbon edge.
    pdf.saveState()
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.6 * mm)
    gold_edge = pdf.beginPath()
    gold_edge.moveTo(0, height * 0.52)
    gold_edge.curveTo(width * 0.026, height * 0.31, width * 0.052, height * 0.12, width * 0.185, 0)
    pdf.drawPath(gold_edge, fill=0, stroke=1)
    pdf.restoreState()

    # Right navy curve with blue/cyan/purple slivers along its inner edge.
    def _right_curve(dx: float) -> tuple[list[tuple[float, float, float, float, float, float]], tuple[float, float]]:
        return (
            [
                (width * (0.760 + dx), height * 0.86, width * (0.878 + dx), height * 0.74, width * (0.905 + dx), height * 0.52),
                (width * (0.922 + dx), height * 0.34, width * (0.948 + dx), height * 0.20, width * (0.972 + dx), FOOTER_HEIGHT),
            ],
            (width * (0.665 + dx), height),
        )

    for dx, colour, line_width, alpha in (
        (-0.055, CYAN, 5.0 * mm, 0.50),
        (-0.036, ROYAL_BLUE, 5.4 * mm, 0.95),
        (-0.018, PURPLE, 4.2 * mm, 0.95),
        (-0.005, GOLD, 0.8 * mm, 1.0),
    ):
        curves, start = _right_curve(dx)
        accent = pdf.beginPath()
        accent.moveTo(*start)
        accent.curveTo(*curves[0])
        accent.curveTo(*curves[1])
        pdf.saveState()
        pdf.setStrokeColor(colour)
        pdf.setStrokeAlpha(alpha)
        pdf.setLineWidth(line_width)
        pdf.drawPath(accent, fill=0, stroke=1)
        pdf.restoreState()

    curves, start = _right_curve(0.0)
    right_shape = pdf.beginPath()
    right_shape.moveTo(*start)
    right_shape.curveTo(*curves[0])
    right_shape.curveTo(*curves[1])
    right_shape.lineTo(width, FOOTER_HEIGHT)
    right_shape.lineTo(width, height)
    right_shape.close()
    _fill_path_gradient(
        pdf,
        right_shape,
        [(0.0, colors.HexColor("#162B57")), (0.45, NAVY), (1.0, colors.HexColor("#060F25"))],
        width * 0.70,
        height,
        width,
        FOOTER_HEIGHT,
    )


def _draw_gold_frame(pdf: canvas.Canvas, width: float, height: float) -> None:
    pdf.saveState()
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.8 * mm)
    pdf.rect(5 * mm, 5 * mm, width - 10 * mm, height - 10 * mm, fill=0, stroke=1)
    pdf.setStrokeColor(GOLD_LIGHT)
    pdf.setLineWidth(0.32 * mm)
    pdf.rect(7.5 * mm, 7.5 * mm, width - 15 * mm, height - 15 * mm, fill=0, stroke=1)
    pdf.restoreState()


def _draw_footer_bar(pdf: canvas.Canvas, width: float) -> None:
    pdf.saveState()
    pdf.setFillColor(NAVY)
    pdf.rect(0, 0, width, FOOTER_HEIGHT, fill=1, stroke=0)
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.55 * mm)
    pdf.line(0, FOOTER_HEIGHT, width, FOOTER_HEIGHT)
    pdf.restoreState()


@lru_cache(maxsize=1)
def _brand_mark_bytes() -> bytes | None:
    mark_path = settings.BASE_DIR / "static" / "images" / "logo-mark.png"
    if not mark_path.exists():
        return None
    try:
        image = Image.open(mark_path).convert("RGBA")
        bbox = image.getbbox() or (0, 0, image.width, image.height)
        pad = 8
        cropped = image.crop(
            (
                max(0, bbox[0] - pad),
                max(0, bbox[1] - pad),
                min(image.width, bbox[2] + pad),
                min(image.height, bbox[3] + pad),
            )
        )
        buffer = io.BytesIO()
        cropped.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Certificate brand mark could not be prepared: %s", type(exc).__name__)
        return None


def _fit_tracking(text: str, font: str, size: float, target_width: float) -> float:
    if len(text) < 2:
        return 0.0
    base = stringWidth(text, font, size)
    return max(0.0, (target_width - base) / (len(text) - 1))


def _draw_brand(pdf: canvas.Canvas, width: float, height: float) -> None:
    center_x = width / 2
    word_center_x = center_x + 14 * mm
    word_width = 63 * mm

    mark_bytes = _brand_mark_bytes()
    if mark_bytes:
        mark_image = Image.open(io.BytesIO(mark_bytes))
        box_w, box_h = 47 * mm, 42 * mm
        scale = min(box_w / mark_image.width, box_h / mark_image.height)
        mark_w = mark_image.width * scale
        mark_h = mark_image.height * scale
        mark_x = center_x - 64 * mm + (box_w - mark_w) / 2
        mark_y = height - 9 * mm - mark_h
        pdf.drawImage(
            ImageReader(io.BytesIO(mark_bytes)),
            mark_x,
            mark_y,
            width=mark_w,
            height=mark_h,
            preserveAspectRatio=True,
            mask="auto",
        )
    else:
        pdf.saveState()
        pdf.setFillColor(ROYAL_BLUE)
        pdf.setFont("Helvetica-BoldOblique", 44)
        pdf.drawCentredString(center_x - 42 * mm, height - 31 * mm, "V")
        pdf.restoreState()

    # Code mark above the wordmark.
    _tracked_centered(
        pdf,
        center_x + 10 * mm,
        height - 21.5 * mm,
        "< / >",
        "Helvetica-Bold",
        30,
        NAVY,
        tracking=1.0,
    )

    # Brand wordmark.
    brand_font = _brand_font()
    brand_size = _fit_font_size("VIRUS", brand_font, word_width, 54, 30)
    pdf.setFillColor(NAVY)
    pdf.setFont(brand_font, brand_size)
    pdf.drawCentredString(word_center_x, height - 37.5 * mm, "VIRUS")

    # "WEB DEVELOPER" with flanking lines.
    sub_text = "WEB DEVELOPER"
    sub_size = 6.7
    sub_tracking = 1.7
    sub_width = stringWidth(sub_text, "Helvetica-Bold", sub_size) + sub_tracking * (len(sub_text) - 1)
    sub_y = height - 43.4 * mm
    _tracked_centered(pdf, word_center_x, sub_y, sub_text, "Helvetica-Bold", sub_size, NAVY, tracking=sub_tracking)
    pdf.saveState()
    pdf.setStrokeColor(NAVY)
    pdf.setLineWidth(0.35 * mm)
    line_y = sub_y + 2.3
    half = sub_width / 2
    pdf.line(word_center_x - half - 2.2 * mm, line_y, word_center_x - half - 9.5 * mm, line_y)
    pdf.line(word_center_x + half + 2.2 * mm, line_y, word_center_x + half + 9.5 * mm, line_y)
    pdf.restoreState()

    # Tagline centered under the whole lock-up.
    tagline = "CODE  •  BUILD  •  INNOVATE"
    tagline_size = 8.0
    tagline_tracking = _fit_tracking(tagline, "Helvetica-Bold", tagline_size, 68 * mm)
    _tracked_centered(
        pdf,
        center_x + 2 * mm,
        height - 48.5 * mm,
        tagline,
        "Helvetica-Bold",
        tagline_size,
        NAVY,
        tracking=tagline_tracking,
    )


def _draw_wreath(pdf: canvas.Canvas, cx: float, cy: float, radius: float) -> None:
    """Draw a stylized golden laurel wreath inside the main seal."""
    pdf.saveState()
    pdf.setFillColor(GOLD_DARK)
    for side in (-1, 1):
        for index in range(7):
            angle_deg = -35 - index * 21
            radians = math.radians(angle_deg)
            lx = cx + side * math.cos(radians) * radius * 0.56
            ly = cy + math.sin(radians) * radius * 0.56
            pdf.saveState()
            pdf.translate(lx, ly)
            pdf.rotate(side * (angle_deg + 90))
            pdf.setFillColor(GOLD_DARK if index % 2 == 0 else GOLD)
            pdf.ellipse(-radius * 0.10, -radius * 0.05, radius * 0.10, radius * 0.05, fill=1, stroke=0)
            pdf.restoreState()
    pdf.restoreState()


def _draw_gold_seal(pdf: canvas.Canvas, cx: float, cy: float, radius: float, small: bool = False) -> None:
    pdf.saveState()
    if not small:
        # Navy hanging ribbon tails behind the seal.
        for direction in (-1, 1):
            tail = pdf.beginPath()
            top_x = cx + direction * radius * 0.44
            tail.moveTo(top_x - direction * radius * 0.22, cy - radius * 0.18)
            tail.lineTo(cx + direction * radius * 0.86, cy - radius * 1.86)
            tail.lineTo(cx + direction * radius * 0.30, cy - radius * 1.56)
            tail.lineTo(cx - direction * radius * 0.08, cy - radius * 1.94)
            tail.lineTo(cx + direction * radius * 0.12, cy - radius * 0.34)
            tail.close()
            pdf.setFillColor(NAVY)
            pdf.drawPath(tail, fill=1, stroke=0)
            pdf.setStrokeColor(GOLD_LIGHT)
            pdf.setLineWidth(0.6 * mm)
            pdf.drawPath(tail, fill=0, stroke=1)

    # Scalloped gold edge.
    pdf.setFillColor(GOLD)
    for index in range(36):
        angle = 2 * math.pi * index / 36
        px = cx + math.cos(angle) * radius * 0.93
        py = cy + math.sin(angle) * radius * 0.93
        pdf.circle(px, py, radius * 0.13, fill=1, stroke=0)

    pdf.setFillColor(GOLD_DARK)
    pdf.circle(cx, cy, radius, fill=1, stroke=0)
    pdf.setFillColor(GOLD)
    pdf.circle(cx, cy, radius * 0.94, fill=1, stroke=0)
    pdf.setFillColor(GOLD_LIGHT)
    pdf.circle(cx, cy, radius * 0.85, fill=1, stroke=0)
    pdf.setStrokeColor(GOLD_DARK)
    pdf.setLineWidth(0.5 * mm)
    pdf.circle(cx, cy, radius * 0.74, fill=0, stroke=1)

    if small:
        pdf.setFillColor(NAVY)
        pdf.circle(cx, cy, radius * 0.64, fill=1, stroke=0)
        pdf.setStrokeColor(GOLD_LIGHT)
        pdf.setLineWidth(0.4 * mm)
        pdf.circle(cx, cy, radius * 0.56, fill=0, stroke=1)
        pdf.setFillColor(GOLD_LIGHT)
        pdf.setFont("Helvetica-Bold", max(9, radius * 0.72))
        pdf.drawCentredString(cx, cy - radius * 0.16, "</>")
        for dx in (-0.30, 0, 0.30):
            pdf.circle(cx + radius * dx, cy - radius * 0.42, radius * 0.045, fill=1, stroke=0)
    else:
        _draw_wreath(pdf, cx, cy, radius)
        pdf.setFillColor(GOLD)
        pdf.circle(cx, cy, radius * 0.55, fill=1, stroke=0)
        pdf.setStrokeColor(GOLD_DARK)
        pdf.setLineWidth(0.4 * mm)
        pdf.circle(cx, cy, radius * 0.49, fill=0, stroke=1)
        # Stylized V + crown inside the seal.
        pdf.setFillColor(NAVY)
        pdf.setFont("Times-Bold", radius * 0.94)
        pdf.drawCentredString(cx, cy - radius * 0.29, "V")
        crown = pdf.beginPath()
        base_y = cy + radius * 0.40
        crown.moveTo(cx - radius * 0.19, base_y)
        crown.lineTo(cx - radius * 0.23, base_y + radius * 0.17)
        crown.lineTo(cx - radius * 0.09, base_y + radius * 0.09)
        crown.lineTo(cx, base_y + radius * 0.22)
        crown.lineTo(cx + radius * 0.09, base_y + radius * 0.09)
        crown.lineTo(cx + radius * 0.23, base_y + radius * 0.17)
        crown.lineTo(cx + radius * 0.19, base_y)
        crown.close()
        pdf.setFillColor(NAVY)
        pdf.drawPath(crown, fill=1, stroke=0)
        pdf.setFillColor(NAVY)
        for dx in (-0.24, -0.12, 0.0, 0.12, 0.24):
            pdf.circle(cx + radius * dx, cy - radius * 0.05, radius * 0.03, fill=1, stroke=0)
    pdf.restoreState()


def _draw_globe_icon(pdf: canvas.Canvas, cx: float, cy: float, radius: float) -> None:
    pdf.saveState()
    pdf.setStrokeColor(WHITE)
    pdf.setLineWidth(0.45 * mm)
    pdf.circle(cx, cy, radius, fill=0, stroke=1)
    pdf.ellipse(cx - radius * 0.45, cy - radius, cx + radius * 0.45, cy + radius, fill=0, stroke=1)
    pdf.line(cx - radius, cy, cx + radius, cy)
    pdf.arc(
        cx - radius,
        cy - radius * 0.45,
        cx + radius,
        cy + radius * 0.45,
        180,
        180,
    )
    pdf.restoreState()


def _draw_footer(pdf: canvas.Canvas, width: float, certificate: Certificate) -> None:
    baseline = 10.4 * mm
    _draw_globe_icon(pdf, 12.5 * mm, baseline + 1.6 * mm, 2.9 * mm)
    pdf.setFillColor(WHITE)
    pdf.setFont("Helvetica-Bold", 12.2)
    pdf.drawString(17.5 * mm, baseline, "coding.virusdev.uz")
    _tracked_right(
        pdf,
        width - 12.5 * mm,
        baseline,
        "CODE  •  BUILD  •  INNOVATE",
        "Helvetica-Bold",
        9.4,
        WHITE,
        tracking=1.15,
    )

    # Small QR code centered in the footer for instant verification.
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=1,
    )
    qr.add_data(certificate.verification_url())
    qr.make(fit=True)
    image = qr.make_image(fill_color="#0A1735", back_color="#FFFFFF")
    qr_buffer = io.BytesIO()
    image.save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    qr_size = 9.6 * mm
    pad = 0.9 * mm
    qr_x = width / 2 - qr_size / 2
    qr_y = 8.6 * mm
    pdf.saveState()
    pdf.setFillColor(WHITE)
    pdf.roundRect(qr_x - pad, qr_y - pad, qr_size + 2 * pad, qr_size + 2 * pad, 1.0 * mm, fill=1, stroke=0)
    pdf.drawImage(
        ImageReader(qr_buffer),
        qr_x,
        qr_y,
        width=qr_size,
        height=qr_size,
        preserveAspectRatio=True,
        mask="auto",
    )
    pdf.restoreState()


def _draw_rich_body(
    pdf: canvas.Canvas,
    text: str,
    center_x: float,
    top_baseline: float,
    max_width: float,
    url: str = "coding.virusdev.uz",
) -> None:
    """Wrap and center the body copy, keeping the URL in a bold run."""
    use_builtin = _can_use_builtin(text)
    regular_font = "Times-Roman" if use_builtin else _fallback_font("regular")
    bold_font = "Times-Bold" if use_builtin else _fallback_font("bold")

    words = text.split()
    tokens = [(word, bold_font if url in word else regular_font) for word in words]

    def _layout(font_size: float) -> list[list[tuple[str, str, float]]]:
        space_width = stringWidth(" ", regular_font, font_size)
        lines: list[list[tuple[str, str, float]]] = []
        current: list[tuple[str, str, float]] = []
        current_width = 0.0
        for word, font in tokens:
            word_width = stringWidth(word, font, font_size)
            extra = word_width if not current else space_width + word_width
            if current and current_width + extra > max_width:
                lines.append(current)
                current = [(word, font, word_width)]
                current_width = word_width
            else:
                current.append((word, font, word_width))
                current_width += extra
        if current:
            lines.append(current)
        return lines

    font_size = 13.0
    lines = _layout(font_size)
    while len(lines) > 4 and font_size > 9.5:
        font_size -= 0.5
        lines = _layout(font_size)

    line_height = 6.6 * mm
    space_width = stringWidth(" ", regular_font, font_size)
    for line_index, line in enumerate(lines[:4]):
        total_width = sum(width for _, _, width in line) + space_width * max(0, len(line) - 1)
        x = center_x - total_width / 2
        y = top_baseline - line_index * line_height
        for word_index, (word, font, word_width) in enumerate(line):
            pdf.setFont(font, font_size)
            pdf.setFillColor(NAVY if font == bold_font else NAVY_SOFT)
            pdf.drawString(x, y, word)
            x += word_width + space_width


def build_certificate_pdf(certificate: Certificate, username: str, course_title: str) -> bytes:
    """Render the white/gold Virus Web Developer certificate PDF."""
    _register_fonts()
    buffer = io.BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(buffer, pagesize=landscape(A4))
    pdf.setTitle(f"Virus-Coding Certificate — {certificate.certificate_code}")
    pdf.setAuthor("Virus-Coding")
    pdf.setSubject(course_title)

    _draw_background(pdf, width, height)
    _draw_footer_bar(pdf, width)
    _draw_gold_frame(pdf, width, height)
    _draw_corner_brackets(pdf, width, height)
    _draw_brand(pdf, width, height)
    _draw_gold_seal(pdf, width - 34 * mm, height - 33 * mm, 21 * mm)

    # Certificate title.
    pdf.setFillColor(NAVY)
    display_font = _display_font()
    title_text = "Certificate"
    title_size = _fit_font_size(title_text, display_font, width * 0.52, 84, 58)
    pdf.setFont(display_font, title_size)
    pdf.drawCentredString(width / 2, height - 80 * mm, title_text)

    # "of Achievement" with flanking gold lines.
    achievement_y = height - 91.5 * mm
    pdf.setFillColor(GOLD)
    pdf.setFont(display_font, 28)
    pdf.drawCentredString(width / 2, achievement_y, "of Achievement")
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.65 * mm)
    line_y = achievement_y + 3.0 * mm
    pdf.line(width / 2 - 90 * mm, line_y, width / 2 - 40 * mm, line_y)
    pdf.line(width / 2 + 40 * mm, line_y, width / 2 + 90 * mm, line_y)

    _tracked_centered(
        pdf,
        width / 2,
        height - 101 * mm,
        "THIS CERTIFICATE IS PROUDLY PRESENTED TO",
        "Helvetica-Bold",
        10.2,
        NAVY,
        tracking=1.45,
    )

    # Holder name in a large calligraphy script, fitted to the page.
    raw_holder = " ".join((username or certificate.username or "Student").split())[:90]
    if not raw_holder:
        raw_holder = "Student"
    script_font = _script_font()
    max_name_width = width * 0.69
    name_size = _fit_font_size(raw_holder, script_font, max_name_width, 54, 28)
    holder = _truncate_to_width(raw_holder, script_font, name_size, max_name_width)
    pdf.setFillColor(NAVY)
    pdf.setFont(script_font, name_size)
    pdf.drawCentredString(width / 2, height - 122.5 * mm, holder)
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.6 * mm)
    pdf.line(width * 0.145, height - 128 * mm, width * 0.855, height - 128 * mm)

    # Body text with the course title and platform URL.
    body = (
        f"For successfully completing the “{course_title}” course and demonstrating "
        "proficiency in web development, coding skills and contribution to the tech "
        "community at coding.virusdev.uz"
    )
    _draw_rich_body(pdf, body, width / 2, height - 134.5 * mm, width * 0.52)

    # Date of issue on the left, with gold connectors to the center seal.
    date_center_x = width * 0.235
    date_y = height - 164 * mm
    detail_line_y = height - 168.5 * mm
    date_text = _format_certificate_date(certificate.issued_at)
    pdf.setFillColor(NAVY)
    pdf.setFont(display_font, 17)
    pdf.drawCentredString(date_center_x, date_y, date_text)
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.45 * mm)
    pdf.line(width * 0.140, detail_line_y, width * 0.345, detail_line_y)
    pdf.line(width * 0.365, detail_line_y, width / 2 - 14.5 * mm, detail_line_y)
    pdf.line(width / 2 + 14.5 * mm, detail_line_y, width * 0.635, detail_line_y)
    _tracked_centered(
        pdf,
        date_center_x,
        height - 173.5 * mm,
        "DATE OF ISSUE",
        "Helvetica-Bold",
        8.2,
        NAVY,
        tracking=1.35,
    )

    # Signature on the right.
    signature_center_x = width * 0.77
    pdf.setFillColor(NAVY)
    pdf.setFont(script_font, 38)
    pdf.drawCentredString(signature_center_x, date_y, "Virus")
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(0.45 * mm)
    pdf.line(width * 0.675, detail_line_y, width * 0.865, detail_line_y)
    _tracked_centered(
        pdf,
        signature_center_x,
        height - 173.5 * mm,
        "FOUNDER & CEO",
        "Helvetica-Bold",
        8.2,
        NAVY,
        tracking=1.05,
    )
    _tracked_centered(
        pdf,
        signature_center_x,
        height - 178.5 * mm,
        "VIRUS WEB DEVELOPER",
        "Helvetica",
        7.2,
        MUTED,
        tracking=0.85,
    )

    # Center verification seal (drawn over the connector line).
    _draw_gold_seal(pdf, width / 2, detail_line_y, 10.5 * mm, small=True)

    _draw_footer(pdf, width, certificate)

    pdf.showPage()
    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()


def issue_certificate(user, course: Course) -> Certificate | None:
    if not Enrollment.objects.filter(user_uuid=user.uuid, course=course, is_completed=True).exists():
        return None
    existing = Certificate.objects.filter(user_uuid=user.uuid, course=course).first()
    if existing:
        return existing
    holder_name = " ".join((getattr(user, "display_name", "") or user.username or "").split())[:150]
    certificate = Certificate(
        certificate_code=_new_certificate_code(),
        user_uuid=user.uuid,
        username=holder_name,
        course=course,
        course_title=course.title,
        issued_at=timezone.now(),
    )
    try:
        certificate.save(force_insert=True)
    except IntegrityError:
        return Certificate.objects.filter(user_uuid=user.uuid, course=course).first()
    try:
        pdf_bytes = build_certificate_pdf(certificate, holder_name, course.title)
        certificate.pdf_file.save(
            f"{certificate.certificate_code}.pdf",
            ContentFile(pdf_bytes),
            save=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Certificate PDF generation failed: %s", type(exc).__name__)
    try:
        from apps.notifications.services import create_notification

        create_notification(
            user.uuid,
            "certificate",
            "Sertifikat tayyor",
            f"{course.title} kursi sertifikati olingan.",
            "/certificates/",
            {"certificate": str(certificate.certificate_id)},
        )
    except Exception:  # noqa: BLE001
        pass
    try:
        from apps.dashboard.cache import invalidate_dashboard_cache

        invalidate_dashboard_cache(user.uuid)
    except Exception:  # noqa: BLE001
        pass
    return certificate


def verify_certificate(certificate_id, request=None) -> Certificate | None:
    certificate = Certificate.objects.select_related("course").filter(certificate_id=certificate_id).first()
    if not certificate:
        return None
    Certificate.objects.filter(pk=certificate.pk).update(verification_count=certificate.verification_count + 1)
    if request is not None:
        from .models import CertificateVerificationLog

        CertificateVerificationLog.objects.create(
            certificate=certificate,
            ip_address=request.META.get("REMOTE_ADDR"),
            user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:300],
        )
    return certificate
