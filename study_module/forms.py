from django import forms
from django.utils import timezone

from student_records.fields import ShamsiDateField


class StudyReportDateForm(forms.Form):
    date = ShamsiDateField()

    def clean_date(self):
        selected_date = self.cleaned_data["date"]
        if selected_date > timezone.localdate():
            raise forms.ValidationError("تاریخ گزارش نمی‌تواند در آینده باشد.")
        return selected_date


def duration_field(label, maximum):
    return forms.IntegerField(
        label=label, required=False, min_value=0, max_value=maximum,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "۰"}),
        error_messages={
            "invalid": "یک عدد صحیح وارد کن.",
            "min_value": "مقدار نمی‌تواند منفی باشد.",
            "max_value": f"مقدار نباید بیشتر از {maximum} باشد.",
        },
    )


class StudySessionForm(forms.Form):
    subject = forms.CharField(
        label="نام درس", max_length=80,
        widget=forms.TextInput(attrs={"placeholder": "مثلاً ریاضی"}),
        error_messages={"required": "نام درس را وارد کن.", "max_length": "نام درس حداکثر ۸۰ حرف است."},
    )
    description = forms.CharField(
        label="توضیحات (الزامی)", max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "چه مبحثی را خواندی و چه تمرینی انجام دادی؟"}),
        error_messages={"required": "توضیحات مطالعه را وارد کن."},
    )
    studied_on = ShamsiDateField(
        label="تاریخ (شمسی)", widget=forms.TextInput,
        error_messages={"required": "تاریخ مطالعه را وارد کن."},
    )
    hours = duration_field("ساعت", 24)
    minutes = duration_field("دقیقه", 59)

    def clean_subject(self):
        return " ".join(self.cleaned_data["subject"].translate(str.maketrans("يك", "یک")).split())

    def clean_studied_on(self):
        studied_on = self.cleaned_data["studied_on"]
        if studied_on > timezone.localdate():
            raise forms.ValidationError("تاریخ مطالعه نمی‌تواند در آینده باشد.")
        return studied_on

    def clean(self):
        cleaned = super().clean()
        if "hours" in cleaned and "minutes" in cleaned:
            duration = (cleaned["hours"] or 0) * 60 + (cleaned["minutes"] or 0)
            if not 1 <= duration <= 1440:
                raise forms.ValidationError("مدت مطالعه باید بین ۱ دقیقه و ۲۴ ساعت باشد.")
            cleaned["duration_minutes"] = duration
        return cleaned
