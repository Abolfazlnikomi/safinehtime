(() => {
  const thread = document.getElementById('ticket-thread');
  const form = document.getElementById('ticket-reply');
  if (!thread || !form) return;
  const notice = document.getElementById('ticket-notice');
  let polling = false, sending = false;
  async function refresh(force = false) {
    if (document.hidden || polling || thread.querySelector('details[open]')) return;
    polling = true;
    try {
      const url = new URL(location.href);
      url.searchParams.set('live', '1');
      url.searchParams.set('version', thread.dataset.version);
      const response = await fetch(url, {cache:'no-store'});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (data.closed) { location.reload(); return; }
      if (!data.html || document.hidden || thread.querySelector('details[open]')) return;
      const follow = force || thread.getBoundingClientRect().bottom < innerHeight + 60;
      const next = document.createElement('template');
      next.innerHTML = data.html;
      // Reconcile in place so a new reply doesn't interrupt playing media.
      const incoming = [...next.content.querySelectorAll('[data-message]')];
      if (!incoming.length || !thread.querySelector('[data-message]')) {
        thread.replaceChildren(next.content);
      } else {
        const ids = new Set(incoming.map(node => node.dataset.message));
        for (const old of thread.querySelectorAll('[data-message]')) {
          if (!ids.has(old.dataset.message)) old.remove();
        }
        incoming.forEach((node, index) => {
          const old = thread.children[index];
          if (old?.dataset.message !== node.dataset.message) thread.insertBefore(node, old || null);
          else if (old.dataset.revision !== node.dataset.revision) old.replaceWith(node);
        });
      }
      thread.dataset.version = data.version;
      if (follow) thread.lastElementChild?.scrollIntoView({block:'nearest',behavior:'smooth'});
      document.dispatchEvent(new Event('ticket:read'));
    } catch {
      notice.textContent = 'دریافت پیام‌ها ممکن نشد؛ دوباره تلاش می‌کنیم.';
    } finally { polling = false; }
  }
  form.addEventListener('submit', async e => {
    if (e.defaultPrevented) return;
    e.preventDefault();
    if (sending || form.querySelector('.recording,.voice-toggle:disabled')) return;
    sending = true;
    const body = new FormData(form);
    const controls = Array.from(form.elements).filter(control => !control.disabled);
    controls.forEach(control => control.disabled = true);
    notice.textContent = 'در حال ارسال…';
    try {
      const res = await fetch(form.action, {method:'POST', body, headers:{'X-Requested-With':'XMLHttpRequest'}});
      const data = await res.json();
      if (!res.ok) { notice.textContent = data.error; return; }
      form.reset();
      form.elements.attachment.dispatchEvent(new Event('change'));
      notice.textContent = data.notice;
      await refresh(true);
    } catch {
      notice.textContent = 'ارسال تأیید نشد. اتصال را بررسی کنید.';
    } finally {
      controls.forEach(control => control.disabled = false);
      sending = false;
    }
  });
  setInterval(() => refresh(), 3000);
  document.addEventListener('visibilitychange', () => refresh());
})();
