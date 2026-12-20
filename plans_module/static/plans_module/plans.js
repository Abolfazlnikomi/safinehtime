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
    if (scheduleList && scheduleData) {
        const form = scheduleData.form;
        const template = document.getElementById('schedule-template');
        const count = form.querySelector('[data-schedule-count]');
        function syncSchedules() {
            const rows = Array.from(scheduleList.children, row => ({
                date: row.querySelector('[data-row-date]').value,
                start: row.querySelector('[data-row-start]').value,
                end: row.querySelector('[data-row-end]').value
            }));
            scheduleData.value = JSON.stringify(rows);
            saveDraft();
        }
        function numberRows() {
            count.textContent = toPersianDigits(String(scheduleList.childElementCount));
            Array.from(scheduleList.children).forEach((row, index) => {
                const number = toPersianDigits(String(index + 1));
                row.querySelector('.schedule-index').textContent = number;
                row.querySelector('button').setAttribute('aria-label', 'حذف زمان ' + number);
            });
            syncSchedules();
        }
        function addScheduleRow(values) {
            const row = template.content.firstElementChild.cloneNode(true);
            const date = row.querySelector('[data-row-date]');
            date.value = values.date;
            row.querySelector('[data-row-start]').value = values.start;
            row.querySelector('[data-row-end]').value = values.end;
            date.addEventListener('jdp:change', () => {
                date.value = toPersianDigits(date.value);
                syncSchedules();
            });
            row.querySelector('button').addEventListener('click', () => {
                row.remove();
                numberRows();
            });
            scheduleList.appendChild(row);
            return row;
        }
        form.querySelector('[data-add-schedule]').addEventListener('click', () => {
            const row = addScheduleRow({date: mainDate.value, start: mainStart.value, end: mainEnd.value});
            numberRows();
            row.scrollIntoView({block: 'nearest'});
        });
        scheduleList.addEventListener('input', syncSchedules);
        scheduleList.addEventListener('change', syncSchedules);
        form.addEventListener('submit', syncSchedules);

        // Keep unfinished times on this history entry only, never across students or tabs.
        const draft = history.state?.planTimes;
        if (draft && draft.owner === form.dataset.owner && modal.dataset.hasFormErrors !== 'true'
                && performance.getEntriesByType('navigation')[0]?.type === 'reload') {
            mainDate.value = draft.date;
            mainStart.value = draft.start;
            mainEnd.value = draft.end;
            scheduleData.value = draft.rows;
            openModal();
        }
        function saveDraft() {
            const planTimes = modal.classList.contains('is-open') && scheduleList.childElementCount
                ? {owner: form.dataset.owner, date: mainDate.value, start: mainStart.value,
                   end: mainEnd.value, rows: scheduleData.value} : null;
            history.replaceState({...history.state, planTimes}, '');
        }
        [mainDate, mainStart, mainEnd].forEach(input => {
            input.addEventListener('input', saveDraft);
            input.addEventListener('jdp:change', saveDraft);
        });
        closeButtons.forEach(button => button.addEventListener('click', saveDraft));
        let saved;
        try { saved = JSON.parse(scheduleData.value || '[]'); }
        catch { saved = []; }
        if (Array.isArray(saved)) saved.filter(row => row && typeof row === 'object').forEach(addScheduleRow);
        numberRows();
    }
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
