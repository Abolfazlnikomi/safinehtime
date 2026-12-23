(() => {
    const form = document.getElementById('staff-ticket');
    const picker = document.getElementById('picker');
    const status = document.getElementById('picker-status');
    const submit = form.querySelector('.ticket-submit');
    const fields = form.elements;
    const selected = () => form.querySelector('[name=recipient]:checked');
    let controller, timer;
    function preview() {
        const topic = form.querySelector('[name=ticket_type]:checked');
        const lesson = topic?.value === 'LESSON';
        const custom = topic?.value === 'CUSTOM';
        document.getElementById('custom-topic-box').hidden = !custom;
        fields.custom_topic.disabled = !custom;
        fields.custom_topic.required = custom;
        document.getElementById('subject-box').hidden = !lesson;
        fields.subject.disabled = !lesson;
        fields.subject.required = lesson;
        document.getElementById('topic-preview').textContent =
            ((custom && fields.custom_topic.value.trim()) || topic?.closest('label').querySelector('strong').textContent || 'انتخاب نشده') +
            (lesson && fields.subject.value ? ' · ' + fields.subject.value : '');
        document.getElementById('target-preview').textContent = selected()?.dataset.label || 'انتخاب نشده';
    }
    function refresh(page = 1, delay = 0) {
        clearTimeout(timer);
        controller?.abort();
        controller = new AbortController();
        const {signal} = controller;
        const url = new URL(form.action);
        url.searchParams.set('picker', '1');
        url.searchParams.set('page', page);
        for (const key of ['ticket_type', 'subject', 'school', 'grade', 'field', 'q']) {
            if (fields[key].value && !fields[key].disabled) url.searchParams.set(key, fields[key].value);
        }
        if (selected() && selected().value !== 'all') url.searchParams.set('student', selected().value);
        status.textContent = 'در حال جست‌وجو…';
        submit.disabled = true;
        picker.setAttribute('aria-busy', 'true');
        picker.querySelectorAll('[name=recipient]').forEach(input => input.disabled = true);
        timer = setTimeout(async () => {
            try {
                const response = await fetch(url, {signal, cache: 'no-store'});
                const html = await response.text();
                if (signal.aborted) return;
                if (!response.ok || response.redirected || !html.includes('student-filters')) throw new Error();
                const focus = picker.contains(document.activeElement) ? document.activeElement.id : '';
                picker.innerHTML = html;
                if (focus) document.getElementById(focus)?.focus({preventScroll:true});
                if (page > 1) picker.querySelector('.student-toolbar').scrollIntoView({block:'nearest'});
                status.textContent = '';
                submit.disabled = false;
                preview();
            } catch {
                if (!signal.aborted) status.textContent = 'دریافت فهرست ممکن نشد. فیلتر را تغییر دهید یا دوباره جست‌وجو کنید.';
            } finally {
                if (!signal.aborted) picker.removeAttribute('aria-busy');
            }
        }, delay);
    }
    form.addEventListener('change', event => {
        const key = event.target.name;
        preview();
        if (!['ticket_type','subject','school','grade','field'].includes(key)) return;
        if (['ticket_type','subject'].includes(key)) fields.school.value = '';
        if (key !== 'field' && key !== 'grade') fields.grade.value = '';
        if (key !== 'field') fields.field.value = '';
        refresh();
    });
    fields.custom_topic.addEventListener('input', preview);
    fields.q.addEventListener('input', () => refresh(1, 280));
    fields.q.addEventListener('keydown', e => {
        if (e.key === 'Enter') { e.preventDefault(); refresh(); }
    });
    picker.addEventListener('click', e => {
        const button = e.target.closest('button');
        if (!button) return;
        if (button.hasAttribute('data-reset')) {
            for (const key of ['q','school','grade','field']) fields[key].value = '';
            fields.q.focus();
            refresh();
        } else if (button.dataset.page) refresh(button.dataset.page);
    });
    form.addEventListener('submit', event => {
        const target = selected();
        if (submit.disabled || !target || (target.value === 'all' &&
            !confirm('تیکت برای ' + target.dataset.label + ' ارسال شود؟'))) {
            event.preventDefault();
            if (!target) status.textContent = 'لطفاً یک گیرنده انتخاب کنید.';
        }
    });
    preview();
})();
