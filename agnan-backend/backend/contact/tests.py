import json
import os
from unittest.mock import patch

from django.test import TestCase, override_settings

from .views import RESEND_EMAILS_URL


class ContactApiTests(TestCase):
    def test_health_endpoint(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_rejects_invalid_contact_data(self):
        response = self.client.post(
            "/api/contact/",
            data=json.dumps({"name": "A", "email": "not-an-email"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)

    def test_rejects_non_json_requests(self):
        response = self.client.post(
            "/api/contact/",
            data="name=Visitor",
            content_type="application/x-www-form-urlencoded",
        )

        self.assertEqual(response.status_code, 415)

    @override_settings(CORS_ALLOWED_ORIGINS=["https://frontend.example"])
    def test_allows_configured_frontend_origin(self):
        response = self.client.options(
            "/api/contact/",
            HTTP_ORIGIN="https://frontend.example",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        )

        self.assertEqual(response["Access-Control-Allow-Origin"], "https://frontend.example")

    @patch.dict(
        os.environ,
        {
            "RESEND_API_KEY": "test-key",
            "RESEND_FROM_EMAIL": "Agnan <test@example.com>",
        },
    )
    @patch("contact.views.urllib.request.urlopen")
    def test_sends_valid_enquiry_through_resend(self, mock_urlopen):
        mock_response = mock_urlopen.return_value.__enter__.return_value
        mock_response.status = 200
        payload = {
            "name": "Agnan visitor",
            "email": "visitor@example.com",
            "interest": "Research & R&D",
            "message": "I would like to know more.",
        }

        response = self.client.post(
            "/api/contact/",
            data=json.dumps(payload),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        request = mock_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, RESEND_EMAILS_URL)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertEqual(
            json.loads(request.data),
            {
                "from": "Agnan <test@example.com>",
                "to": ["contact@example.com"],
                "reply_to": "visitor@example.com",
                "subject": "Website enquiry: Research & R&D",
                "text": (
                    "Name: Agnan visitor\nEmail: visitor@example.com\n"
                    "Interested in: Research & R&D\n\nI would like to know more."
                ),
            },
        )

    @patch.dict(
        os.environ,
        {
            "RESEND_API_KEY": "test-key",
            "RESEND_FROM_EMAIL": "Agnan <test@example.com>",
        },
    )
    @patch("contact.views.urllib.request.urlopen", side_effect=TimeoutError)
    def test_reports_email_delivery_failure(self, _mock_urlopen):
        response = self.client.post(
            "/api/contact/",
            data=json.dumps(
                {
                    "name": "Agnan visitor",
                    "email": "visitor@example.com",
                    "interest": "Research",
                    "message": "Please contact me.",
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 502)
