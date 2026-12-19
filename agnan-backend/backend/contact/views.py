import json
import logging
import os
import urllib.error
import urllib.request

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)
RESEND_EMAILS_URL = "https://api.resend.com/emails"
MAX_LENGTHS = {"name": 120, "email": 254, "interest": 120, "message": 5000}


def health(request):
    if request.method != "GET":
        return JsonResponse({"detail": "Method not allowed."}, status=405)
    return JsonResponse({"status": "ok"})


def _validate_payload(payload):
    if not isinstance(payload, dict):
        return None

    values = {}
    for field, max_length in MAX_LENGTHS.items():
        value = payload.get(field)
        if not isinstance(value, str):
            return None
        value = value.strip()
        if not value or len(value) > max_length:
            return None
        values[field] = value

    try:
        validate_email(values["email"])
    except ValidationError:
        return None

    return values


def _send_email(values):
    api_key = os.getenv("RESEND_API_KEY")
    from_email = os.getenv("RESEND_FROM_EMAIL")
    if not api_key or not from_email:
        logger.error("Resend email settings are missing.")
        return False

    text = (
        f"Name: {values['name']}\n"
        f"Email: {values['email']}\n"
        f"Interested in: {values['interest']}\n\n"
        f"{values['message']}"
    )
    payload = {
        "from": from_email,
        "to": [os.getenv("CONTACT_TO_EMAIL", "contact@example.com")],
        "reply_to": values["email"],
        "subject": f"Website enquiry: {' '.join(values['interest'].split())}",
        "text": text,
    }
    request = urllib.request.Request(
        RESEND_EMAILS_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            if not 200 <= response.status < 300:
                logger.error("Resend returned unexpected HTTP status %s.", response.status)
                return False
    except urllib.error.HTTPError as error:
        logger.error("Resend rejected the contact email (HTTP %s).", error.code)
        return False
    except (urllib.error.URLError, TimeoutError) as error:
        logger.error("Unable to reach Resend: %s", error)
        return False

    return True


@csrf_exempt
@require_POST
def submit_contact(request):
    if request.content_type != "application/json":
        return JsonResponse({"detail": "Send the form as JSON."}, status=415)

    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"detail": "Invalid JSON request body."}, status=400)

    values = _validate_payload(payload)
    if values is None:
        return JsonResponse({"detail": "Please check the submitted form fields."}, status=400)

    if not _send_email(values):
        return JsonResponse(
            {"detail": "The enquiry could not be sent right now. Please try again later."},
            status=502,
        )

    return JsonResponse({"detail": "Your enquiry has been sent."}, status=201)
