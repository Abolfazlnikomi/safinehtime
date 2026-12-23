from django import forms
from ticketing_module.media import TicketMediaMixin
from django.contrib.auth import get_user_model
from django.db.models import Q

from auth_module.models import Consultant, UserRole
from users_module.models import Subject
from users_module.curriculum_access import subjects_for_user

from .models import Ticket, TicketMessage, TicketQueue, TicketStatus, TicketType


INPUT_CLASS = (
    "w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm "
    "outline-none transition focus:border-blue-500 focus:ring-4 focus:ring-blue-100"
)


class TicketCreateForm(TicketMediaMixin, forms.ModelForm):

    content = forms.CharField(
        required=False,
        label="متن پرسش",
        widget=forms.Textarea(attrs={"class": INPUT_CLASS, "rows": 7}),
    )
    attachment = forms.FileField(
        label="پیوست", required=False, widget=forms.FileInput(attrs={"class": INPUT_CLASS})
    )

    class Meta:
        model = Ticket
        fields = ["title", "ticket_type", "subject"]
        labels = {"title": "عنوان", "ticket_type": "موضوع", "subject": "درس"}
        widgets = {
            "title": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "خلاصه‌ای کوتاه از پرسشت بنویس"}),
            "ticket_type": forms.RadioSelect(),
            "subject": forms.Select(attrs={"class": INPUT_CLASS}),
        }

    def __init__(self, *args, student=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields["ticket_type"].choices = [
            (k, v) for k, v in TicketType.choices if k not in (TicketType.STUDY, TicketType.CUSTOM)
        ]
        ticket_type = (
            self.data.get(self.add_prefix("ticket_type"))
            if self.is_bound
            else self.initial.get("ticket_type", self.instance.ticket_type)
        )
        self.fields["subject"].disabled = ticket_type != TicketType.LESSON
        self.fields["subject"].empty_label = "درس مرتبط با پرسش را انتخاب کنید"
        self.fields["content"].widget.attrs["placeholder"] = "پرسشت را با جزئیات بنویس تا بهتر راهنمایی‌ات کنیم…"
        self.fields['subject'].queryset = subjects_for_user(student.user).filter(field=student.field) if student else Subject.objects.none()

    def clean(self):
        cleaned = super().clean()
        ticket_type = cleaned.get("ticket_type")
        subject = cleaned.get("subject")
        if ticket_type == TicketType.LESSON and not subject:
            self.add_error("subject", "برای پرسش درسی، درس را انتخاب کنید.")
        if ticket_type != TicketType.LESSON:
            cleaned["subject"] = None
        return cleaned


class TicketMessageForm(TicketMediaMixin, forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["content"].required = False

    class Meta:
        model = TicketMessage
        fields = ["content", "attachment"]
        labels = {"content": "متن پیام", "attachment": "پیوست"}
        widgets = {
            "content": forms.Textarea(attrs={"class": INPUT_CLASS, "rows": 5}),
            "attachment": forms.FileInput(attrs={"class": INPUT_CLASS}),
        }


class ModerationForm(forms.Form):
    decision = forms.ChoiceField(
        label="نتیجه بررسی",
        choices=(("approve", "تأیید"), ("reject", "رد")),
        widget=forms.Select(attrs={"class": INPUT_CLASS}),
    )
    note = forms.CharField(
        label="توضیح ناظر",
        required=False,
        widget=forms.Textarea(attrs={"class": INPUT_CLASS, "rows": 3}),
    )


class ReferralForm(forms.Form):
    queue = forms.ChoiceField(
        label="ارجاع به", choices=TicketQueue.choices, widget=forms.Select(attrs={"class": INPUT_CLASS})
    )
    assignee = forms.ModelChoiceField(
        label="کاربر مشخص",
        queryset=get_user_model().objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": INPUT_CLASS}),
    )
    note = forms.CharField(
        label="علت ارجاع",
        required=False,
        widget=forms.Textarea(attrs={"class": INPUT_CLASS, "rows": 3}),
    )

    def __init__(self, *args, actor=None, ticket=None, **kwargs):
        super().__init__(*args, **kwargs)
        User = get_user_model()
        moderators = Q(role=UserRole.CONTENT_MODERATOR)
        if ticket:
            allowed_genders = [User.ModerationStudentGender.BOTH]
            if ticket.student.user.gender in {"MALE", "FEMALE"}:
                allowed_genders.append(ticket.student.user.gender)
            moderators &= Q(moderation_student_gender__in=allowed_genders)
        eligible = moderators | Q(role=UserRole.ADMIN) | Q(is_superuser=True)
        if ticket:
            gender_scope = Q(
                scopes__ticket_student_gender=Consultant.TicketStudentGender.BOTH
            )
            if ticket.student.user.gender in {"MALE", "FEMALE"}:
                gender_scope |= Q(scopes__ticket_student_gender=ticket.student.user.gender)
            eligible |= Q(
                role=UserRole.PROVINCE_TRUSTEE,
                trustee_provinces__province_id=ticket.province.id,
            )
            if ticket.ticket_type == TicketType.PSYCHOLOGY:
                eligible |= gender_scope & Q(
                    role=UserRole.CONSULTANT,
                    scopes__can_answer_psychology=True,
                )
            elif ticket.ticket_type == TicketType.LESSON and ticket.subject_id:
                eligible |= gender_scope & Q(
                    role=UserRole.CONSULTANT,
                    scopes__accesses__name="ticket",
                    scopes__accesses__subject_id=ticket.subject_id,
                )
        self.fields["assignee"].queryset = User.objects.filter(
            eligible, is_active=True
        ).distinct()
        if actor and actor.role == UserRole.CONSULTANT:
            self.fields["queue"].choices = [(TicketQueue.TRUSTEE, "مسئول منطقه")]
        from dashboard_module.models import RoleAvailability
        disabled = set(RoleAvailability.objects.filter(is_active=False).exclude(role=UserRole.ADMIN).values_list("role", flat=True))
        queue_roles = {TicketQueue.CONSULTANT: UserRole.CONSULTANT, TicketQueue.TRUSTEE: UserRole.PROVINCE_TRUSTEE, TicketQueue.MODERATOR: UserRole.CONTENT_MODERATOR}
        choices = [(queue, label) for queue, label in self.fields["queue"].choices if queue_roles.get(queue) not in disabled]
        self.fields["queue"].choices = choices or [(TicketQueue.ADMIN, "مدیر سیستم")]
        self.fields["assignee"].queryset = self.fields["assignee"].queryset.exclude(role__in=disabled, is_superuser=False)

    def clean(self):
        cleaned = super().clean()
        queue = cleaned.get("queue")
        assignee = cleaned.get("assignee")
        expected_roles = {
            TicketQueue.CONSULTANT: UserRole.CONSULTANT,
            TicketQueue.TRUSTEE: UserRole.PROVINCE_TRUSTEE,
            TicketQueue.MODERATOR: UserRole.CONTENT_MODERATOR,
            TicketQueue.ADMIN: UserRole.ADMIN,
        }
        if assignee and not (
            queue == TicketQueue.ADMIN and assignee.is_superuser
        ) and assignee.role != expected_roles.get(queue):
            self.add_error("assignee", "نقش کاربر انتخاب‌شده با مقصد ارجاع سازگار نیست.")
        return cleaned


class TicketEditForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ticket_type"].choices = [
            (k, v) for k, v in TicketType.choices
            if (k != TicketType.STUDY or self.instance.ticket_type == TicketType.STUDY)
            and (k != TicketType.CUSTOM or self.instance.ticket_type == TicketType.CUSTOM)
        ]

    class Meta:
        model = Ticket
        fields = ["ticket_type", "subject", "status"]
        labels = {"ticket_type": "موضوع", "subject": "درس", "status": "وضعیت"}
        widgets = {
            "ticket_type": forms.Select(attrs={"class": INPUT_CLASS}),
            "subject": forms.Select(attrs={"class": INPUT_CLASS}),
            "status": forms.Select(attrs={"class": INPUT_CLASS}),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("ticket_type") == TicketType.LESSON and not cleaned.get("subject"):
            self.add_error("subject", "برای موضوع درسی، انتخاب درس الزامی است.")
        if cleaned.get("ticket_type") != TicketType.LESSON:
            cleaned["subject"] = None
        return cleaned


class StaffTicketForm(TicketMediaMixin, forms.Form):
    custom_topic = forms.CharField(required=False, max_length=100, label="موضوع دلخواه")
    attachment = forms.FileField(required=False, label="فایل پیوست")
    ticket_type = forms.ChoiceField(
        choices=[(k, v) for k, v in TicketType.choices if k != TicketType.STUDY],
        widget=forms.RadioSelect, label="موضوع",
    )
    subject = forms.ChoiceField(required=False, label="درس")
    school = forms.ChoiceField(required=False, label="مدرسه")
    grade = forms.ChoiceField(required=False, label="پایه")
    field = forms.ChoiceField(required=False, label="رشته")
    q = forms.CharField(required=False, max_length=100, label="جست‌وجو", widget=forms.SearchInput(
        attrs={"placeholder": "نام، نام خانوادگی، نام کاربری یا شماره موبایل", "autocomplete": "off"}))
    recipient = forms.CharField(label="گیرنده", max_length=20, error_messages={"required": "گیرنده را انتخاب کنید."})
    title = forms.CharField(label="عنوان", max_length=255, widget=forms.TextInput(
        attrs={"placeholder": "عنوان کوتاه و روشن برای تیکت"}))
    content = forms.CharField(required=False, label="پیام", widget=forms.Textarea(
        attrs={"rows": 5, "placeholder": "پیام خود را برای دانش‌آموز بنویسید…"}))

    def __init__(self, *args, actor, **kwargs):
        from auth_module.models import Student
        from users_module.models import School

        super().__init__(*args, **kwargs)
        students = Student.objects.filter(user__role=UserRole.STUDENT, user__is_active=True)
        if actor.role == UserRole.CONSULTANT and not actor.is_superuser:
            genders = set(Consultant.objects.filter(consultant=actor).values_list("ticket_student_gender", flat=True))
            if genders and "BOTH" not in genders:
                students = students.filter(user__gender__in=genders)

        subjects = Subject.objects.filter(is_active=True, field_id__in=students.values("field_id"))
        titles = subjects.order_by("title").values_list("title", flat=True).distinct()
        self.fields["subject"].choices = [("", "انتخاب درس")] + [(x, x) for x in titles]
        self.lesson = self["ticket_type"].value() == TicketType.LESSON
        self.custom = self["ticket_type"].value() == TicketType.CUSTOM
        self.fields["custom_topic"].required = self.custom
        self.fields["custom_topic"].disabled = not self.custom
        self.fields["subject"].required = self.lesson
        self.subjects = {}
        if self.lesson:
            self.subjects = dict(subjects.filter(title=self["subject"].value()).order_by("-pk")
                                 .values_list("field_id", "pk"))
            students = students.filter(field_id__in=self.subjects)

        schools = School.objects.filter(pk__in=students.values("field__grade__school_id")).order_by("name")
        self.fields["school"].choices = [("", "همه مدارس")] + [
            (str(s.pk), f"{s.name} · {s.city or s.province}") for s in schools.select_related("province")]
        school = self["school"].value()
        if school:
            students = students.filter(field__grade__school_id=school) if school.isdecimal() and len(school)<19 else students.none()
        for key, path, caption in [("grade", "field__grade__title", "همه پایه‌ها"),
                                   ("field", "field__title", "همه رشته‌ها")]:
            values = students.order_by(path).values_list(path, flat=True).distinct()
            self.fields[key].choices = [("", caption)] + [(x, x) for x in values]
            if self[key].value():
                students = students.filter(**{path: self[key].value()})

        query = (self["q"].value() or "")[:100].translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
        for term in query.split():
            students = students.filter(Q(user__first_name__icontains=term) | Q(user__last_name__icontains=term)
                                       | Q(user__username__icontains=term) | Q(user__phone_number__icontains=term))
        self.students = students.select_related("user", "field__grade__school").order_by(
            "user__last_name", "user__first_name", "pk")

    def clean_recipient(self):
        value = self.cleaned_data["recipient"]
        if value == "all":
            recipients = {}
            for student in self.students:
                recipients.setdefault(student.user_id, student)
            self.recipients = list(recipients.values())
            if self.data.get("audience") != self.audience:
                raise forms.ValidationError("فهرست گیرندگان تغییر کرده است. دوباره بررسی کنید.")
        elif value.isdecimal() and len(value) < 19:
            self.recipients = list(self.students.filter(pk=value))
        else:
            self.recipients = []
        if not self.recipients:
            raise forms.ValidationError("دانش‌آموزی با این مشخصات پیدا نشد.")
        return value

    @property
    def audience(self):
        from django.core import signing
        ids = self.students.order_by("pk").values_list("pk", flat=True)
        return signing.Signer(salt="ticket-audience").signature(",".join(map(str, ids)))
