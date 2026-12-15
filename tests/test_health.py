from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase
from django.urls import reverse


class HealthTests(TestCase):
    def test_database_probe_is_public_and_not_cached(self):
        for method in (self.client.get, self.client.head):
            response = method(reverse("health"))
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response.headers["Cache-Control"])

    def test_probe_does_not_disclose_database_error(self):
        with patch("muiv.health.connection.cursor", side_effect=OperationalError("private host")):
            response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b"unavailable\n")
