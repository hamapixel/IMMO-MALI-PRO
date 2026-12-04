"""Private, tenant-scoped branding. Images are decoded and re-encoded as JPEG."""
import io
import uuid
from PIL import Image, ImageOps, UnidentifiedImageError
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from accounts.security import rate_allowed
from .models import OrganizationBrand
from .views import require_member
from .services import audit


def serialize(brand):
    return {"slogan": brand.slogan if brand else "", "logo": bool(brand and brand.logo), "banner": bool(brand and brand.banner), "version": str(brand.version) if brand else ""}


def image_bytes(file, kind):
    if not 0 < file.size <= 2 * 1024 * 1024:
        raise ValidationError("Image de 2 Mio maximum.")
    try:
        with Image.open(io.BytesIO(file.read())) as im:
            if im.format not in ("JPEG", "PNG") or im.width * im.height > 16_000_000:
                raise ValueError()
            im = ImageOps.exif_transpose(im)
            im.thumbnail((512, 512) if kind == "logo" else (1600, 800))
            rgb = Image.new("RGB", im.size, "white")
            rgba = im.convert("RGBA")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            out = io.BytesIO()
            rgb.save(out, "JPEG", quality=88)
            return out.getvalue()
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
        raise ValidationError("Image JPEG ou PNG valide requise.") from None


@never_cache
@api_view(["GET", "POST"])
def branding(request, org_id):
    org, _ = require_member(request, org_id, owner=request.method == "POST")
    if request.method == "GET":
        return Response(serialize(OrganizationBrand.objects.filter(organization=org).first()))
    if not rate_allowed(request, "org-brand", str(request.user.pk), limit=20, window=3600):
        return Response({"detail": "Trop de tentatives."}, status=429)
    slogan = request.data.get("slogan", "")
    if not isinstance(slogan, str) or len(slogan) > 120:
        raise ValidationError("Slogan de 120 caractères maximum.")
    # Accept only one file of each supported kind; never silently ignore extras.
    if any(key not in ("logo", "banner") or len(files) != 1 for key, files in request.FILES.lists()):
        raise ValidationError("Sélectionnez au maximum un logo et une bannière.")
    updates = {"slogan": slogan.strip(), "version": uuid.uuid4()}
    for key in ("logo", "banner"):
        file = request.FILES.get(key)
        if file:
            updates[key] = image_bytes(file, key)
        elif request.data.get("remove_" + key) == "true":
            updates[key] = b""
    with transaction.atomic():
        org, _ = require_member(request, org_id, owner=True, lock=True)
        brand, _ = OrganizationBrand.objects.update_or_create(organization=org, defaults=updates)
        audit(org, request.user, "profile.updated", org.pk, {"fields": sorted(k for k in updates if k != "version")})
    return Response(serialize(brand))


@never_cache
@api_view(["GET"])
def brand_image(request, org_id, kind):
    org, _ = require_member(request, org_id)
    if kind not in ("logo", "banner"):
        raise NotFound()
    brand = OrganizationBrand.objects.filter(organization=org).first()
    raw = getattr(brand, kind) if brand else None
    if not raw:
        raise NotFound()
    response = HttpResponse(bytes(raw), content_type="image/jpeg")
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response
