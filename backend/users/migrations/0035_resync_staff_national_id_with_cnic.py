"""Employee Edit saved a new CNIC into `cnic` but left the old one in `national_id`, and the
APIs return `national_id` first, so the old CNIC kept showing. Copy the current CNIC over
any national_id that no longer matches it."""

from django.db import migrations


def _digits(value):
    return "".join(c for c in str(value or "") if c.isdigit())


def resync(apps, schema_editor):
    Staff = apps.get_model("users", "Staff")
    for staff in Staff.objects.exclude(national_id__isnull=True).exclude(national_id="").only("id", "cnic", "national_id"):
        if _digits(staff.national_id) != _digits(staff.cnic):
            Staff.objects.filter(pk=staff.pk).update(national_id=staff.cnic or None)


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0034_upload_extension_validators"),
    ]

    operations = [
        migrations.RunPython(resync, migrations.RunPython.noop),
    ]
