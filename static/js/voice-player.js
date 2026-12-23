(() => {
  if (customElements.get('voice-player')) return;
  const clock = seconds => Number.isFinite(seconds)
    ? Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0') : '—';
  customElements.define('voice-player', class extends HTMLElement {
    connectedCallback() {
      if (this.ready) return;
      this.ready = true;
      const audio = this.querySelector('audio');
      const play = this.querySelector('.vp-play');
      const speed = this.querySelector('.vp-speed');
      const range = this.querySelector('input');
      const time = this.querySelector('time');
      const bars = this.querySelector('.vp-bars');
      for (let i = 0; i < 52; i++) {
        const bar = document.createElement('i');
        bar.style.height = (15 + Math.abs(Math.sin(i * 1.78) * Math.cos(i * .29)) * 85) + '%';
        bars.append(bar);
      }
      const sync = () => {
        const duration = audio.duration;
        range.disabled = !Number.isFinite(duration) || !duration;
        range.value = range.disabled ? 0 : 100 * audio.currentTime / duration;
        range.setAttribute('aria-valuetext', clock(audio.currentTime) + ' از ' + clock(duration));
        const progress = Math.round(range.value * bars.children.length / 100);
        Array.from(bars.children).forEach((bar, i) => bar.classList.toggle('played', i < progress));
        time.textContent = clock(audio.currentTime) + ' / ' + clock(duration);
        const playing = !audio.paused && !audio.ended;
        play.setAttribute('aria-label', playing ? 'مکث' : 'پخش پیام صوتی');
        play.firstElementChild.className = playing ? 'fa-solid fa-pause' : 'fa-solid fa-play';
        this.classList.toggle('playing', playing);
      };
      play.onclick = async () => {
        if (!audio.paused) return audio.pause();
        try {
          await audio.play();
        } catch {
          time.textContent = 'پخش ممکن نشد';
        }
      };
      audio.onplay = () => {
        document.querySelectorAll('voice-player audio').forEach(other => {
          if (audio !== other) other.pause();
        });
        sync();
      };
      audio.onloadedmetadata = () => {
        // MediaRecorder WebM streams may omit the duration until the first seek.
        if (audio.duration === Infinity && audio.seekable.length) {
          audio.addEventListener('seeked', () => { audio.currentTime = 0; }, {once:true});
          audio.currentTime = 1e7;
        }
        sync();
      };
      for (const event of ['pause','ended','timeupdate','durationchange','emptied']) {
        audio.addEventListener(event, sync);
      }
      range.oninput = () => {
        if (!range.disabled) audio.currentTime = audio.duration * range.value / 100;
        sync();
      };
      speed.onclick = () => {
        const rates = [1, 1.25, 1.5, 2];
        audio.defaultPlaybackRate = audio.playbackRate = rates[(rates.indexOf(audio.playbackRate) + 1) % rates.length];
        speed.textContent = audio.playbackRate + '×';
      };
      sync();
    }
    disconnectedCallback() { this.querySelector('audio')?.pause(); }
  });
})();
