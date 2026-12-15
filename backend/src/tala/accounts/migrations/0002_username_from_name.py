from django.db import migrations, models
from django.utils.text import slugify


def username_from_name(apps, schema_editor):
    """Hospitals now sign in with their name, so IDs typed by hand are replaced by the one made from it."""
    Hospital = apps.get_model("accounts", "Hospital")
    for hospital in Hospital.objects.order_by("id"):
        username = slugify(hospital.name)
        if username and not Hospital.objects.filter(username=username).exists():
            hospital.username = username
            hospital.save(update_fields=["username"])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [
        migrations.AlterField("hospital", "username", models.SlugField("identifiant", max_length=200, unique=True)),
        migrations.RunPython(username_from_name, migrations.RunPython.noop),
    ]
