import django.utils.timezone
from django.db import migrations, models

ROLES = [("administrator", "Administrateur"), ("doctor", "Médecin")]


class Migration(migrations.Migration):
    """One account per person instead of one per hospital. The existing ones keep their name and PIN, and become
    administrators: they can then create the others."""

    dependencies = [("accounts", "0002_username_from_name")]

    operations = [
        migrations.RenameModel("Hospital", "Account"),
        migrations.RenameField("session", "hospital", "account"),
        migrations.AddField("account", "role", models.CharField("rôle", max_length=20, choices=ROLES,
                                                                default="administrator")),
        migrations.AlterField("account", "role", models.CharField("rôle", max_length=20, choices=ROLES,
                                                                  default="doctor")),
        migrations.AddField("account", "failed_logins", models.PositiveSmallIntegerField(default=0)),
        migrations.AddField("account", "locked_until", models.DateTimeField(blank=True, null=True)),
        migrations.CreateModel(
            name="Event",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("action", models.CharField(max_length=20, choices=[
                    ("signed_in", "Connexion"), ("refused", "Connexion refusée"),
                    ("locked", "Compte bloqué 15 minutes"), ("signed_out", "Déconnexion"), ("analysed", "Analyse"),
                    ("created", "Compte créé"), ("pin_changed", "Code PIN changé"), ("role_changed", "Rôle changé"),
                    ("closed", "Compte fermé"), ("reopened", "Compte rouvert")])),
                ("who", models.CharField(max_length=200)),
                ("about", models.CharField(blank=True, max_length=250)),
                ("computer", models.CharField(blank=True, max_length=45)),
            ],
        ),
    ]
