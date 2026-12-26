from django.db import migrations


def seed_system_accesses(apps, schema_editor):
    Access = apps.get_model("users_module", "Access")
    for code in (
        "assignment",
        "student_record",
        "ticket",
        "quiz",
        "course",
        "create_question",
        "edit_question",
        "delete_question",
        "create_chapter",
        "create_subject",
    ):
        Access.objects.get_or_create(name=code, subject=None)


class Migration(migrations.Migration):
    dependencies = [("users_module", "0010_alter_access_name")]

    operations = [migrations.RunPython(seed_system_accesses, migrations.RunPython.noop)]
