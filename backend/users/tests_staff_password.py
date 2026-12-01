from django.contrib.auth import get_user_model
from django.core.cache import caches
from django.test import TestCase
from rest_framework.test import APIClient

from users.models import Staff
from users.token_auth import issue_token

User = get_user_model()


class StaffSetPasswordTests(TestCase):
    """Employee Edit: a new password must actually reach the linked login."""

    def setUp(self):
        caches["login_guard"].clear()
        self.admin = User(username="boss", role="ADMIN", is_active=True, is_superuser=True, is_staff=True)
        self.admin.set_password("Adm1n-pass-123")
        self.admin.save()
        self.emp = User(username="emp.one", role="STAFF", location="PESHAWAR", is_active=True)
        self.emp.set_password("Old-pass-12345")
        self.emp.save()
        self.staff = Staff.objects.create(full_name="Emp One", user=self.emp)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {issue_token(self.admin).key}")

    def _login(self, password):
        return APIClient().post("/api/auth/login/", {"username": "emp.one", "password": password}, format="json")

    def test_new_password_works_and_old_one_stops(self):
        r = self.client.post(f"/api/staff/{self.staff.pk}/set-password/", {"password": "New-pass-98765"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._login("New-pass-98765").status_code, 200)
        self.assertEqual(self._login("Old-pass-12345").status_code, 400)

    def test_reset_lifts_lockout_from_earlier_wrong_tries(self):
        for _ in range(6):
            self._login("New-pass-98765")
        self.assertEqual(self._login("New-pass-98765").status_code, 429)
        self.client.post(f"/api/staff/{self.staff.pk}/set-password/", {"password": "New-pass-98765"}, format="json")
        self.assertEqual(self._login("New-pass-98765").status_code, 200)

    def test_weak_password_rejected(self):
        r = self.client.post(f"/api/staff/{self.staff.pk}/set-password/", {"password": "123"}, format="json")
        self.assertEqual(r.status_code, 400)
