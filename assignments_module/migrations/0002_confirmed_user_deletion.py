import assignments_module.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("assignments_module", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="assignment",
            name="creator",
            field=models.ForeignKey(
                on_delete=assignments_module.models.protect_unless_confirmed_user_deletion,
                related_name="created_assignments",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="submission",
            name="student",
            field=models.ForeignKey(
                on_delete=assignments_module.models.protect_unless_confirmed_user_deletion,
                related_name="assignment_submissions",
                to="auth_module.student",
            ),
        ),
    ]
