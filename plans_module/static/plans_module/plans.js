document.addEventListener('DOMContentLoaded', function () {
    const viewport = document.querySelector('.week-scroll');
    const jump = document.querySelector('.week-jump');
    if (viewport && jump) {
        const columns = viewport.querySelectorAll('.weekly-plan-day');
        const updateJump = () => { jump.hidden = viewport.scrollWidth <= viewport.clientWidth; };
        updateJump();
        if (window.ResizeObserver) new ResizeObserver(updateJump).observe(viewport);
        jump.querySelectorAll('button').forEach(button => {
            button.addEventListener('click', () => {
                const column = columns[button.dataset.day];
                const offset = column.getBoundingClientRect().right - viewport.getBoundingClientRect().right;
                viewport.scrollBy({left: offset + viewport.querySelector('th').offsetWidth});
            });
        });
        const selectedDay = new URLSearchParams(location.search).get('day');
        if (!jump.hidden && /^[0-6]$/.test(selectedDay)) {
            jump.querySelectorAll('button')[Number(selectedDay)].click();
        }
    }
    const persianDigits = '۰۱۲۳۴۵۶۷۸۹';
    const englishDigits = '0123456789';
    const dateInputs = document.querySelectorAll('input[data-jdp]');
    const toEnglishDigits = value => value.replace(/[۰-۹]/g, digit => englishDigits[persianDigits.indexOf(digit)]);
    const toPersianDigits = value => value.replace(/\d/g, digit => persianDigits[Number(digit)]);

    document.addEventListener('focusin', function (event) {
        if (event.target.matches?.('input[data-jdp]')) {
            event.target.value = toEnglishDigits(event.target.value);
        }
    }, true);

    dateInputs.forEach(input => {
        input.addEventListener('jdp:change', function () {
            input.value = toPersianDigits(input.value);
        });
    });

    if (window.jalaliDatepicker) {
        window.jalaliDatepicker.startWatch({
            persianDigits: true,
            autoHide: true,
            hideAfterChange: true,
            zIndex: 1500
        });
    }
    const modal = document.getElementById('plan-modal');
    const openButtons = document.querySelectorAll('[data-open-plan-modal]');
    const closeButtons = document.querySelectorAll('[data-close-plan-modal]');
    let modalOpener = null;

    function openModal(event) {
        if (!modal) return;
        modalOpener = event?.currentTarget ?? null;
        modal.classList.add('is-open');
        modal.setAttribute('aria-hidden', 'false');
        document.body.classList.add('overflow-hidden');
        modal.querySelector('#plan-modal-title')?.focus({preventScroll: true});
    }

    function closeModal() {
        if (!modal?.classList.contains('is-open')) return;
        if (modal.dataset.planReturn) {
            window.location.assign(modal.dataset.planReturn);
            return;
        }
        modal.classList.remove('is-open');
        modal.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('overflow-hidden');
        modalOpener?.focus();
    }

    openButtons.forEach(button => button.addEventListener('click', openModal));
    closeButtons.forEach(button => button.addEventListener('click', closeModal));
    document.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || event.defaultPrevented || !modal?.classList.contains('is-open')) return;
        if (modal.querySelector('[data-schedule-row]') && !confirm('فرم برنامه با زمان‌های ثبت‌نشده بسته شود؟')) return;
        closeModal();
    });
    if (modal?.classList.contains('is-open')) openModal();

    const activitySelect = document.querySelector('[name="activity_type"]');
    const subjectField = document.querySelector('[data-subject-field]');
    function syncSubjectField() {
        if (!activitySelect || !subjectField) return;
        const isSubject = activitySelect.value === 'SUBJECT';
        subjectField.classList.toggle('is-hidden', !isSubject);
        const select = subjectField.querySelector('select');
        if (select) select.disabled = !isSubject;
    }
    activitySelect?.addEventListener('change', syncSubjectField);
    syncSubjectField();

    const mainStudentInputs = Array.from(document.querySelectorAll('[data-main-student]'));
    const modalStudentInputs = Array.from(document.querySelectorAll('.target-list [name="target_students"]'));
    const selectedCounter = document.querySelector('[data-selected-count]');
    const selectionSnapshot = document.querySelector('[data-selection-snapshot]');

    function paintStudentSelection(selected) {
        mainStudentInputs.forEach(input => {
            input.checked = selected.has(input.value);
            input.closest('.student-glass-card')?.classList.toggle('is-selected', input.checked);
        });
        if (selectedCounter) selectedCounter.textContent = selected.size.toLocaleString('fa-IR');
        if (selectionSnapshot) selectionSnapshot.value = Array.from(selected).join(',');
    }

    function syncFromMainStudents() {
        const selected = new Set(mainStudentInputs.filter(input => input.checked).map(input => input.value));
        modalStudentInputs.forEach(input => { input.checked = selected.has(input.value); });
        paintStudentSelection(selected);
    }

    function syncFromModalStudents() {
        const selected = new Set(modalStudentInputs.filter(input => input.checked).map(input => input.value));
        paintStudentSelection(selected);
    }

    document.querySelector('[data-toggle-students]')?.addEventListener('click', function () {
        const checkboxes = modalStudentInputs;
        const shouldCheck = checkboxes.some(input => !input.checked);
        checkboxes.forEach(input => { input.checked = shouldCheck; });
        this.textContent = shouldCheck ? 'لغو انتخاب همه' : 'انتخاب همه';
        syncFromModalStudents();
    });

    mainStudentInputs.forEach(input => input.addEventListener('change', syncFromMainStudents));
    modalStudentInputs.forEach(input => input.addEventListener('change', syncFromModalStudents));
    document.querySelectorAll('[data-open-plan-modal]').forEach(button => {
        button.addEventListener('click', syncFromMainStudents);
    });
    document.getElementById('plan-entry-form')?.addEventListener('submit', syncFromModalStudents);
    const scheduleList = document.querySelector('[data-plan-times]');
    const scheduleData = document.querySelector('[name="schedule_rows"]');
    const mainDate = document.querySelector('[name="scheduled_date"]');
    const mainStart = document.querySelector('[name="start_minute"]');
    const mainEnd = document.querySelector('[name="end_minute"]');
    if (scheduleList && scheduleData) {
        const form = scheduleData.form;
        const template = document.getElementById('schedule-template');
        const count = form.querySelector('[data-plan-time-count]');
        function syncSchedules() {
            const rows = Array.from(scheduleList.children, row => ({
                date: row.querySelector('[data-row-date]').value,
                start: row.querySelector('[data-row-start]').value,
                end: row.querySelector('[data-row-end]').value,
                confirmed: row.querySelector('[data-confirm-time]').ariaPressed === 'true'
            }));
            scheduleData.value = JSON.stringify(rows);
            queueDraft();
        }
        function numberRows() {
            count.textContent = toPersianDigits(String(scheduleList.childElementCount));
            Array.from(scheduleList.children).forEach((row, index) => {
                const number = toPersianDigits(String(index + 1));
                row.querySelector('.schedule-index').textContent = number;
                row.querySelector('[data-remove-schedule]').setAttribute('aria-label', 'حذف زمان ' + number);
                row.querySelector('[data-confirm-time]').setAttribute('aria-label', 'تأیید زمان ' + number);
            });
            syncSchedules();
        }
        function addScheduleRow(values) {
            const row = template.content.firstElementChild.cloneNode(true);
            const date = row.querySelector('[data-row-date]');
            date.value = values.date;
            const start = row.querySelector('[data-row-start]');
            const end = row.querySelector('[data-row-end]');
            const check = row.querySelector('[data-confirm-time]');
            start.value = values.start;
            end.value = values.end;
            function mark(confirmed) {
                check.ariaPressed = String(confirmed);
                check.title = confirmed ? 'تأیید شد؛ برای تغییر، زمان را ویرایش کن' : 'تأیید زمان';
            }
            mark(values.confirmed === true);
            function edited() {
                mark(false);
                for (const field of [date, start, end]) field.setCustomValidity('');
                syncSchedules();
            }
            row.addEventListener('input', edited);
            row.addEventListener('change', edited);
            date.addEventListener('jdp:change', () => {
                date.value = toPersianDigits(date.value);
                edited();
            });
            check.addEventListener('click', () => {
                const normalize = field => toEnglishDigits(field.value.trim()).replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d));
                const clock = /^(?:[01]?\d|2[0-3]):[0-5]\d$/;
                const from = normalize(start), to = normalize(end);
                date.setCustomValidity(/^\d{4}\/(?:0?[1-9]|1[0-2])\/(?:0?[1-9]|[12]\d|3[01])$/.test(normalize(date)) ? '' : 'تاریخ شمسی را انتخاب کن.');
                start.setCustomValidity(clock.test(from) ? '' : 'ساعت را مانند ۰۸:۳۰ وارد کن.');
                end.setCustomValidity(clock.test(to) || to === '24:00' ? '' : 'ساعت را مانند ۱۰:۱۵ وارد کن.');
                if (start.validity.valid && end.validity.valid && from.padStart(5, '0') >= to.padStart(5, '0')) {
                    end.setCustomValidity('ساعت پایان باید بعد از شروع باشد.');
                }
                if (![date, start, end].every(field => field.reportValidity())) return;
                mark(true);
                syncSchedules();
                saveDraft();
            });
            row.querySelector('[data-remove-schedule]').addEventListener('click', () => {
                row.remove();
                numberRows();
            });
            scheduleList.appendChild(row);
            return row;
        }
        form.querySelector('[data-add-schedule]').addEventListener('click', () => {
            addScheduleRow({date: mainDate.value, start: mainStart.value, end: mainEnd.value});
            numberRows();
            // Keep the add button under the pointer, even during repeated taps.
            scheduleList.scrollTop = scheduleList.scrollHeight;
        });
        form.addEventListener('submit', event => {
            syncSchedules();
            const pending = scheduleList.querySelector('[data-confirm-time][aria-pressed="false"]');
            if (pending) {
                event.preventDefault();
                pending.focus();
                pending.closest('[data-schedule-row]').scrollIntoView({block:'center'});
                alert('برای ثبت برنامه، تیک تأیید هر زمان را بزن.');
            }
        });
        form.addEventListener('keydown', event => {
            if (event.key === 'Enter' && !event.isComposing && event.target.matches('input[type=text], [data-schedule-row] input')) {
                event.preventDefault();
            }
        });

        // Keep unfinished times on this history entry only, never across students or tabs.
        const fields = ['activity_type', 'subject', 'title', 'notes', 'color', 'scheduled_date', 'start_minute', 'end_minute'];
        let timer;
        let restored = false;
        const draft = history.state?.planTimes;
        if (draft && draft.owner === form.dataset.owner && modal.dataset.hasFormErrors !== 'true'
                && performance.getEntriesByType('navigation')[0]?.type === 'reload' && draft.fields) {
            fields.forEach(name => { form.elements[name].value = draft.fields[name]; });
            modalStudentInputs.forEach(input => { input.checked = draft.students.includes(input.value); });
            if (form.elements.apply_to_all) form.elements.apply_to_all.checked = draft.all;
            syncSubjectField();
            scheduleData.value = draft.rows;
            restored = true;
            openModal();
        }
        function queueDraft() {
            clearTimeout(timer);
            timer = setTimeout(saveDraft, 200);
        }
        function saveDraft() {
            clearTimeout(timer);
            const planTimes = modal.classList.contains('is-open') && scheduleList.childElementCount
                ? {
                    owner: form.dataset.owner, rows: scheduleData.value,
                    fields: Object.fromEntries(fields.map(name => [name, form.elements[name].value])),
                    students: modalStudentInputs.filter(input => input.checked).map(input => input.value),
                    all: Boolean(form.elements.apply_to_all?.checked)
                } : null;
            try { history.replaceState({...history.state, planTimes}, ''); }
            catch { /* A browser history limit must not interrupt editing or submission. */ }
        }
        form.addEventListener('input', queueDraft);
        form.addEventListener('change', queueDraft);
        mainDate.addEventListener('jdp:change', queueDraft);
        form.querySelector('[data-toggle-students]')?.addEventListener('click', queueDraft);
        window.addEventListener('pagehide', saveDraft);
        closeButtons.forEach(button => button.addEventListener('click', saveDraft));
        let saved;
        try { saved = JSON.parse(scheduleData.value || '[]'); }
        catch { saved = []; }
        if (Array.isArray(saved)) saved.filter(row => row && typeof row === 'object').forEach(addScheduleRow);
        numberRows();
        if (restored || modal.dataset.hasFormErrors === 'true') syncFromModalStudents();
        else syncFromMainStudents();
    }

    document.querySelectorAll('[data-completion-form]').forEach(form => {
        form.addEventListener('submit', async function (event) {
            event.preventDefault();
            const button = form.querySelector('button');
            button.disabled = true;
            const feedback = form.querySelector('[role="alert"]');
            feedback.textContent = '';
            try {
                const response = await fetch(form.action, {
                    method: 'POST',
                    headers: {'X-Requested-With': 'XMLHttpRequest'},
                    body: new FormData(form)
                });
                if (!response.ok) throw new Error('Request failed');
                const data = await response.json();
                form.closest('[data-entry-id]')?.classList.toggle('is-completed', data.completed);
                button.setAttribute('aria-pressed', String(data.completed));
                const ring = document.querySelector('.progress-ring');
                if (ring) {
                    const total = viewport.querySelectorAll('[data-entry-id]').length;
                    const done = viewport.querySelectorAll('[data-entry-id].is-completed').length;
                    const percent = Math.round(100 * done / total);
                    ring.style.setProperty('--progress', percent);
                    ring.querySelector('span').textContent = toPersianDigits(percent + '٪');
                    ring.nextElementSibling.querySelector('b').textContent = toPersianDigits(done + ' از ' + total);
                }
            } catch (error) {
                feedback.textContent = 'وضعیت مشخص نیست. صفحه را تازه کن و دوباره بررسی کن.';
            } finally {
                button.disabled = false;
            }
        });
    });
});
