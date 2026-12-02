"""Employee / User edit: saved details must come back pre-filled and must not be lost."""

from django.contrib.auth import get_user_model
from django.core.cache import caches
from django.test import TestCase
from rest_framework.test import APIClient

from users.models import Staff
from users.token_auth import issue_token

User = get_user_model()


class ProfileRoundTripTests(TestCase):
    def setUp(self):
        caches["login_guard"].clear()
        self.admin = User(username="boss", role="ADMIN", is_active=True, is_superuser=True, is_staff=True)
        self.admin.set_password("Adm1n-pass-123")
        self.admin.save()
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {issue_token(self.admin).key}")

    def _employee_with_login(self, **staff_fields):
        user = User(username="emp.one", role="STAFF", location="", is_active=True)
        user.set_password("Old-pass-12345")
        user.save()
        staff = Staff.objects.create(full_name="Emp One", user=user, **staff_fields)
        return staff, user

    def test_emergency_contact_name_and_phone_saved_separately_on_create(self):
        r = self.client.post(
            "/api/staff/",
            {
                "full_name": "New Person",
                "emergency_contact_name": "Salma Khan",
                "emergency_contact_phone": "03001112233",
                "emergency_contact_relationship": "Wife",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.content)
        staff = Staff.objects.get(full_name="New Person")
        self.assertEqual(staff.emergency_contact_name, "Salma Khan")
        self.assertEqual(staff.emergency_contact_phone, "03001112233")
        detail = self.client.get(f"/api/staff/{staff.pk}/").json()
        self.assertEqual(detail["emergency_contact_name"], "Salma Khan")

    def test_cnic_can_be_added_and_changed_on_employee_edit(self):
        staff, user = self._employee_with_login()
        r = self.client.patch(f"/api/staff/{staff.pk}/", {"cnic": "17301-1234567-1"}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        staff.refresh_from_db()
        user.refresh_from_db()
        self.assertEqual(staff.cnic, "1730112345671")
        self.assertEqual(user.cnic, "1730112345671")  # login follows the employee

    def test_changed_cnic_shows_everywhere_not_the_old_one(self):
        # Created through Add Staff, so national_id holds the CNIC as first typed.
        staff, _ = self._employee_with_login(cnic="1111111111111", national_id="11111-1111111-1")
        r = self.client.patch(f"/api/staff/{staff.pk}/", {"cnic": "17301-1234567-1"}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        staff.refresh_from_db()
        self.assertEqual(staff.cnic, "1730112345671")
        self.assertEqual(staff.national_id, "17301-1234567-1")
        detail = self.client.get(f"/api/staff/{staff.pk}/").json()
        self.assertEqual(detail["cnic"], "1730112345671")
        self.assertEqual(detail["national_id"], "17301-1234567-1")
        rows = self.client.get("/api/staff/", {"search": "1730112345671"}).json()
        rows = rows.get("results", rows) if isinstance(rows, dict) else rows
        self.assertEqual([(x["cnic"], x["national_id"]) for x in rows], [("1730112345671", "17301-1234567-1")])

    def test_cleared_cnic_clears_national_id(self):
        staff, _ = self._employee_with_login(cnic="1111111111111", national_id="11111-1111111-1")
        r = self.client.patch(f"/api/staff/{staff.pk}/", {"cnic": ""}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        staff.refresh_from_db()
        self.assertIsNone(staff.cnic)
        self.assertIsNone(staff.national_id)

    def test_user_edit_cnic_updates_employee_national_id(self):
        staff, user = self._employee_with_login(cnic="1111111111111", national_id="11111-1111111-1")
        r = self.client.patch(f"/api/users/{user.pk}/", {"cnic": "17301-7654321-9"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        staff.refresh_from_db()
        self.assertEqual(staff.cnic, "1730176543219")
        self.assertEqual(staff.national_id, "17301-7654321-9")

    def test_duplicate_cnic_rejected_on_edit(self):
        Staff.objects.create(full_name="Other", cnic="1730112345671")
        staff, _ = self._employee_with_login()
        r = self.client.patch(f"/api/staff/{staff.pk}/", {"cnic": "1730112345671"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_location_picked_on_employee_edit_saved_on_login(self):
        staff, user = self._employee_with_login()
        r = self.client.patch(f"/api/staff/{staff.pk}/", {"location": "PESHAWAR"}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        user.refresh_from_db()
        self.assertEqual(user.location, "PESHAWAR")
        detail = self.client.get(f"/api/staff/{staff.pk}/").json()
        self.assertEqual(detail["user_details"]["location"], "PESHAWAR")

    def test_user_form_prefills_blank_login_fields_from_employee(self):
        staff, user = self._employee_with_login(
            cnic="1730112345671", phone_primary="03009998877", designation="Inspector",
            branch_location="PESHAWAR",
        )
        data = self.client.get(f"/api/users/{user.pk}/").json()
        self.assertEqual(data["cnic"], "1730112345671")
        self.assertEqual(data["cell_no"], "03009998877")
        self.assertEqual(data["designation"], "Inspector")
        self.assertEqual(data["location"], "PESHAWAR")

    def test_user_edit_updates_linked_employee(self):
        staff, user = self._employee_with_login(cnic="1730112345671")
        r = self.client.patch(
            f"/api/users/{user.pk}/",
            {"cnic": "17301-7654321-9", "full_name": "Emp Renamed", "location": "PESHAWAR"},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.content)
        staff.refresh_from_db()
        self.assertEqual(staff.cnic, "1730176543219")
        self.assertEqual(staff.full_name, "Emp Renamed")

    def test_link_user_fills_blank_login_fields(self):
        staff = Staff.objects.create(full_name="Linked Emp", cnic="1730111111111", branch_location="PESHAWAR")
        user = User(username="linked.emp", role="STAFF", location="", is_active=True)
        user.set_password("Some-pass-12345")
        user.save()
        r = self.client.post(f"/api/staff/{staff.pk}/link_user/", {"user_id": user.pk}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        user.refresh_from_db()
        self.assertEqual(user.cnic, "1730111111111")
        self.assertEqual(user.full_name, "Linked Emp")
        self.assertEqual(user.location, "PESHAWAR")
