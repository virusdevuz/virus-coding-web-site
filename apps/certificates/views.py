from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET
from django.utils.translation import gettext as _

from apps.translations.services import localize_course

from .models import Certificate
from .services import build_certificate_pdf, issue_certificate, verify_certificate
from django.core.files.base import ContentFile


@login_required
@require_GET
def certificate_list(request):
    certificates = list(Certificate.objects.filter(user_uuid=request.user.uuid).select_related("course"))
    for certificate in certificates:
        if certificate.course:
            certificate.course_title = localize_course(certificate.course, request.LANGUAGE_CODE).title
        certificate.share_url = request.build_absolute_uri(
            reverse("certificates:verify", args=[certificate.certificate_id])
        )
    return render(request, "certificates/list.html", {"certificates": certificates})


@login_required
@require_GET
def certificate_download(request, certificate_id):
    certificate = get_object_or_404(Certificate, certificate_id=certificate_id)
    if certificate.user_uuid != request.user.uuid and not request.user.is_staff:
        raise Http404
    if not certificate.is_valid:
        messages.error(request, _("Bu sertifikat bekor qilingan."))
        return redirect("certificates:list")
    if certificate.course:
        certificate.course_title = localize_course(certificate.course, request.LANGUAGE_CODE).title
    if not certificate.pdf_file:
        try:
            pdf = build_certificate_pdf(certificate, certificate.username, certificate.course_title)
            certificate.pdf_file.save(
                f"{certificate.certificate_code}.pdf", ContentFile(pdf), save=True
            )
        except Exception as exc:  # noqa: BLE001
            messages.error(request, _("PDF sertifikatni yaratib bo‘lmadi."))
            return redirect("certificates:list")
    try:
        return FileResponse(
            certificate.pdf_file.open("rb"),
            as_attachment=True,
            filename=f"Virus-Coding-{certificate.certificate_code}.pdf",
        )
    except Exception:  # noqa: BLE001
        messages.error(request, _("Sertifikat fayli topilmadi."))
        return redirect("certificates:list")


@require_GET
def verify(request, certificate_id):
    certificate = verify_certificate(certificate_id, request)
    if certificate and certificate.course:
        certificate.course_title = localize_course(certificate.course, request.LANGUAGE_CODE).title
    share_url = (
        request.build_absolute_uri(reverse("certificates:verify", args=[certificate.certificate_id]))
        if certificate
        else ""
    )
    return render(
        request,
        "certificates/verify.html",
        {
            "certificate": certificate,
            "is_valid": bool(certificate and certificate.is_valid),
            "share_url": share_url,
        },
        status=200 if certificate else 404,
    )
