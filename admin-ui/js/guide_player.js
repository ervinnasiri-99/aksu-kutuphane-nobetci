/* Aksu MTAL — LUMOS Hybrid Video & Motion-Graphics Guide Player
   - Zero music, muted by default with high-contrast Turkish subtitles
   - Optional Turkish TTS voiceover (Web Speech API tr-TR)
   - Real .webm daily mandatory duty training + real-screenshot motion-graphics micro-videos
*/
(() => {
  const DAILY_CHAPTERS = [
    {
      title: "1. Canlı Salon & PC Durumları",
      start: 0.0,
      end: 14.08,
      img: "/static/assets/guides/floor.png",
      cursor: { x: 28, y: 46 },
      zoom: { scale: 1.18, ox: 30, oy: 45 },
      callout: { x: 16, y: 34, w: 26, h: 24 },
      subtitle: "Canlı Salonda yeşil kartlar aktif oturumları, mavi kartlar boş bilgisayarları gösterir. Bir PC'ye tıklayıp sağ kontrol çekmecesini açabilirsiniz.",
    },
    {
      title: "2. Bildirim Zili & İstek Onayı",
      start: 14.08,
      end: 27.5,
      img: "/static/assets/guides/notifs.png",
      cursor: { x: 78, y: 66 },
      zoom: { scale: 1.22, ox: 55, oy: 52 },
      callout: { x: 30, y: 26, w: 42, h: 46 },
      subtitle: "Öğrenci kilit ekranından Okul No ve şifresiyle istek gönderdiğinde zil çalar. '✓ Şifre Doğrulandı' rozetini görüp tek tıkla oturumu onaylayın.",
    },
    {
      title: "3. Güvenlik Kuralı & Misafir Oturum",
      start: 27.5,
      end: 43.29,
      img: "/static/assets/guides/session_modal.png",
      cursor: { x: 36, y: 42 },
      zoom: { scale: 1.24, ox: 38, oy: 44 },
      callout: { x: 18, y: 22, w: 38, h: 44 },
      subtitle: "Şifresi kayıtlı öğrenci adına uzaktan oturum açılamaz. Sadece şifresiz/yeni öğrenciler için en fazla 40 dk Misafir Oturum açılır (Profil Kasası kapalı kalır).",
    },
    {
      title: "4. 6 Haneli Şifre Kurulum Kodu",
      start: 43.29,
      end: 58.79,
      img: "/static/assets/guides/students.png",
      cursor: { x: 46, y: 48 },
      zoom: { scale: 1.26, ox: 44, oy: 48 },
      callout: { x: 14, y: 28, w: 46, h: 36 },
      subtitle: "İlk kez gelen veya şifresini unutan öğrenciye 'Öğrenciler → Kurulum Kodu' ile 15 dk geçerli 6 haneli kod verin. Öğrenci kilit ekranından kendi şifresini belirler.",
    },
    {
      title: "5. Canlı İzleme, Süre & PC Taşıma",
      start: 58.79,
      end: 71.0,
      img: "/static/assets/guides/drawer.png",
      cursor: { x: 86, y: 74 },
      zoom: { scale: 1.28, ox: 85, oy: 65 },
      callout: { x: 74, y: 48, w: 24, h: 44 },
      subtitle: "Sağ çekmeceden süre ekleyebilir, PC Taşı (Roaming) ile oturumu başka masaya aktarabilir veya öğrenciye şeffaf uyarı göstererek ekranını izleyebilirsiniz.",
    },
    {
      title: "6. USB, Wi-Fi & Güvenlik Alarmları",
      start: 71.0,
      end: 85.92,
      img: "/static/assets/guides/drawer.png",
      cursor: { x: 86, y: 44 },
      zoom: { scale: 1.32, ox: 86, oy: 44 },
      callout: { x: 75, y: 34, w: 22, h: 20 },
      subtitle: "USB bellekler salt okunurdur; gerekirse geçici yazma izni verin. Yetkisiz Wi-Fi veya kilit müdahalesinde alarm düşer — kontrol edip alarmı kapatabilirsiniz.",
    },
  ];

  const GUIDES = {
    notif_approve: {
      title: "İstek Onaylama & Bildirim Zili",
      badge: "Nöbetçi Rehberi",
      steps: [
        {
          duration: 4.5,
          img: "/static/assets/guides/floor.png",
          cursor: { x: 80, y: 6 },
          zoom: { scale: 1.35, ox: 82, oy: 8 },
          callout: { x: 76, y: 2, w: 8, h: 9 },
          subtitle: "1. Öğrenci kilit ekranından oturum, ek süre veya USB yazma izni istediğinde sağ üstteki bildirim zili kırmızı rozetle yanar ve sesli uyarı verir.",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/notifs.png",
          cursor: { x: 46, y: 38 },
          zoom: { scale: 1.22, ox: 50, oy: 45 },
          callout: { x: 28, y: 26, w: 44, h: 24 },
          subtitle: "2. Kartta '✓ Şifre Doğrulandı' yeşil rozetini, öğrencinin adını, sınıfını ve istediği süreyi kontrol edin.",
        },
        {
          duration: 4.5,
          img: "/static/assets/guides/notifs.png",
          cursor: { x: 64, y: 52 },
          zoom: { scale: 1.3, ox: 60, oy: 52 },
          callout: { x: 46, y: 45, w: 24, h: 12 },
          subtitle: "3. 'Onayla ve Oturumu Aç' butonuna bastığınızda öğrencinin masası anında açılır ve 50 MB Profil Kasası otomatik yüklenir.",
        },
      ],
    },
    guest_session: {
      title: "Misafir Oturum & Güvenlik Kuralı",
      badge: "Güvenlik",
      steps: [
        {
          duration: 5.0,
          img: "/static/assets/guides/session_modal.png",
          cursor: { x: 34, y: 26 },
          zoom: { scale: 1.28, ox: 36, oy: 28 },
          callout: { x: 18, y: 18, w: 38, h: 16 },
          subtitle: "1. Şifresi kayıtlı öğrenciler kilit ekranından kendi şifreleriyle girmelidir. Nöbetçi şifreli öğrenci adına uzaktan oturum açamaz (sistem engeller).",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/session_modal.png",
          cursor: { x: 36, y: 54 },
          zoom: { scale: 1.25, ox: 36, oy: 54 },
          callout: { x: 18, y: 36, w: 38, h: 30 },
          subtitle: "2. Yeni kayıt veya şifresiz öğrenciler için Ad Soyad ve Gerekçe (örn: Yeni hazırlık kaydı) girerek en fazla 40 dk Misafir Oturum açabilirsiniz.",
        },
        {
          duration: 4.5,
          img: "/static/assets/guides/session_modal.png",
          cursor: { x: 74, y: 68 },
          zoom: { scale: 1.28, ox: 72, oy: 66 },
          callout: { x: 60, y: 58, w: 24, h: 18 },
          subtitle: "3. Misafir oturumlarda güvenlik gereği kişisel Profil Kasası kapalıdır ve işlem denetim loguna kaydedilir.",
        },
      ],
    },
    setup_code: {
      title: "6 Haneli Şifre Kurulum Kodu Verme",
      badge: "Self-Servis Şifre",
      steps: [
        {
          duration: 4.5,
          img: "/static/assets/guides/students.png",
          cursor: { x: 26, y: 26 },
          zoom: { scale: 1.25, ox: 28, oy: 28 },
          callout: { x: 12, y: 20, w: 34, h: 12 },
          subtitle: "1. Sol menüden 'Öğrenciler' sekmesine geçin ve şifresini unutan veya ilk kez giren öğrenciyi okul numarasıyla arayın.",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/students.png",
          cursor: { x: 46, y: 48 },
          zoom: { scale: 1.32, ox: 46, oy: 48 },
          callout: { x: 38, y: 40, w: 18, h: 14 },
          subtitle: "2. Öğrencinin satırındaki 'Kurulum Kodu' butonuna tıklayın. Sistem 15 dakika geçerli, tek kullanımlık 6 haneli bir kod üretir.",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/students.png",
          cursor: { x: 50, y: 50 },
          zoom: { scale: 1.2, ox: 50, oy: 50 },
          callout: { x: 32, y: 34, w: 36, h: 28 },
          subtitle: "3. Kodu öğrenciye söyleyin. Öğrenci kilit ekranındaki 'Şifre Oluştur' butonundan kendi şifresini kimse görmeden belirler.",
        },
      ],
    },
    screen_watch: {
      title: "Canlı Ekran İzleme & Uzaktan Kontrol",
      badge: "Canlı İzleme",
      steps: [
        {
          duration: 4.5,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 80, y: 92 },
          zoom: { scale: 1.35, ox: 82, oy: 90 },
          callout: { x: 75, y: 86, w: 12, h: 10 },
          subtitle: "1. Sağ kontrol çekmecesinin en altındaki 'İzle' butonuna tıklayın.",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 84, y: 92 },
          zoom: { scale: 1.35, ox: 84, oy: 90 },
          callout: { x: 75, y: 84, w: 22, h: 12 },
          subtitle: "2. Şeffaflık kuralı gereği önce öğrenci ekranında 3 saniye boyunca 'EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR' uyarısı görünür, ardından akış başlar.",
        },
        {
          duration: 4.5,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 88, y: 92 },
          zoom: { scale: 1.3, ox: 86, oy: 88 },
          callout: { x: 75, y: 84, w: 22, h: 12 },
          subtitle: "3. Nöbetçi bilgisayarındaysanız izleme penceresinden Uzaktan Kontrol veya Sesli Konuşma açabilir, açık uygulamaları kapatabilirsiniz.",
        },
      ],
    },
    pc_move: {
      title: "PC Taşıma (Roaming) & Süre Yönetimi",
      badge: "Oturum Yönetimi",
      steps: [
        {
          duration: 4.5,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 86, y: 74 },
          zoom: { scale: 1.32, ox: 86, oy: 74 },
          callout: { x: 75, y: 66, w: 22, h: 16 },
          subtitle: "1. Sağ çekmeceden oturumu 'Duraklat', 'Durdur' veya 'Süre Ekle' (+10 / +40 / +80 dk) ile anında yönetebilirsiniz.",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 86, y: 83 },
          zoom: { scale: 1.35, ox: 86, oy: 83 },
          callout: { x: 75, y: 79, w: 22, h: 8 },
          subtitle: "2. Bilgisayarda arıza olursa 'PC Taşı (Roaming)' ile kalan süreyi ve oturumu tek tıkla boş başka bir masaya aktarabilirsiniz.",
        },
      ],
    },
    wifi_tamper: {
      title: "USB İzni, Wi-Fi & Anti-Tamper Alarmları",
      badge: "Güvenlik",
      steps: [
        {
          duration: 4.5,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 90, y: 43 },
          zoom: { scale: 1.35, ox: 88, oy: 43 },
          callout: { x: 76, y: 39, w: 20, h: 9 },
          subtitle: "1. USB bellekler varsayılan olarak salt okunurdur. Öğrenci ödev kaydedecekse 'USB Yazma' düğmesinden geçici yazma izni verebilirsiniz.",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 90, y: 49 },
          zoom: { scale: 1.35, ox: 88, oy: 49 },
          callout: { x: 76, y: 45, w: 20, h: 9 },
          subtitle: "2. Öğrenci telefon hotspot'u veya izinsiz Wi-Fi'a bağlanırsa ağ kesilir ve bildirim düşer. 'Ağları Gör' ile bağlı ağı kontrol edebilirsiniz.",
        },
        {
          duration: 4.5,
          img: "/static/assets/guides/drawer.png",
          cursor: { x: 86, y: 22 },
          zoom: { scale: 1.28, ox: 86, oy: 24 },
          callout: { x: 75, y: 15, w: 22, h: 16 },
          subtitle: "3. Kilit ekranına müdahalede Anti-Tamper alarmı ve ekran görüntüsü kanıtı düşer; kontrol ettikten sonra alarmı buradan kapatabilirsiniz.",
        },
      ],
    },
    bulk_actions: {
      title: "Toplu İşlemler & Gün Sonu Temizliği",
      badge: "Salon Yönetimi",
      steps: [
        {
          duration: 4.5,
          img: "/static/assets/guides/floor.png",
          cursor: { x: 29, y: 17 },
          zoom: { scale: 1.35, ox: 29, oy: 18 },
          callout: { x: 22, y: 13, w: 14, h: 9 },
          subtitle: "1. 'Toplu İşlem' menüsüyle salondaki tüm bilgisayarları tek komutla yönetebilirsiniz.",
        },
        {
          duration: 5.0,
          img: "/static/assets/guides/floor.png",
          cursor: { x: 30, y: 26 },
          zoom: { scale: 1.3, ox: 30, oy: 24 },
          callout: { x: 22, y: 20, w: 18, h: 18 },
          subtitle: "2. Sabah tüm PC'leri 'Wake-on-LAN' ile açabilir, akşam çıkışta 'Gün Sonu Temizliği' ve 'Tümünü Kapat' ile salonu güvenle kapatabilirsiniz.",
        },
      ],
    },
  };

  let state = {
    mode: "guide", // "daily" | "guide"
    mandatory: false,
    started: false,
    completed: false,
    guideId: null,
    steps: [],
    stepIdx: 0,
    elapsedInStep: 0,
    playing: false,
    speed: 1,
    musicEnabled: true,
    ttsEnabled: false,
    useVideo: false,
    videoReady: false,
    watchedChapters: new Set(),
    rafId: null,
    lastTs: 0,
  };

  const $ = (sel) => document.querySelector(sel);

  let voiceAudio = null;
  let voiceDone = true;
  let audioDurations = {};
  let dailyTimings = null;

  fetch("/static/assets/audio/durations.json")
    .then((r) => (r.ok ? r.json() : {}))
    .then((d) => { audioDurations = d || {}; })
    .catch(() => {});
  fetch("/static/assets/audio/daily_chapters.json")
    .then((r) => (r.ok ? r.json() : null))
    .then((t) => {
      if (Array.isArray(t) && t.length === DAILY_CHAPTERS.length) {
        dailyTimings = t;
        t.forEach(([s, e], i) => {
          DAILY_CHAPTERS[i].start = s;
          DAILY_CHAPTERS[i].end = e;
        });
      }
    })
    .catch(() => {});

  function getStepDuration(step, idx) {
    const key = state.mode === "daily" ? `daily_${idx}` : `${state.guideId}_${idx}`;
    const clipSec = Number(audioDurations[key] || 0);
    const base = step?.duration || 6;
    return clipSec > 0 ? Math.max(base, clipSec + 1.4) : Math.max(base, 7.5);
  }

  function stopSpeech() {
    voiceDone = true;
    if (voiceAudio) {
      try {
        voiceAudio.onended = null;
        voiceAudio.onerror = null;
        voiceAudio.pause();
        voiceAudio.currentTime = 0;
      } catch {}
      voiceAudio = null;
    }
  }

  function currentAudioUrl() {
    if (state.mode === "daily") {
      return `/static/assets/audio/daily_${state.stepIdx}.mp3`;
    }
    if (state.guideId) {
      return `/static/assets/audio/${state.guideId}_${state.stepIdx}.mp3`;
    }
    return "";
  }

  function speak() {
    stopSpeech();
    if (!state.ttsEnabled || !state.playing) return;
    const url = currentAudioUrl();
    if (!url) return;
    voiceDone = false;
    try {
      const a = new Audio(url);
      a.volume = 1.0;
      a.playbackRate = state.speed === 1.5 ? 1.25 : 1.0;
      a.onended = () => { voiceDone = true; };
      a.onerror = () => { voiceDone = true; };
      voiceAudio = a;
      a.play().catch(() => { voiceDone = true; });
    } catch {
      voiceDone = true;
    }
  }

  function ensureModalDOM() {
    if ($("#modal-guide")) return;
    const wrap = document.createElement("div");
    wrap.id = "modal-guide";
    wrap.className = "modal-backdrop hidden";
    wrap.innerHTML = `
      <div class="modal-card guide-modal">
        <div class="modal-head">
          <div>
            <div class="row-gap">
              <span id="gp-badge" class="guide-badge">Nöbetçi Rehberi</span>
              <span id="gp-mandatory-tag" class="guide-mandatory-tag hidden">Zorunlu Günlük Eğitim</span>
            </div>
            <h2 id="gp-title" class="font-tektur" style="margin-top:4px;">Eğitim</h2>
          </div>
          <div class="row-gap">
            <button id="gp-music-btn" type="button" class="btn btn-cyan btn-sm hidden" title="Arka plan müziğini aç/kapat (%40 ses; sesli anlatımda otomatik %15'e kısılır)">
              🎵 Müzik Açık
            </button>
            <button id="gp-tts-btn" type="button" class="btn btn-dark btn-sm" title="Türkçe sesli anlatımı aç/kapat">
              🔇 Sesli Anlatım Kapalı
            </button>
            <button id="gp-close-btn" type="button" class="icon-ghost" title="Kapat">✕</button>
          </div>
        </div>

        <!-- Daily Training Cover Screen -->
        <div id="gp-cover" class="guide-cover hidden">
          <div class="guide-cover-icon">🎓</div>
          <h3 class="font-tektur">Hoş Geldin Nöbetçi!</h3>
          <p class="guide-cover-desc">
            Her gün nöbetçi değiştiği için göreve başlamadan önce <strong>~60 saniyelik</strong>
            kütüphane yönetim eğitimini tamamlaman gerekiyor.
            <br/><span class="muted">Büyük Türkçe altyazılı ve %40 arka plan müziklidir. Üstten müziği kapatabilir veya Sesli Anlatımı açabilirsin.</span>
          </p>
          <div class="guide-cover-pills">
            <span>✓ İstek &amp; Oturum Onayı</span>
            <span>✓ Güvenlik &amp; Misafir Modu</span>
            <span>✓ 6 Haneli Kurulum Kodu</span>
            <span>✓ İzleme, USB &amp; Alarmlar</span>
          </div>
          <button id="gp-start-daily-btn" type="button" class="btn btn-cyan guide-start-btn">
            ▶ Eğitimi Başlat (~85 sn)
          </button>
        </div>

        <!-- Player Stage -->
        <div id="gp-player-wrap" class="guide-player-wrap">
          <div id="gp-stage" class="guide-stage">
            <video id="gp-video" class="guide-video hidden" muted playsinline preload="auto"></video>
            <div id="gp-motion-layer" class="guide-motion-layer">
              <img id="gp-scene-img" class="guide-scene-img" alt="Rehber Ekranı" />
              <div id="gp-callout" class="guide-callout"></div>
              <div id="gp-cursor" class="guide-cursor">
                <div class="guide-ripple"></div>
                <svg viewBox="0 0 24 24" width="26" height="26" fill="#00d4ff" stroke="#081018" stroke-width="1.6">
                  <path d="M4 2l15 11-6.5 1.3L9.5 21 4 2z"/>
                </svg>
              </div>
            </div>
            <div class="guide-subtitle-bar">
              <div id="gp-step-pill" class="guide-step-pill">1 / 3</div>
              <div id="gp-subtitle-text" class="guide-subtitle-text"></div>
            </div>
          </div>

          <div class="guide-controls">
            <button id="gp-play-btn" type="button" class="btn btn-dark btn-sm">⏸ Duraklat</button>
            <button id="gp-prev-btn" type="button" class="btn btn-dark btn-sm">◀ Önceki</button>
            <button id="gp-next-btn" type="button" class="btn btn-dark btn-sm">Sonraki ▶</button>
            <div class="guide-progress-track" id="gp-progress-track" title="İlerleme çubuğu">
              <div id="gp-progress-fill" class="guide-progress-fill"></div>
            </div>
            <button id="gp-speed-btn" type="button" class="btn btn-dark btn-sm" title="Oynatma hızı">1x</button>
          </div>

          <div id="gp-chapters" class="guide-chapters"></div>
        </div>

        <div class="modal-foot row-between" id="gp-foot">
          <span id="gp-status-hint" class="muted" style="font-size:12px;">Müziksiz eğitim • İsteğe bağlı Türkçe sesli anlatım</span>
          <div class="row-gap">
            <button id="gp-complete-btn" type="button" class="btn btn-cyan hidden" disabled>
              ✓ Eğitimi Tamamladım — Nöbeti Başlat
            </button>
            <button id="gp-done-btn" type="button" class="btn btn-dark">Kapat</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(wrap);

    $("#gp-close-btn").addEventListener("click", () => {
      if (!state.mandatory || state.completed) closeModal();
    });
    $("#gp-done-btn").addEventListener("click", () => {
      if (!state.mandatory || state.completed) closeModal();
    });
    function syncVideoAudio() {
      const vid = $("#gp-video");
      if (!vid) return;
      vid.muted = !state.musicEnabled;
      vid.volume = state.ttsEnabled ? 0.15 : 0.40;
    }

    $("#gp-music-btn").addEventListener("click", () => {
      state.musicEnabled = !state.musicEnabled;
      $("#gp-music-btn").textContent = state.musicEnabled ? "🎵 Müzik Açık" : "🔇 Müzik Kapalı";
      $("#gp-music-btn").classList.toggle("btn-cyan", state.musicEnabled);
      $("#gp-music-btn").classList.toggle("btn-dark", !state.musicEnabled);
      syncVideoAudio();
    });
    $("#gp-tts-btn").addEventListener("click", () => {
      state.ttsEnabled = !state.ttsEnabled;
      $("#gp-tts-btn").textContent = state.ttsEnabled ? "🔊 Sesli Anlatım (TR)" : "🔇 Sesli Anlatım Kapalı";
      $("#gp-tts-btn").classList.toggle("btn-cyan", state.ttsEnabled);
      $("#gp-tts-btn").classList.toggle("btn-dark", !state.ttsEnabled);
      syncVideoAudio();
      if (state.ttsEnabled && state.started) {
        speak();
      } else {
        stopSpeech();
      }
    });
    $("#gp-start-daily-btn").addEventListener("click", startDailyPlayback);
    $("#gp-play-btn").addEventListener("click", togglePlay);
    $("#gp-prev-btn").addEventListener("click", () => jumpToStep(Math.max(0, state.stepIdx - 1)));
    $("#gp-next-btn").addEventListener("click", () => {
      if (state.stepIdx < state.steps.length - 1) {
        jumpToStep(state.stepIdx + 1);
      } else {
        markCompleted();
      }
    });
    $("#gp-speed-btn").addEventListener("click", () => {
      state.speed = state.speed === 1 ? 1.5 : 1;
      $("#gp-speed-btn").textContent = `${state.speed}x`;
      const vid = $("#gp-video");
      if (vid) vid.playbackRate = state.speed;
      if (voiceAudio) voiceAudio.playbackRate = state.speed === 1.5 ? 1.25 : 1.0;
    });
    $("#gp-complete-btn").addEventListener("click", async () => {
      const btn = $("#gp-complete-btn");
      btn.disabled = true;
      btn.textContent = "Kaydediliyor…";
      try {
        if (typeof window.__aksuCompleteTraining === "function") {
          await window.__aksuCompleteTraining();
        }
        state.mandatory = false;
        state.completed = true;
        closeModal();
      } catch {
        btn.disabled = false;
        btn.textContent = "✓ Eğitimi Tamamladım — Nöbeti Başlat";
      }
    });
  }

  function renderChapters() {
    const box = $("#gp-chapters");
    box.innerHTML = state.steps
      .map((s, i) => {
        const active = i === state.stepIdx ? "active" : "";
        const done = state.watchedChapters.has(i) ? "done" : "";
        const label = s.title || `Adım ${i + 1}`;
        return `<button type="button" class="guide-chap-btn ${active} ${done}" data-chap="${i}">${label}</button>`;
      })
      .join("");
    box.querySelectorAll("[data-chap]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = parseInt(btn.dataset.chap, 10);
        if (state.mandatory && idx > state.stepIdx + 1 && !state.watchedChapters.has(idx)) return;
        jumpToStep(idx);
      });
    });
  }

  function applyMotionScene(step) {
    const img = $("#gp-scene-img");
    const callout = $("#gp-callout");
    const cursor = $("#gp-cursor");
    if (img.getAttribute("src") !== step.img) {
      img.src = step.img;
    }
    const z = step.zoom || { scale: 1.15, ox: 50, oy: 50 };
    img.style.transformOrigin = `${z.ox}% ${z.oy}%`;
    img.style.transform = `scale(${z.scale})`;

    if (step.callout) {
      callout.style.display = "block";
      callout.style.left = `${step.callout.x}%`;
      callout.style.top = `${step.callout.y}%`;
      callout.style.width = `${step.callout.w}%`;
      callout.style.height = `${step.callout.h}%`;
    } else {
      callout.style.display = "none";
    }
    if (step.cursor) {
      cursor.style.display = "block";
      cursor.style.left = `${step.cursor.x}%`;
      cursor.style.top = `${step.cursor.y}%`;
    } else {
      cursor.style.display = "none";
    }
  }

  function updateStepUI(shouldSpeak = true) {
    const step = state.steps[state.stepIdx];
    if (!step) return;
    state.watchedChapters.add(state.stepIdx);
    $("#gp-step-pill").textContent = `${state.stepIdx + 1} / ${state.steps.length}`;
    $("#gp-subtitle-text").textContent = step.subtitle;
    if (!state.useVideo) {
      applyMotionScene(step);
    }
    renderChapters();
    if (shouldSpeak) speak();
    if (state.watchedChapters.size >= state.steps.length && state.stepIdx === state.steps.length - 1) {
      // Allow unlocking once the final chapter finishes or is reached on non-mandatory
      if (!state.mandatory) markCompleted();
    }
  }

  function markCompleted() {
    state.completed = true;
    const btn = $("#gp-complete-btn");
    if (state.mode === "daily" && state.mandatory) {
      btn.disabled = false;
      $("#gp-status-hint").textContent = "Tebrikler! Tüm eğitim bölümleri tamamlandı. Nöbeti başlatabilirsiniz.";
    }
  }

  function jumpToStep(idx) {
    state.stepIdx = Math.max(0, Math.min(state.steps.length - 1, idx));
    state.elapsedInStep = 0;
    const vid = $("#gp-video");
    if (state.useVideo && vid && state.steps[state.stepIdx]?.start !== undefined) {
      try {
        vid.currentTime = state.steps[state.stepIdx].start;
      } catch {}
    }
    updateStepUI(true);
  }

  function togglePlay() {
    state.playing = !state.playing;
    $("#gp-play-btn").textContent = state.playing ? "⏸ Duraklat" : "▶ Oynat";
    const vid = $("#gp-video");
    if (state.useVideo && vid) {
      if (state.playing) vid.play().catch(() => {});
      else vid.pause();
    }
    if (!state.playing) {
      if (voiceAudio) try { voiceAudio.pause(); } catch {}
    } else {
      state.lastTs = performance.now();
      if (state.ttsEnabled) {
        if (voiceAudio && !voiceAudio.ended) {
          voiceAudio.play().catch(() => {});
        } else {
          speak();
        }
      }
    }
  }

  function tick(ts) {
    if (!$("#modal-guide") || $("#modal-guide").classList.contains("hidden")) return;
    if (state.playing && state.started) {
      if (state.useVideo) {
        const vid = $("#gp-video");
        const dur = vid.duration || 80;
        const t = vid.currentTime || 0;
        $("#gp-progress-fill").style.width = `${Math.min(100, (t / dur) * 100)}%`;
        const idx = state.steps.findIndex((c) => t >= c.start && t < c.end);
        if (idx >= 0 && idx !== state.stepIdx) {
          state.stepIdx = idx;
          updateStepUI(true);
        }
        if (t >= dur - 0.35 || vid.ended) {
          markCompleted();
          state.playing = false;
          $("#gp-play-btn").textContent = "↻ Tekrar İzle";
        }
      } else {
        const dt = Math.min(0.25, ((ts - state.lastTs) / 1000) * state.speed);
        state.lastTs = ts;
        const step = state.steps[state.stepIdx];
        const stepDur = getStepDuration(step, state.stepIdx);
        state.elapsedInStep += dt;
        const totalDur = state.steps.reduce((a, b, i) => a + getStepDuration(b, i), 0);
        const before = state.steps.slice(0, state.stepIdx).reduce((a, b, i) => a + getStepDuration(b, i), 0);
        const pct = Math.min(100, ((before + Math.min(state.elapsedInStep, stepDur)) / totalDur) * 100);
        $("#gp-progress-fill").style.width = `${pct}%`;

        // Never advance while neural voiceover is still speaking or loading!
        const audioStillSpeaking = state.ttsEnabled && !voiceDone;

        if (state.elapsedInStep >= stepDur && !audioStillSpeaking) {
          if (state.stepIdx < state.steps.length - 1) {
            state.stepIdx += 1;
            state.elapsedInStep = 0;
            updateStepUI(true);
          } else {
            markCompleted();
            state.playing = false;
            $("#gp-play-btn").textContent = "↻ Tekrar İzle";
          }
        }
      }
    }
    state.rafId = requestAnimationFrame(tick);
  }

  function startDailyPlayback() {
    state.started = true;
    state.stepIdx = 0;
    state.elapsedInStep = 0;
    state.watchedChapters = new Set([0]);
    $("#gp-cover").classList.add("hidden");
    $("#gp-player-wrap").classList.remove("hidden");

    const vid = $("#gp-video");
    const motionLayer = $("#gp-motion-layer");
    vid.muted = !state.musicEnabled;
    vid.volume = state.ttsEnabled ? 0.15 : 0.40;
    vid.playbackRate = state.speed;

    let settled = false;
    const fallbackToMotion = () => {
      if (settled) return;
      settled = true;
      state.useVideo = false;
      vid.classList.add("hidden");
      motionLayer.classList.remove("hidden");
      state.playing = true;
      state.lastTs = performance.now();
      $("#gp-play-btn").textContent = "⏸ Duraklat";
      updateStepUI(true);
    };

    vid.onerror = fallbackToMotion;
    vid.oncanplay = () => {
      if (settled) return;
      settled = true;
      state.useVideo = true;
      motionLayer.classList.add("hidden");
      vid.classList.remove("hidden");
      vid.currentTime = 0;
      vid.play().then(() => {
        state.playing = true;
        $("#gp-play-btn").textContent = "⏸ Duraklat";
        updateStepUI(true);
      }).catch(fallbackToMotion);
    };
    vid.src = "/static/assets/videos/duty-training.webm";
    vid.load();
    setTimeout(() => {
      if (!settled) fallbackToMotion();
    }, 1500);
  }

  function closeModal() {
    stopSpeech();
    state.playing = false;
    const vid = $("#gp-video");
    if (vid) {
      vid.pause();
      vid.removeAttribute("src");
    }
    if (state.rafId) cancelAnimationFrame(state.rafId);
    $("#modal-guide")?.classList.add("hidden");
  }

  function openDailyTraining(mandatory = false) {
    ensureModalDOM();
    stopSpeech();
    state.mode = "daily";
    state.mandatory = Boolean(mandatory);
    state.started = false;
    state.completed = !mandatory;
    state.steps = DAILY_CHAPTERS.map((c) => ({ ...c, duration: Math.max(4, c.end - c.start) }));
    state.stepIdx = 0;
    state.elapsedInStep = 0;
    state.watchedChapters = new Set();
    state.playing = false;
    state.useVideo = false;

    $("#gp-badge").textContent = "Günlük Nöbetçi Eğitimi";
    $("#gp-title").textContent = "Kütüphane Nöbetçi Hızlı Eğitim Videosu";
    $("#gp-music-btn").classList.remove("hidden");
    $("#gp-mandatory-tag").classList.toggle("hidden", !mandatory);
    $("#gp-close-btn").classList.toggle("hidden", mandatory);
    $("#gp-done-btn").classList.toggle("hidden", mandatory);
    $("#gp-complete-btn").classList.toggle("hidden", !mandatory);
    $("#gp-complete-btn").disabled = true;
    $("#gp-complete-btn").textContent = "✓ Eğitimi Tamamladım — Nöbeti Başlat";
    $("#gp-status-hint").textContent = mandatory
      ? "Paneli açmak için 6 bölümlük kısa eğitimi sonuna kadar izleyin (müzik yok, altyazılı)."
      : "İstediğiniz bölüme tıklayarak tekrar izleyebilirsiniz (müzik yok, altyazılı).";

    $("#gp-cover").classList.remove("hidden");
    $("#gp-player-wrap").classList.add("hidden");
    $("#gp-progress-fill").style.width = "0%";
    $("#modal-guide").classList.remove("hidden");

    if (state.rafId) cancelAnimationFrame(state.rafId);
    state.lastTs = performance.now();
    state.rafId = requestAnimationFrame(tick);
  }

  function openGuide(guideId) {
    const guide = GUIDES[guideId];
    if (!guide) return;
    ensureModalDOM();
    stopSpeech();
    state.mode = "guide";
    state.mandatory = false;
    state.started = true;
    state.completed = true;
    state.guideId = guideId;
    state.steps = guide.steps;
    state.stepIdx = 0;
    state.elapsedInStep = 0;
    state.watchedChapters = new Set([0]);
    state.playing = true;
    state.useVideo = false;

    $("#gp-badge").textContent = guide.badge || "Bilgi Videosu";
    $("#gp-title").textContent = guide.title;
    $("#gp-music-btn").classList.add("hidden");
    $("#gp-mandatory-tag").classList.add("hidden");
    $("#gp-close-btn").classList.remove("hidden");
    $("#gp-done-btn").classList.remove("hidden");
    $("#gp-complete-btn").classList.add("hidden");
    $("#gp-status-hint").textContent = "Müziksiz rehber • İsteğe bağlı Türkçe sesli anlatım için üstten açın";

    $("#gp-cover").classList.add("hidden");
    $("#gp-player-wrap").classList.remove("hidden");
    $("#gp-video").classList.add("hidden");
    $("#gp-motion-layer").classList.remove("hidden");
    $("#gp-play-btn").textContent = "⏸ Duraklat";
    $("#gp-progress-fill").style.width = "0%";
    $("#modal-guide").classList.remove("hidden");

    updateStepUI(true);
    if (state.rafId) cancelAnimationFrame(state.rafId);
    state.lastTs = performance.now();
    state.rafId = requestAnimationFrame(tick);
  }

  // Bind all [data-guide] '?' buttons dynamically
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-guide]");
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    openGuide(btn.dataset.guide);
  });

  window.AksuGuide = { openDailyTraining, openGuide, closeModal };
})();
