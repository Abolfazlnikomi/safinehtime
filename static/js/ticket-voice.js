(() => {
  const box = document.querySelector('.voice-box');
  const form = box.closest('form');
  const {attachment, content} = form.elements;
  const button = box.querySelector('.voice-toggle');
  const cancel = box.querySelector('.voice-cancel');
  const preview = box.querySelector('audio');
  const status = box.querySelector('small');
  const label = button.querySelector('span');
  let recorder, timer, url, discarded;
  function clear() {
    if (url) URL.revokeObjectURL(url);
    url = null;
    preview.removeAttribute('src');
    preview.hidden = cancel.hidden = true;
    if (content.value === 'پیام صوتی') content.value = '';
    status.textContent = '';
  }
  attachment.addEventListener('change', () => {
    clear();
    const file = attachment.files[0];
    if (file && file.type.startsWith('video/') && file.size > 20 * 1024 * 1024) {
      attachment.value = '';
      status.textContent = 'حجم ویدیو بیشتر از ۲۰ مگابایت است.';
    }
  });
  form.addEventListener('reset', clear);
  function stop(discard) {
    discarded = discard;
    clearInterval(timer);
    if (recorder?.state === 'recording') recorder.stop();
    recorder?.stream.getTracks().forEach(track => track.stop());
  }
  cancel.onclick = () => {
    stop(true);
    attachment.value = '';
    attachment.dispatchEvent(new Event('change'));
  };
  window.addEventListener('pagehide', () => stop(true));
  form.addEventListener('submit', e => {
    if (recorder || button.disabled) {
      e.preventDefault();
      status.textContent = 'ابتدا ضبط را متوقف کنید.';
    }
  });
  button.onclick = async () => {
    if (recorder) return stop(false);
    button.disabled = true;
    let stream;
    try {
      if (!navigator.mediaDevices || !window.MediaRecorder) throw new Error();
      stream = await navigator.mediaDevices.getUserMedia({audio:true});
      const mimeType = ['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus'].find(t => MediaRecorder.isTypeSupported(t));
      recorder = new MediaRecorder(stream, mimeType ? {mimeType} : {});
      const chunks = [];
      discarded = false;
      recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
      recorder.onstop = () => {
        clearInterval(timer);
        stream.getTracks().forEach(track => track.stop());
        const type = recorder.mimeType.split(';')[0];
        recorder = null;
        box.classList.remove('recording');
        label.textContent = 'ضبط صدا';
        attachment.disabled = false;
        if (discarded || !chunks.length) return clear();
        const ext = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm';
        const file = new File(chunks, 'voice.' + ext, {type});
        const transfer = new DataTransfer();
        transfer.items.add(file);
        attachment.files = transfer.files;
        attachment.dispatchEvent(new Event('change'));
        if (!content.value.trim()) content.value = 'پیام صوتی';
        preview.src = url = URL.createObjectURL(file);
        preview.hidden = cancel.hidden = false;
        status.textContent = 'برای فرستادن صدا، ارسال را بزنید.';
      };
      recorder.start();
      clear();
      cancel.hidden = false;
      attachment.disabled = true;
      box.classList.add('recording');
      const start = Date.now();
      const tick = () => {
        const elapsed = Math.floor((Date.now()-start)/1000);
        label.textContent = 'توقف • ' + Math.floor(elapsed/60) + ':' + String(elapsed%60).padStart(2,'0');
      };
      tick();
      timer = setInterval(tick, 500);
    } catch {
      stream?.getTracks().forEach(track => track.stop());
      recorder = null;
      status.textContent = 'ضبط ممکن نشد. اتصال امن و اجازهٔ میکروفون را بررسی کنید.';
    } finally { button.disabled = false; }
  };
})();
