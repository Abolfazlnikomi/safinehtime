from django.db import migrations, models
from django.db.models.functions import Mod
from django.core.validators import MaxValueValidator, MinValueValidator


def hours_to_minutes(apps, schema_editor):
    entries = apps.get_model("plans_module", "PlanEntry").objects.using(schema_editor.connection.alias)
    entries.update(start_minute=models.F("start_minute") * 60, end_minute=models.F("end_minute") * 60)


def minutes_to_hours(apps, schema_editor):
    entries = apps.get_model("plans_module", "PlanEntry").objects.using(schema_editor.connection.alias)
    incompatible = entries.alias(
        start_remainder=Mod("start_minute", 60), end_remainder=Mod("end_minute", 60),
    ).exclude(start_minute__gte=480, end_minute__gte=540, start_remainder=0, end_remainder=0)
    if incompatible.exists() or entries.filter(weekday=6).exists():
        raise ValueError("Existing entries use Friday or time ranges unsupported by the previous schema.")
    entries.update(start_minute=models.F("start_minute") / 60, end_minute=models.F("end_minute") / 60)


class Migration(migrations.Migration):
    dependencies = [
        ("plans_module", "0002_remove_planentry_plans_modul_student_f07546_idx_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint("planentry", "plan_start_hour_between_8_23"),
        migrations.RemoveConstraint("planentry", "plan_end_hour_between_9_24"),
        migrations.RemoveConstraint("planentry", "plan_end_after_start"),
        migrations.RemoveIndex("planentry", "plans_modul_student_466d4c_idx"),
        migrations.RenameField("planentry", "start_hour", "start_minute"),
        migrations.RenameField("planentry", "end_hour", "end_minute"),
        migrations.AlterField(
            "planentry", "start_minute",
            models.PositiveSmallIntegerField("دقیقهٔ شروع از ابتدای روز", validators=[MaxValueValidator(1439)]),
        ),
        migrations.AlterField(
            "planentry", "end_minute",
            models.PositiveSmallIntegerField("دقیقهٔ پایان از ابتدای روز", validators=[MinValueValidator(1), MaxValueValidator(1440)]),
        ),
        migrations.AlterField(
            "planentry", "weekday",
            models.PositiveSmallIntegerField("روز هفته", choices=[
                (0, "شنبه"), (1, "یکشنبه"), (2, "دوشنبه"), (3, "سه‌شنبه"),
                (4, "چهارشنبه"), (5, "پنجشنبه"), (6, "جمعه"),
            ]),
        ),
        migrations.AlterModelOptions("planentry", {
            "ordering": ["weekday", "start_minute", "end_minute"],
            "verbose_name": "آیتم برنامه",
            "verbose_name_plural": "آیتم‌های برنامه",
        }),
        migrations.RunPython(hours_to_minutes, minutes_to_hours),
        migrations.AddIndex("planentry", models.Index(
            fields=["student", "scheduled_date", "start_minute"], name="plans_student_date_min_idx",
        )),
        migrations.AddConstraint("planentry", models.CheckConstraint(
            condition=models.Q(start_minute__gte=0, start_minute__lt=1440),
            name="plan_start_minute_in_day",
        )),
        migrations.AddConstraint("planentry", models.CheckConstraint(
            condition=models.Q(end_minute__gte=1, end_minute__lte=1440),
            name="plan_end_minute_in_day",
        )),
        migrations.AddConstraint("planentry", models.CheckConstraint(
            condition=models.Q(end_minute__gt=models.F("start_minute")), name="plan_end_after_start",
        )),
    ]
