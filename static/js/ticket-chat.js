(() => {
  const thread = document.getElementById('ticket-thread');
  const form = document.getElementById('ticket-composer');
  if (!thread) return;
  let refreshing = false;
  const refresh = async () => {
    if (refreshing || document.hidden) return;
    refreshing = true;
    try {
      const response = await fetch(thread.dataset.url, {cache: 'no-store'});
      if (!response.ok || response.redirected) return;
      const fragment = document.createElement('template');
      fragment.innerHTML = await response.text();
      const old = new Map([...thread.querySelectorAll('[data-message-id]')].map(node => [node.dataset.messageId, node]));
      const incoming = [...fragment.content.children];
      const keys = new Set(incoming.map(node => node.dataset.messageId));
      [...thread.children].forEach(node => { if (!node.dataset.messageId || !keys.has(node.dataset.messageId)) node.remove(); });
      for (const [index, node] of incoming.entries()) {
        const existing = old.get(node.dataset.messageId);
        if (existing && existing.dataset.version !== node.dataset.version) existing.replaceWith(node);
        const desired = existing?.isConnected ? existing : node;
        if (thread.children[index] !== desired) thread.insertBefore(desired, thread.children[index] || null);
      }
    } catch (_) {
      return;
    } finally {
      refreshing = false;
    }
  };
  setInterval(refresh, 2500);
  document.addEventListener('visibilitychange', refresh);
  if (!form) return;
  const status = document.getElementById('ticket-composer-status');
  const file = form.elements.attachment;
  const record = document.getElementById('ticket-record-toggle');
  const wave = document.getElementById('ticket-recording');
  const preview = document.getElementById('ticket-voice-preview');
  const clear = document.getElementById('ticket-voice-clear');
  const submit = form.querySelector('button[type="submit"]');
  let recorder, stream, voice, previewUrl, requesting = false;
  const clearVoice = () => {
    voice = null;
    preview.pause();
    preview.removeAttribute('src');
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
    preview.hidden = clear.hidden = true;
  };
  const releaseMic = () => {
    stream?.getTracks().forEach(track => track.stop());
    stream = null;
  };
  clear.addEventListener('click', clearVoice);
  file.addEventListener('change', () => { if (file.files.length) clearVoice(); });
  if (window.MediaRecorder && navigator.mediaDevices?.getUserMedia) {
    document.getElementById('ticket-recorder').hidden = false;
    record.addEventListener('click', async () => {
      if (recorder?.state === 'recording') { recorder.stop(); return; }
      if (requesting || submit.disabled) return;
      requesting = true;
      try {
        stream = await navigator.mediaDevices.getUserMedia({audio: true});
        recorder = new MediaRecorder(stream);
        const chunks = [];
        const current = recorder;
        const timer = setTimeout(() => { if (current.state === 'recording') current.stop(); }, 180000);
        current.addEventListener('dataavailable', event => { if (event.data.size) chunks.push(event.data); });
        current.addEventListener('error', () => { status.textContent = 'ضبط ویس انجام نشد.'; releaseMic(); });
        current.addEventListener('stop', () => {
          clearTimeout(timer);
          releaseMic();
          wave.hidden = true;
          record.querySelector('span').textContent = 'ضبط ویس';
          if (!chunks.length) return;
          clearVoice();
          file.value = '';
          file.dispatchEvent(new Event('change'));
          const type = current.mimeType || chunks[0].type || 'audio/webm';
          const extension = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'weba';
          voice = new File(chunks, `voice-${Date.now()}.${extension}`, {type});
          previewUrl = URL.createObjectURL(voice);
          preview.src = previewUrl;
          preview.hidden = clear.hidden = false;
          status.textContent = 'ویس آماده ارسال است.';
        });
        current.start();
        wave.hidden = false;
        record.querySelector('span').textContent = 'پایان ضبط';
        status.textContent = 'در حال ضبط…';
      } catch (_) {
        releaseMic();
        status.textContent = 'دسترسی به میکروفون ممکن نیست.';
      } finally {
        requesting = false;
      }
    });
  }
  window.addEventListener('pagehide', releaseMic);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (requesting || recorder?.state === 'recording' || submit.disabled) return;
    const payload = new FormData(form);
    if (voice) payload.set('attachment', voice);
    if (payload.get('attachment')?.size > 30 * 1024 * 1024) {
      status.textContent = 'حجم پیوست نباید بیشتر از ۳۰ مگابایت باشد.';
      return;
    }
    submit.disabled = true;
    status.textContent = 'در حال ارسال…';
    try {
      const response = await fetch(form.action, {method: 'POST', body: payload, headers: {'X-Requested-With': 'XMLHttpRequest'}});
      const result = await response.json();
      if (!response.ok || !result.ok) { status.textContent = result.errors?.join(' ') || 'ارسال انجام نشد.'; return; }
      form.reset();
      file.dispatchEvent(new Event('change'));
      clearVoice();
      status.textContent = 'پیام ارسال شد.';
      await refresh();
    } catch (_) {
      status.textContent = 'ارسال تأیید نشد؛ اتصال را بررسی کنید.';
    } finally {
      submit.disabled = false;
    }
  });
})();
