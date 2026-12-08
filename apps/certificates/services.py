from __future__ import annotations

import io
import logging
import uuid
from datetime import datetime

import qrcode
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import IntegrityError
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from apps.courses.models import Course
from apps.lessons.models import Enrollment

from .models import Certificate

logger = logging.getLogger("apps.certificates")


def _new_certificate_code() -> str:
    return f"VC-{timezone.now():%Y}-{uuid.uuid4().hex[:10].upper()}"


def _wrap_text(text: str, font: str, size: int, max_width: float) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if stringWidth(candidate, font, size) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def build_certificate_pdf(certificate: Certificate, username: str, course_title: str) -> bytes:
    buffer = io.BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(buffer, pagesize=landscape(A4))
    pdf.setTitle(f"Virus-Coding Certificate — {certificate.certificate_code}")
    pdf.setAuthor("Virus-Coding")
    pdf.setSubject(course_title)

    # Premium dark background with layered translucent circles.
    pdf.setFillColor(colors.HexColor("#050816"))
    pdf.rect(0, 0, width, height, fill=1, stroke=0)
    pdf.setFillColor(colors.HexColor("#0B1020"))
    pdf.circle(width * 0.88, height * 1.2, width * 0.42, fill=1, stroke=0)
    pdf.setFillColor(colors.HexColor("#10142D"))
    pdf.circle(width * 0.1, -height * 0.25, width * 0.36, fill=1, stroke=0)
    pdf.setStrokeColor(colors.HexColor("#8B5CF6"))
    pdf.setLineWidth(1.2)
    pdf.roundRect(18 * mm, 16 * mm, width - 36 * mm, height - 32 * mm, 8 * mm, fill=0, stroke=1)
    pdf.setStrokeColor(colors.HexColor("#22D3EE"))
    pdf.setLineWidth(0.4)
    pdf.roundRect(21 * mm, 19 * mm, width - 42 * mm, height - 38 * mm, 6 * mm, fill=0, stroke=1)

    logo_path = settings.BASE_DIR / "static" / "images" / "logo.png"
    if logo_path.exists():
        try:
            pdf.drawImage(
                str(logo_path),
                26 * mm,
                height - 58 * mm,
                width=40 * mm,
                height=27 * mm,
                preserveAspectRatio=True,
                mask="auto",
            )
        except Exception:  # noqa: BLE001
            pass
    pdf.setFillColor(colors.HexColor("#22D3EE"))
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(width - 94 * mm, height - 30 * mm, "CODE • BUILD • INNOVATE")

    pdf.setFillColor(colors.HexColor("#9CA3AF"))
    pdf.setFont("Helvetica", 11)
    pdf.drawCentredString(width / 2, height - 64 * mm, "VIRUS-CODING CERTIFICATE OF COMPLETION")

    pdf.setFillColor(colors.HexColor("#F8FAFC"))
    pdf.setFont("Helvetica-Bold", 34)
    pdf.drawCentredString(width / 2, height - 88 * mm, username[:48])

    pdf.setFillColor(colors.HexColor("#C4B5FD"))
    pdf.setFont("Helvetica", 14)
    pdf.drawCentredString(width / 2, height - 102 * mm, "quyidagi kursni muvaffaqiyatli tamomlagan")

    pdf.setFillColor(colors.HexColor("#F8FAFC"))
    pdf.setFont("Helvetica-Bold", 22)
    for idx, line in enumerate(_wrap_text(course_title, "Helvetica-Bold", 22, width - 110 * mm)):
        pdf.drawCentredString(width / 2, height - 118 * mm - idx * 10 * mm, line)

    pdf.setFillColor(colors.HexColor("#9CA3AF"))
    pdf.setFont("Helvetica", 10)
    pdf.drawCentredString(width / 2, 47 * mm, f"Berilgan sana: {certificate.issued_at:%d.%m.%Y}")
    pdf.drawCentredString(width / 2, 40 * mm, f"Sertifikat ID: {certificate.certificate_code}")

    qr = qrcode.QRCode(version=2, box_size=6, border=1)
    qr.add_data(certificate.verification_url())
    qr.make(fit=True)
    image = qr.make_image(fill_color="#050816", back_color="#F8FAFC")
    qr_buffer = io.BytesIO()
    image.save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    pdf.drawImage(
        ImageReader(qr_buffer),
        width - 53 * mm,
        29 * mm,
        width=25 * mm,
        height=25 * mm,
        preserveAspectRatio=True,
        mask="auto",
    )
    pdf.setFillColor(colors.HexColor("#9CA3AF"))
    pdf.setFont("Helvetica", 7)
    pdf.drawRightString(width - 61 * mm, 33 * mm, "Tekshirish uchun QR")
    pdf.drawRightString(width - 61 * mm, 29 * mm, "virus-coding.uz/certificates/verify")

    pdf.setFillColor(colors.HexColor("#8B5CF6"))
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(31 * mm, 36 * mm, "Virus-Coding")
    pdf.setFillColor(colors.HexColor("#9CA3AF"))
    pdf.setFont("Helvetica", 8)
    pdf.drawString(31 * mm, 31 * mm, "/architecture /engineering /innovation")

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
    certificate = Certificate(
        certificate_code=_new_certificate_code(),
        user_uuid=user.uuid,
        username=user.username,
        course=course,
        course_title=course.title,
        issued_at=timezone.now(),
    )
    try:
        certificate.save(force_insert=True)
    except IntegrityError:
        return Certificate.objects.filter(user_uuid=user.uuid, course=course).first()
    try:
        pdf_bytes = build_certificate_pdf(certificate, user.username, course.title)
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
