"""Keep an employee (Staff) and their login (User) showing the same personal details.

The two records were filled independently: a login linked to an employee, or one created
on the Users page, started with a blank CNIC / location, and an edit on one side never
reached the other. So the edit forms opened blank and the admin had to type them again.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def _digits(value) -> str:
    return "".join(c for c in str(value or "") if c.isdigit())


def staff_location_code(staff) -> str:
    from users.staff_login import infer_staff_location

    try:
        return infer_staff_location(staff) or ""
    except Exception:
        return ""


def user_values_from_staff(staff) -> dict:
    """User field -> value from the employee record (only non-empty values)."""
    pairs = {
        "full_name": staff.full_name,
        "cnic": staff.cnic,
        "cell_no": staff.phone_primary,
        "address": staff.address or staff.street_address,
        "designation": staff.designation,
        "employee_id": staff.employee_id,
    }
    return {k: str(v).strip() for k, v in pairs.items() if v and str(v).strip()}


def sync_user_from_staff(staff, *, overwrite: bool) -> list:
    """Copy employee details onto the linked login.

    overwrite=False fills only blank login fields (used when linking); overwrite=True
    makes the login match the employee (used after the employee record is edited).
    """
    from users.permissions import GLOBAL_ADMIN_ROLE

    user = getattr(staff, "user", None)
    if user is None:
        return []
    changed = []
    for field, value in user_values_from_staff(staff).items():
        current = (getattr(user, field, "") or "").strip()
        if field == "cnic" and current and _digits(current) == _digits(value):
            continue  # same CNIC, only the dashes differ
        if current == value or (current and not overwrite):
            continue
        setattr(user, field, value)
        changed.append(field)
    if not (user.location or "").strip() and user.role != GLOBAL_ADMIN_ROLE:
        code = staff_location_code(staff)
        if code:
            user.location = code
            changed.append("location")
    if changed:
        user.save(update_fields=changed)
    return changed


def sync_staff_from_user(user) -> list:
    """After a login is edited on the Users page, update the linked employee to match."""
    from users.models import Staff

    staff = Staff.objects.filter(user=user, is_deleted=False).first()
    if staff is None:
        return []
    changed = []
    full_name = (user.full_name or "").strip()
    if full_name and staff.full_name != full_name:
        staff.full_name = full_name[:150]
        changed.append("full_name")
    phone = (user.cell_no or "").strip()
    if phone and staff.phone_primary != phone:
        staff.phone_primary = phone[:20]
        changed.append("phone_primary")
    cnic = _digits(user.cnic)[:15]
    if cnic and _digits(staff.cnic) != cnic:
        if Staff.objects.filter(cnic=cnic).exclude(pk=staff.pk).exists():
            logger.warning("CNIC of user %s already belongs to another employee; not copied", user.pk)
        else:
            staff.cnic = cnic
            # national_id mirrors the CNIC and is shown ahead of it; keep them the same.
            staff.national_id = (user.cnic or "").strip()[:30] or cnic
            changed += ["cnic", "national_id"]
    if changed:
        staff.save(update_fields=changed)
    return changed


def staff_fallbacks_for_user(user) -> dict:
    """Values to show on the User form when the login field is blank but the employee has it."""
    from users.permissions import GLOBAL_ADMIN_ROLE

    try:
        staff = user.staff_profile
    except Exception:
        return {}
    if staff is None or getattr(staff, "is_deleted", False):
        return {}
    out = user_values_from_staff(staff)
    if user.role != GLOBAL_ADMIN_ROLE:
        code = staff_location_code(staff)
        if code:
            out["location"] = code
    return out
