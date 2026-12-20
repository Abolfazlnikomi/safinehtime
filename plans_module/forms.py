import json
import re

from django import forms
import jdatetime

from auth_module.models import Student, UserRole
from users_module.models import Subject

from .models import MINUTES_PER_DAY, ActivityType, PlanEntry


FIELD_CLASS = (
    "w-full rounded-2xl border border-white/70 bg-white/70 px-4 py-3 text-sm text-slate-700 "
    "shadow-sm outline-none backdrop-blur-xl transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
)
PERSIAN_TO_ENGLISH = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def jalali_date_string(value):
    if not value:
        return ""
    converted = jdatetime.date.fromgregorian(date=value)
    return converted.strftime("%Y/%m/%d").translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


class ClockField(forms.CharField):
    def __init__(self, *, allow_midnight_end=False, **kwargs):
        self.allow_midnight_end = allow_midnight_end
        super().__init__(widget=forms.TextInput(attrs={
            "class": FIELD_CLASS, "dir": "ltr", "placeholder": "08:30",
        }), **kwargs)

    def to_python(self, value):
        value = super().to_python(value).translate(PERSIAN_TO_ENGLISH)
        if not value:
            return None
        if re.fullmatch(r"(?:[01]?[0-9]|2[0-3]):[0-5][0-9]", value):
            hours, minutes = map(int, value.split(":"))
            return hours * 60 + minutes
        if self.allow_midnight_end and value == "24:00":
            return MINUTES_PER_DAY
        raise forms.ValidationError("ساعت و دقیقه را مانند ۰۸:۳۰ وارد کنید.")


class PlanEntryForm(forms.Form):
    schedule_rows = forms.CharField(required=False, widget=forms.HiddenInput())
    activity_type = forms.ChoiceField(
        label="نوع برنامه", choices=ActivityType.choices, widget=forms.Select(attrs={"class": FIELD_CLASS})
    )
    subject = forms.ModelChoiceField(
        label="درس",
        queryset=Subject.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": FIELD_CLASS, "data-plan-subject": ""}),
    )
    title = forms.CharField(
        label="عنوان دلخواه",
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={"class": FIELD_CLASS, "placeholder": "مثلاً تمرین زبان یا جلسه آموزشی"}),
    )
    scheduled_date = forms.CharField(
        label="تاریخ اجرای برنامه",
        widget=forms.TextInput(
            attrs={
                "class": FIELD_CLASS,
                "data-jdp": "",
                "autocomplete": "off",
                "placeholder": "مثلاً ۱۴۰۵/۰۶/۲۸",
            }
        ),
    )
    start_minute = ClockField(label="از ساعت")
    end_minute = ClockField(label="تا ساعت", allow_midnight_end=True)
    color = forms.ChoiceField(
        label="رنگ کارت", choices=PlanEntry.Color.choices, widget=forms.Select(attrs={"class": FIELD_CLASS})
    )
    notes = forms.CharField(
        label="یادداشت",
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={"class": FIELD_CLASS, "rows": 3, "placeholder": "هدف، تعداد تست یا توضیح کوتاه..."}),
    )

    def __init__(self, *args, actor=None, subjects=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fields["subject"].queryset = subjects if subjects is not None else Subject.objects.none()

    def clean(self):
        cleaned = super().clean()
        activity_type = cleaned.get("activity_type")
        subject = cleaned.get("subject")
        if activity_type == ActivityType.SUBJECT and not subject:
            self.add_error("subject", "برای برنامه درسی، یک درس انتخاب کنید.")
        if activity_type != ActivityType.SUBJECT:
            cleaned["subject"] = None
            if not cleaned.get("title"):
                cleaned["title"] = dict(ActivityType.choices).get(activity_type, "فعالیت")
        if cleaned.get("start_minute") is not None and cleaned.get("end_minute") is not None:
            if cleaned["end_minute"] <= cleaned["start_minute"]:
                self.add_error("end_minute", "ساعت پایان باید بعد از شروع باشد.")
        raw_date = (cleaned.get("scheduled_date") or "").translate(PERSIAN_TO_ENGLISH).strip()
        try:
            jalali_date = jdatetime.datetime.strptime(raw_date, "%Y/%m/%d").date()
            cleaned["scheduled_date"] = jalali_date.togregorian()
        except (TypeError, ValueError):
            self.add_error("scheduled_date", "یک تاریخ جلالی معتبر انتخاب کنید.")
        rows = []
        if all(key in cleaned for key in ("scheduled_date", "start_minute", "end_minute")):
            rows.append({key: cleaned[key] for key in ("scheduled_date", "start_minute", "end_minute")})
        raw_rows = cleaned.get("schedule_rows")
        if raw_rows:
            try:
                payload = json.loads(raw_rows)
                if not isinstance(payload, list):
                    raise ValueError
            except (TypeError, ValueError):
                payload = []
                self.add_error(None, "اطلاعات زمان‌بندی معتبر نیست.")
            for index, row in enumerate(payload, start=1):
                try:
                    if not isinstance(row, dict):
                        raise ValueError
                    raw_row_date = str(row.get("date", "")).translate(PERSIAN_TO_ENGLISH).strip()
                    row_date = jdatetime.datetime.strptime(raw_row_date, "%Y/%m/%d").date().togregorian()
                    start = self.fields["start_minute"].clean(row.get("start"))
                    end = self.fields["end_minute"].clean(row.get("end"))
                    if end <= start:
                        raise ValueError
                    rows.append({"scheduled_date": row_date, "start_minute": start, "end_minute": end})
                except (TypeError, ValueError, forms.ValidationError):
                    self.add_error(None, f"ردیف زمان‌بندی {index} معتبر نیست.")
        cleaned["schedule_rows_parsed"] = rows
        return cleaned


class StaffPlanEntryForm(PlanEntryForm):
    target_students = forms.ModelMultipleChoiceField(
        label="دانش‌آموزان هدف",
        queryset=Student.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    apply_to_all = forms.BooleanField(label="اعمال برای همه دانش‌آموزان", required=False)

    def __init__(self, *args, students=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target_students"].queryset = Student.objects.none() if students is None else students

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("apply_to_all") and self.actor and not (
            self.actor.is_superuser or self.actor.role == UserRole.ADMIN
        ):
            self.add_error("apply_to_all", "فقط مدیر کل می‌تواند برنامه را برای همه اعمال کند.")
        if not cleaned.get("apply_to_all") and not cleaned.get("target_students"):
            self.add_error("target_students", "حداقل یک دانش‌آموز را انتخاب کنید.")
        return cleaned
