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
    document.addEventListener('keydown', event => event.key === 'Escape' && closeModal());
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
    const scheduleList = document.querySelector('[data-schedule-list]');
    const scheduleData = document.querySelector('[name="schedule_rows"]');
    const mainDate = document.querySelector('[name="scheduled_date"]');
    const mainStart = document.querySelector('[name="start_minute"]');
    const mainEnd = document.querySelector('[name="end_minute"]');
    function syncSchedules() {
        if (!scheduleData || !scheduleList) return;
        scheduleData.value = JSON.stringify(Array.from(scheduleList.querySelectorAll('[data-schedule-row]')).map(row => ({date: row.querySelector('[data-row-date]').value, start: row.querySelector('[data-row-start]').value, end: row.querySelector('[data-row-end]').value})));
    }
    function addScheduleRow(values = {}) {
        if (!scheduleList) return;
        const row = document.createElement('div');
        row.dataset.scheduleRow = '';
        row.className = 'grid grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)_minmax(0,1fr)_36px] gap-2';
        row.innerHTML = '<input data-row-date data-jdp required dir="ltr" autocomplete="off" aria-label="تاریخ برنامه" placeholder="۱۴۰۵/۰۷/۰۱" class="min-w-0 rounded-xl border border-indigo-100 bg-white px-2 py-2 text-sm"><input data-row-start required dir="ltr" aria-label="ساعت شروع" placeholder="08:30" class="min-w-0 rounded-xl border border-indigo-100 bg-white px-2 text-sm"><input data-row-end required dir="ltr" aria-label="ساعت پایان" placeholder="10:15" class="min-w-0 rounded-xl border border-indigo-100 bg-white px-2 text-sm"><button type="button" data-remove-schedule aria-label="حذف این زمان" class="rounded-xl bg-rose-50 text-rose-500"><i class="fa-solid fa-xmark"></i></button>';
        row.querySelector('[data-row-date]').value = values.date ?? mainDate?.value ?? '';
        row.querySelector('[data-row-start]').value = values.start ?? mainStart?.value ?? '';
        row.querySelector('[data-row-end]').value = values.end ?? mainEnd?.value ?? '';
        scheduleList.appendChild(row);
        row.querySelector('[data-remove-schedule]').addEventListener('click', () => { row.remove(); syncSchedules(); });
        row.addEventListener('change', syncSchedules);
        window.jalaliDatepicker?.startWatch({persianDigits: true, autoHide: true, hideAfterChange: true, zIndex: 1600});
        syncSchedules();
    }
    document.querySelector('[data-add-schedule]')?.addEventListener('click', () => addScheduleRow());
    document.getElementById('plan-entry-form')?.addEventListener('submit', syncSchedules);
    if (scheduleData?.value) { try { JSON.parse(scheduleData.value).forEach(addScheduleRow); } catch (error) {} }
    if (modal?.dataset.hasFormErrors === 'true') syncFromModalStudents();
    else syncFromMainStudents();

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
