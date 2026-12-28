/* Aksu Uçak Bakım Teknolojileri MTAL — LUMOS Admin UI Logic (Zero-Emoji SVG Edition) */
const state = {
  token: localStorage.getItem("aksu_token") || "",
  operator: null,
  pcs: [],
  notifications: [],
  selectedPcId: null,
  watchingPcId: null,
  ws: null,
  modalMode: "start",
  selectedDuration: 40,
  seenNotifIds: new Set(),
  isDutyPc: false,
  remoteControlOn: false,
  voiceTalkOn: false,
  voiceCtx: null,
  voiceStream: null,
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const SVG = {
  play: `<svg viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"/></svg>`,
  plus: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>`,
  pause: `<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/></svg>`,
  wifiOff: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="1" y1="1" x2="23" y2="23"/><path d="M16.72 11.06A10.94 10.94 0 0 1 19 12.55"/><path d="M5 12.55a10.94 10.94 0 0 1 5.17-2.39"/><path d="M10.71 5.05A16 16 0 0 1 22.58 9"/><path d="M1.42 9a15.91 15.91 0 0 1 4.7-2.88"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/></svg>`,
  monitor: `<svg viewBox="0 0 24 24" fill="currentColor"><rect x="3" y="4" width="18" height="12" rx="2"/><rect x="9" y="18" width="6" height="2" rx="1"/></svg>`,
  user: `<svg class="ico-xxs" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="8" r="4"/><path d="M4 20c0-4 3.6-6 8-6s8 2 8 6"/></svg>`,
};

function fmtTime(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const h = String(Math.floor(sec / 3600)).padStart(2, "0");
  const m = String(Math.floor((sec % 3600) / 60)).padStart(2, "0");
  const s = String(sec % 60).padStart(2, "0");
  return `${h}:${m}:${s}`;
}

function fmtClock(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(11, 16) || "—";
  return d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
}

function toast(msg, isError = false) {
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = msg;
  $("#toast-root").appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

async function api(path, opts = {}) {
  const headers = opts.headers ? { ...opts.headers } : {};
  if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
  if (opts.body && !(opts.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401) {
    logout();
    throw new Error("Oturum süresi doldu");
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Hata (${res.status})`);
  }
  return res.json();
}

function getPcStatus(pc) {
  if (pc.maintenance) return "maintenance";
  if (pc.session) {
    if (pc.session.status === "paused" || pc.session.status === "expired_locked") return "paused";
    if (pc.session.status === "active") return "active";
  }
  if (!pc.online) return "offline";
  return "available";
}

function renderTopbar() {
  const total = state.pcs.length || 8;
  const active = state.pcs.filter((p) => p.session && p.session.status === "active").length;
  const pct = Math.round((active / total) * 100);
  $("#top-occupancy").innerHTML = `${active}/${total} <span class="pct-red">(${pct}%)</span>`;

  const pending = state.notifications.filter((n) => n.status === "pending").length;
  const badge = $("#notif-badge");
  badge.textContent = pending;
  badge.classList.toggle("hidden", pending === 0);
}

function renderFloor() {
  const q = ($("#floor-search").value || "").trim().toLowerCase();
  const filt = $("#floor-status-filter").value;
  const grid = $("#pc-grid");
  grid.classList.toggle("has-selection", Boolean(state.selectedPcId));

  let cntActive = 0, cntAvail = 0, cntPaused = 0, cntOff = 0;
  const cards = [];

  for (const pc of state.pcs) {
    const st = getPcStatus(pc);
    if (st === "active") cntActive++;
    else if (st === "available") cntAvail++;
    else if (st === "paused") cntPaused++;
    else cntOff++;

    const studentText = pc.session ? `${pc.session.student_name} ${pc.session.class_name} ${pc.session.student_no}`.toLowerCase() : "";
    if (q && !pc.pc_id.toLowerCase().includes(q) && !studentText.includes(q)) continue;
    if (filt === "expiring") {
      if (!(st === "active" && pc.session && !pc.session.unlimited && pc.session.remaining_seconds <= 600)) continue;
    } else if (filt !== "all" && st !== filt) continue;

    const isSel = state.selectedPcId === pc.pc_id;
    const badgeSvg = st === "active" ? SVG.play : st === "available" ? SVG.plus : st === "paused" ? SVG.pause : st === "maintenance" ? "🔧" : SVG.wifiOff;

    let bodyHtml = "";
    if (st === "maintenance") {
      bodyHtml = `<div><div class="pc-timer" style="color:#d8b4fe;font-size:17px;">BAKIMDA</div><div class="pc-sub">${esc(pc.maintenance_note || "Arıza / Bakım")}</div></div>`;
    } else if (st === "available") {
      bodyHtml = `<div class="pc-center-avail">${SVG.monitor}<span>Boş</span></div>`;
    } else if (st === "offline") {
      bodyHtml = `<div><div class="pc-timer offline">Bağlantı Koptu</div><div class="pc-sub">Sinyal alınamıyor</div></div>`;
    } else {
      const rem = pc.session.unlimited ? "SINIRSIZ" : fmtTime(pc.session.remaining_seconds);
      const sub = pc.session.status === "paused" ? "Duraklatıldı" : pc.session.status === "expired_locked" ? "Süre Doldu" : "Kalan Süre";
      bodyHtml = `
        <div>
          <div class="pc-timer ${st === "paused" ? "paused" : ""}">${rem}</div>
          <div class="pc-sub ${st === "paused" ? "paused" : ""}">${sub}</div>
        </div>
        <div class="pc-card-foot">
          <span class="pc-user-cell truncate">${SVG.user}<span class="truncate">${esc(pc.session.student_name)}</span></span>
          <span class="pc-tag ${pc.usb_write_enabled ? "usb" : ""}">${pc.usb_write_enabled ? "USB" : esc(pc.session.class_name || "MTAL")}</span>
        </div>
      `;
    }

    cards.push(`
      <div class="pc-card ${st} ${isSel ? "selected" : ""} ${pc.tamper_active ? "tamper" : ""}" data-pc="${esc(pc.pc_id)}">
        <div class="pc-card-top">
          <span class="pc-name">${esc(pc.pc_id)}</span>
          <span class="pc-badge ${st}">${badgeSvg}</span>
        </div>
        ${bodyHtml}
      </div>
    `);
  }

  grid.innerHTML = cards.join("");
  $("#cnt-active").textContent = cntActive;
  $("#cnt-available").textContent = cntAvail;
  $("#cnt-paused").textContent = cntPaused;
  $("#cnt-offline").textContent = cntOff;

  grid.querySelectorAll(".pc-card").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedPcId = el.dataset.pc;
      renderFloor();
      renderDrawer();
    });
    el.addEventListener("dblclick", () => {
      const pcObj = state.pcs.find((p) => p.pc_id === el.dataset.pc);
      if (pcObj && getPcStatus(pcObj) === "available") {
        openSessionModal("start", pcObj.pc_id);
      }
    });
  });

  renderTopbar();
  renderDrawer();
}

function renderDrawer() {
  const drawer = $("#pc-drawer");
  const pc = state.pcs.find((p) => p.pc_id === state.selectedPcId);
  if (!pc) {
    drawer.classList.add("hidden");
    return;
  }
  drawer.classList.remove("hidden");

  const st = getPcStatus(pc);
  $("#drawer-pc-id").textContent = pc.pc_id;
  const stLine = $("#drawer-status-line");
  stLine.className = `status-line ${st}`;
  const dotCls = st === "active" ? "green" : st === "paused" ? "amber" : st === "available" ? "cyan" : st === "maintenance" ? "purple" : "red";
  const stLabel = st === "active" ? "Aktif Oturum" : st === "paused" ? "Duraklatıldı" : st === "available" ? "Boş (Hazır)" : st === "maintenance" ? `Bakımda (${pc.maintenance_note || "Arıza"})` : "Bağlantı Koptu";
  stLine.innerHTML = `<i class="dot ${dotCls}"></i> ${esc(stLabel)}`;

  $("#drawer-tamper-box").classList.toggle("hidden", !pc.tamper_active);

  const sess = pc.session;
  $("#drawer-timer").textContent = sess ? (sess.unlimited ? "SINIRSIZ" : fmtTime(sess.remaining_seconds)) : "00:00:00";
  $("#drawer-ends-at span").textContent = sess && sess.ends_at ? `Bitiş: ${fmtClock(sess.ends_at)}` : (sess?.unlimited ? "Açık Oturum" : "Oturum yok");
  $("#drawer-started").textContent = sess ? fmtClock(sess.started_at) : "—";
  $("#drawer-student").textContent = sess ? sess.student_name : "—";
  $("#drawer-class-no").textContent = sess ? `${sess.class_name || "-"} • No: ${sess.student_no || "-"}` : "—";
  $("#drawer-window").textContent = pc.active_window || "—";

  const usbBtn = $("#btn-toggle-usb");
  usbBtn.classList.toggle("on", Boolean(pc.usb_write_enabled));
  usbBtn.textContent = pc.usb_write_enabled ? "Yazma Açık" : "Salt Okunur";

  const wifiBtn = $("#btn-view-wifis");
  const wCount = (pc.visible_wifis || []).length;
  wifiBtn.classList.toggle("on", Boolean(pc.wifi_ssid));
  wifiBtn.textContent = pc.wifi_ssid ? `${pc.wifi_ssid} (${wCount})` : `Wi-Fi Yok (${wCount})`;

  const maintBtn = $("#btn-toggle-maintenance");
  if (maintBtn) {
    maintBtn.classList.toggle("on", Boolean(pc.maintenance));
    maintBtn.textContent = pc.maintenance ? "Bakımda (Çıkar)" : "Kullanıma Hazır";
  }

  const hasSess = Boolean(sess);
  $("#drawer-quick-extend")?.classList.toggle("hidden", !hasSess || Boolean(sess?.unlimited));
  $("#drawer-heartbeat-text").textContent = pc.online
    ? `Çevrimiçi • CPU %${Math.round(pc.cpu_pct)} • RAM %${Math.round(pc.ram_pct)}`
    : "Bağlantı yok (Çevrimdışı)";

  const hasSess = Boolean(sess);
  $("#btn-drawer-start").classList.toggle("hidden", hasSess);
  $(".drawer-actions-primary").classList.toggle("hidden", !hasSess);
  $("#btn-drawer-move").classList.toggle("hidden", !hasSess);
  if (hasSess) {
    $("#pause-btn-label").textContent = sess.status === "paused" ? "Devam Et" : "Duraklat";
  }
}

// ---------- Modals ----------
function openSessionModal(mode = "start", pcId = null) {
  state.modalMode = mode;
  const targetPc = pcId || state.selectedPcId || (state.pcs.find((p) => !p.session)?.pc_id || "PC-01");
  const pc = state.pcs.find((p) => p.pc_id === targetPc);

  $("#ms-title").textContent = mode === "extend" ? "Süre Ekle" : "Yeni Oturum Başlat";
  $("#ms-subtitle").textContent = `${targetPc} • ${mode === "extend" ? "Aktif Oturum" : "Oturum Aç"}`;
  $("#ms-pc-select").innerHTML = state.pcs.map((p) => `<option value="${esc(p.pc_id)}" ${p.pc_id === targetPc ? "selected" : ""}>${esc(p.pc_id)} (${p.session ? "Dolu" : "Boş"})</option>`).join("");
  $("#ms-pc-select-wrap").classList.toggle("hidden", mode === "extend");
  $("#ms-student-section").classList.toggle("hidden", mode === "extend");
  $("#ms-confirm").textContent = mode === "extend" ? "✓ Süreyi Ekle" : "✓ Onayla ve Başlat";

  if (mode === "start") {
    $("#ms-student-search").value = "";
    $("#ms-student-name").value = "";
    $("#ms-student-no").value = "";
    $("#ms-student-class").value = "";
    if ($("#ms-notes")) $("#ms-notes").value = "";
    $("#ms-student-results").classList.add("hidden");
  }
  $("#ms-custom-mins").value = "";
  state.selectedDuration = 40;
  $$(".quick-tile").forEach((t) => t.classList.toggle("active", t.dataset.mins === "40"));
  updateSessionPreview(pc);
  $("#modal-session").classList.remove("hidden");
}

function updateSessionPreview(pcObj = null) {
  const pcId = $("#ms-pc-select").value || state.selectedPcId;
  const pc = pcObj || state.pcs.find((p) => p.pc_id === pcId);
  const custom = parseInt($("#ms-custom-mins").value, 10);
  const mins = Number.isFinite(custom) && custom > 0 ? custom : state.selectedDuration;

  if (mins === 0 && state.modalMode === "start") {
    $("#ms-prev-add").textContent = "Sınırsız";
    $("#ms-prev-total").textContent = "SINIRSIZ";
    $("#ms-prev-ends").textContent = "Nöbetçi sonlandırana kadar açık";
    return;
  }
  const addSec = mins * 60;
  const baseSec = state.modalMode === "extend" && pc?.session ? pc.session.remaining_seconds : 0;
  const totalSec = baseSec + addSec;
  const endDt = new Date(Date.now() + totalSec * 1000);
  $("#ms-prev-add").textContent = `+${fmtTime(addSec)}`;
  $("#ms-prev-total").textContent = `${fmtTime(totalSec)} ↑`;
  $("#ms-prev-ends").textContent = `Bitiş: ${endDt.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}`;
}

function openNotificationsModal() {
  const list = $("#notifs-list");
  if (!state.notifications.length) {
    list.innerHTML = `<div class="muted" style="text-align:center;padding:24px;">Bekleyen istek veya güvenlik alarmı yok.</div>`;
  } else {
    list.innerHTML = state.notifications.map((n) => {
      const p = n.payload || {};
      const isSess = n.type === "session_request";
      const typeLabels = {
        session_request: "OTURUM ONAYI",
        extend_request: "SÜRE TALEBİ",
        usb_write_request: "USB YAZMA TALEBİ",
        wifi_request: "YETKİSİZ WI-FI / HOTSPOT",
        help_request: "YARDIM / ARIZA",
        hardware_unplug: "DONANIM SÖKÜLME UYARISI",
        tamper_alert: "GÜVENLİK ALARMI",
      };
      const hasEvidence = Boolean(p.evidence_b64);
      const identityBlock = isSess
        ? `<div class="notif-identity">
             <div class="id-name">${esc(p.student_name || n.title)}</div>
             <div class="id-meta">Bilgisayar: <strong>${esc(n.pc_id)}</strong> • Okul No: <strong>${esc(p.student_no || "-")}</strong> • Sınıf: <strong>${esc(p.class_name || "-")}</strong> • Süre: <strong>${esc(p.requested_minutes || 40)} dk</strong></div>
           </div>`
        : `<strong>${esc(n.title)}</strong><div class="muted">${esc(n.detail || "")}</div>`;
      return `
      <div class="notif-card ${n.severity === "critical" ? "critical" : ""}">
        <div class="row-between">
          <div class="row-gap">
            <span class="notif-tag">${esc(typeLabels[n.type] || n.type)}</span>
            ${p.password_verified ? `<span class="notif-verified">✓ Şifre Doğrulandı</span>` : ""}
          </div>
          <span class="muted">${esc(fmtClock(n.created_at))}</span>
        </div>
        ${identityBlock}
        <div class="notif-actions">
          ${hasEvidence ? `<button class="btn btn-dark btn-sm" data-evidence-idx="${esc(n.id)}">Kanıtı Gör</button>` : ""}
          ${n.type === "tamper_alert" || n.type === "help_request" || n.type === "hardware_unplug"
            ? `<button class="btn btn-danger btn-sm" data-resolve="${esc(n.id)}" data-dec="dismissed">${n.type === "help_request" ? "İlgilenildi (Kapat)" : "Uyarıyı Kapat"}</button>`
            : `<button class="btn btn-dark btn-sm" data-resolve="${esc(n.id)}" data-dec="rejected">${n.type === "wifi_request" ? "Engelli Kalsın" : "Reddet"}</button>
               <button class="btn btn-cyan btn-sm" data-resolve="${esc(n.id)}" data-dec="approved">${isSess ? "Onayla ve Oturumu Aç" : n.type === "wifi_request" ? "Bu Oturumda İzin Ver" : "Onayla"}</button>`}
        </div>
      </div>
    `;
    }).join("");
    list.querySelectorAll("[data-evidence-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const found = state.notifications.find((x) => String(x.id) === String(btn.dataset.evidenceIdx));
        const b64 = found?.payload?.evidence_b64;
        if (!b64) return;
        openPromptModal(
          `${found.pc_id} — Anti-Tamper Kanıt Ekran Görüntüsü`,
          `<img src="data:image/jpeg;base64,${b64}" alt="Kanıt" style="width:100%;border-radius:10px;border:1px solid rgba(255,255,255,0.15);" />`,
          async () => {}
        );
        $("#mp-confirm").textContent = "Tamam";
      });
    });
    list.querySelectorAll("[data-resolve]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/notifications/${btn.dataset.resolve}/resolve`, {
            method: "POST",
            body: { decision: btn.dataset.dec, duration_minutes: 40 },
          });
          toast("İşlem uygulandı");
          await refreshFloor();
          openNotificationsModal();
        } catch (e) { toast(e.message, true); }
      });
    });
  }
  $("#modal-notifs").classList.remove("hidden");
}

function openPromptModal(title, bodyHtml, onConfirm) {
  $("#mp-title").textContent = title;
  $("#mp-body").innerHTML = bodyHtml;
  const confirmBtn = $("#mp-confirm");
  const clone = confirmBtn.cloneNode(true);
  confirmBtn.replaceWith(clone);
  clone.addEventListener("click", async () => {
    await onConfirm();
    $("#modal-prompt").classList.add("hidden");
  });
  $("#modal-prompt").classList.remove("hidden");
}

function renderProcessesModal(pc) {
  const list = $("#proc-list");
  const procs = pc?.processes || [];
  if (!procs.length) {
    list.innerHTML = `<div class="muted">Çalışan uygulama bilgisi henüz alınmadı.</div>`;
    return;
  }
  list.innerHTML = procs.map((pr) => `
    <div class="proc-item">
      <span class="truncate"><strong>${esc(pr.name)}</strong> ${pr.title ? `— ${esc(pr.title)}` : ""}</span>
      <button class="btn btn-danger-outline btn-sm" data-kill-pid="${esc(pr.pid)}" data-kill-name="${esc(pr.name)}">Kapat</button>
    </div>
  `).join("");
  list.querySelectorAll("[data-kill-pid]").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await api(`/api/pcs/${pc.pc_id}/command`, {
          method: "POST",
          body: { action: "kill_process", pid: parseInt(b.dataset.killPid, 10), process_name: b.dataset.killName },
        });
        toast(`${b.dataset.killName} sonlandırma komutu gönderildi`);
      } catch (e) { toast(e.message, true); }
    });
  });
}

function playAlertBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = 880;
    gain.gain.setValueAtTime(0.12, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.25);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.25);
  } catch { /* ignore audio policy */ }
}

function handleIncomingNotification(notif, autoPopup = true) {
  if (!notif || !notif.id) return;
  const exists = state.notifications.some((n) => n.id === notif.id);
  if (!exists) state.notifications.unshift(notif);
  renderTopbar();
  if (!state.seenNotifIds.has(notif.id)) {
    state.seenNotifIds.add(notif.id);
    toast(notif.title, notif.severity === "critical");
    if (autoPopup && notif.status === "pending") {
      playAlertBeep();
      openNotificationsModal();
    }
  }
}

async function refreshFloor(checkNewPopups = false) {
  const [pcsRes, notifRes] = await Promise.all([api("/api/pcs"), api("/api/notifications?status=pending")]);
  state.pcs = pcsRes.pcs;
  const incoming = notifRes.notifications || [];
  let hasBrandNew = false;
  for (const n of incoming) {
    if (!state.seenNotifIds.has(n.id)) {
      if (checkNewPopups) hasBrandNew = true;
      state.seenNotifIds.add(n.id);
    }
  }
  state.notifications = incoming;
  renderFloor();
  if (hasBrandNew && incoming.length > 0) {
    playAlertBeep();
    openNotificationsModal();
  }
}

async function loadAnalytics() {
  const [sum, logs] = await Promise.all([api("/api/analytics/summary"), api("/api/logs")]);
  $("#analytics-kpis").innerHTML = `
    <div class="kpi-card"><span>Son 30 Gün Oturum</span><strong>${sum.total_sessions}</strong></div>
    <div class="kpi-card"><span>Toplam Kullanım (dk)</span><strong>${sum.total_minutes}</strong></div>
    <div class="kpi-card"><span>Kayıtlı Öğrenci</span><strong>${sum.total_students}</strong></div>
    <div class="kpi-card"><span>Güvenlik / Tamper Alarmı</span><strong style="color:${sum.tamper_count ? "#e5485d" : "#14b88a"}">${sum.tamper_count}</strong></div>
  `;
  const renderBars = (el, items, labelKey) => {
    const max = Math.max(1, ...items.map((i) => i.sessions));
    el.innerHTML = items.length ? items.map((i) => `
      <div class="bar-item">
        <div class="row-between"><span>${esc(i[labelKey])}</span><strong>${esc(i.sessions)} oturum</strong></div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.round((i.sessions / max) * 100)}%"></div></div>
      </div>
    `).join("") : `<div class="muted">Henüz veri yok.</div>`;
  };
  renderBars($("#chart-classes"), sum.top_classes, "class_name");
  renderBars($("#chart-pcs"), sum.by_pc, "pc_id");

  $("#logs-table tbody").innerHTML = logs.logs.slice(0, 60).map((l) => `
    <tr>
      <td>${esc(String(l.created_at || "").replace("T", " "))}</td>
      <td class="sev-${esc(l.severity)}">${esc(String(l.severity || "").toUpperCase())}</td>
      <td>${esc(l.pc_id || "-")}</td>
      <td>${esc(l.operator_username)}</td>
      <td>${esc(l.student_name || "-")}</td>
      <td>${esc(l.message)}</td>
    </tr>
  `).join("");
}

async function loadStudents() {
  const q = $("#student-search").value || "";
  const res = await api(`/api/students?q=${encodeURIComponent(q)}&limit=200`);
  const isAdmin = state.operator?.role === "admin";
  $("#students-table tbody").innerHTML = res.students.map((s) => {
    const mb = ((s.vault_used_bytes || 0) / (1024 * 1024)).toFixed(1);
    const pwCell = s.has_password
      ? `<span class="pill-ok" title="Öğrenci kilit ekranından kendi şifresiyle giriş yapabilir ve Profil Kasası aktif olur.">Şifre Var</span>`
      : `<span class="pill-warn" title="Şifre yok. Kurulum Kodu vererek öğrencinin kendi şifresini belirlemesini sağlayabilirsiniz.">Şifre Yok</span>`;
    const banBadge = s.is_banned
      ? ` <span class="pill-ban" title="${esc(s.ban_reason || 'Kural ihlali')} • Bitiş: ${esc(String(s.banned_until || '').slice(0, 16).replace('T', ' '))}">Yasaklı</span>`
      : (s.tamper_strikes > 0 ? ` <span class="pill-warn" title="Anti-Tamper ihlal sayısı (3 ihlalde otomatik 3 gün ban)">${s.tamper_strikes}/3 İhlal</span>` : "");
    const codeBtn = ` <button class="btn btn-dark btn-sm" data-setup-code="${esc(s.student_no)}" data-st-name="${esc(s.full_name)}" title="15 dk geçerli 6 haneli tek kullanımlık kod üretir; öğrenci kilit ekranından kendi şifresini belirler (ilk giriş veya unutulan şifre için).">Kurulum Kodu</button>`;
    const pwBtn = isAdmin ? ` <button class="btn btn-dark btn-sm" data-set-pw="${esc(s.student_no)}" data-st-name="${esc(s.full_name)}" title="Yönetici olarak doğrudan şifre ata.">Ayarla</button>` : "";
    const banBtn = isAdmin
      ? (s.is_banned
          ? ` <button class="btn btn-cyan btn-sm" data-unban-st="${esc(s.student_no)}" title="Yasağı kaldır ve ihlal puanını sıfırla">Yasağı Kaldır</button>`
          : ` <button class="btn btn-danger-outline btn-sm" data-ban-st="${esc(s.student_no)}" data-st-name="${esc(s.full_name)}" title="Öğrenciye geçici kütüphane yasağı koy">Yasakla</button>`)
      : "";
    return `<tr><td>${esc(s.student_no)}</td><td>${esc(s.full_name)}${banBadge}</td><td>${esc(s.class_name)}</td><td>${pwCell}${codeBtn}${pwBtn}${banBtn}</td><td>${mb} / 50 MB</td></tr>`;
  }).join("") || `<tr><td colspan="5" class="muted">Kayıtlı öğrenci yok.</td></tr>`;

  $$("[data-unban-st]").forEach((b) => b.addEventListener("click", async () => {
    try {
      await api(`/api/students/${encodeURIComponent(b.dataset.unbanSt)}/ban`, { method: "DELETE" });
      toast("Öğrencinin kütüphane yasağı kaldırıldı");
      loadStudents();
    } catch (err) { toast(err.message, true); }
  }));

  $$("[data-ban-st]").forEach((b) => b.addEventListener("click", () => {
    openPromptModal(
      `${b.dataset.stName} (${b.dataset.banSt}) — Geçici Kütüphane Yasağı`,
      `<label class="field"><span>Yasak Süresi (Gün)</span><input id="ban-days" type="number" min="1" max="90" value="3" /></label>
       <label class="field"><span>Gerekçe</span><input id="ban-reason" type="text" placeholder="Örn: Kilit ekranına tekrarlı müdahale" /></label>`,
      async () => {
        const days = parseInt($("#ban-days").value, 10) || 3;
        const reason = $("#ban-reason").value.trim() || "Kütüphane kural ihlali";
        await api(`/api/students/${encodeURIComponent(b.dataset.banSt)}/ban`, { method: "POST", body: { days, reason } });
        toast(`${b.dataset.stName} ${days} gün yasaklandı`);
        loadStudents();
      }
    );
    $("#mp-confirm").textContent = "Yasakla";
  }));

  $$("[data-setup-code]").forEach((b) => b.addEventListener("click", async () => {
    try {
      const data = await api(`/api/students/${encodeURIComponent(b.dataset.setupCode)}/setup-code`, { method: "POST" });
      openPromptModal(
        `${b.dataset.stName} (${b.dataset.setupCode}) — 6 Haneli Şifre Kurulum Kodu`,
        `<div style="text-align:center;padding:8px 0;">
           <div class="muted" style="font-size:12px;margin-bottom:8px;">Öğrenci kilit ekranında <strong>"Şifre Oluştur"</strong> butonuna basıp Okul No, bu kodu ve yeni şifresini girsin:</div>
           <div class="font-tektur" style="font-size:36px;letter-spacing:8px;color:#00b8d9;padding:12px;border-radius:12px;background:rgba(0,184,217,0.10);border:1px solid rgba(0,184,217,0.35);user-select:all;">${esc(data.setup_code)}</div>
           <div class="muted" style="font-size:11.5px;margin-top:10px;">Tek kullanımlıktır ve <strong>${esc(data.expires_minutes)} dakika</strong> boyunca geçerlidir. Şifreyi yalnızca öğrenci kendi belirler.</div>
         </div>`,
        async () => {}
      );
      $("#mp-confirm").textContent = "Tamam";
    } catch (err) {
      toast(err.message, true);
    }
  }));

  $$("[data-set-pw]").forEach((b) => b.addEventListener("click", () => {
    openPromptModal(
      `${b.dataset.stName} (${b.dataset.setPw}) — Şifre Belirle`,
      `<label class="field"><span>Yeni Kütüphane Şifresi (en az 4 karakter)</span><input id="st-pw-input" type="password" placeholder="En az 4 karakter..." /></label>`,
      async () => {
        const pw = $("#st-pw-input").value.trim();
        await api(`/api/students/${encodeURIComponent(b.dataset.setPw)}/password`, { method: "POST", body: { password: pw } });
        toast("Öğrenci şifresi güncellendi");
        loadStudents();
      }
    );
  }));

  if (state.operator?.role === "admin") {
    const ops = await api("/api/operators");
    $("#operators-table tbody").innerHTML = ops.operators.map((o) => `
      <tr>
        <td>${esc(o.username)}</td><td>${esc(o.full_name)}</td><td>${o.role === "admin" ? "Yönetici" : "Nöbetçi"}</td>
        <td class="row-gap">
          <button class="btn btn-dark btn-sm" data-reset-op-pw="${esc(o.id)}" data-op-user="${esc(o.username)}" title="Şifreyi sıfırla ve bu hesabın tüm eski oturumlarını anında sonlandır">Şifre Sıfırla</button>
          ${o.username !== "ogretmen" ? `<button class="btn btn-danger-outline btn-sm" data-del-op="${esc(o.id)}">Sil</button>` : ""}
        </td>
      </tr>
    `).join("");
    $$("[data-reset-op-pw]").forEach((b) => b.addEventListener("click", () => {
      openPromptModal(
        `${b.dataset.opUser} — Operatör Şifresi Sıfırla`,
        `<div class="muted" style="font-size:12px;margin-bottom:8px;">Şifre sıfırlandığında bu hesabın tüm eski oturumları (çalınmış tokenlar dahil) anında iptal edilir.</div>
         <label class="field"><span>Yeni Şifre (en az 4 karakter)</span><input id="op-pw-input" type="password" placeholder="Yeni şifre..." /></label>`,
        async () => {
          const pw = $("#op-pw-input").value.trim();
          await api(`/api/operators/${b.dataset.resetOpPw}/password`, { method: "POST", body: { password: pw } });
          toast(`${b.dataset.opUser} şifresi sıfırlandı ve eski oturumlar sonlandırıldı`);
        }
      );
      $("#mp-confirm").textContent = "Şifreyi Sıfırla";
    }));
    $$("[data-del-op]").forEach((b) => b.addEventListener("click", async () => {
      await api(`/api/operators/${b.dataset.delOp}`, { method: "DELETE" });
      toast("Operatör silindi");
      loadStudents();
    }));
  }
}

async function loadSettings() {
  const res = await api("/api/settings");
  const s = res.settings;
  const isAdmin = state.operator?.role === "admin";
  const pinInput = $("#set-pin");
  pinInput.value = isAdmin ? (s.emergency_pin || "") : "";
  pinInput.disabled = !isAdmin;
  pinInput.placeholder = isAdmin ? "Acil yönetici PIN" : "Yalnızca Yönetici (Öğretmen) görüntüleyebilir";
  $("#set-watch-notice").value = s.screen_watch_notice_seconds || 3;
  $("#set-banned-apps").value = (s.banned_apps || []).join("\n");
  $("#set-allowed-wifis").value = (s.allowed_wifis || ["FATIH", "f@tih", "MEB"]).join("\n");
  $("#set-rules").value = (s.library_rules || []).join("\n");
  if ($("#set-announcement")) $("#set-announcement").value = s.school_announcement || "";
  if ($("#set-exempt-tools")) $("#set-exempt-tools").value = (s.tamper_exempt_tools || []).join("\n");
}

function connectWS() {
  if (!state.token) return;
  if (state.ws && (state.ws.readyState === WebSocket.OPEN || state.ws.readyState === WebSocket.CONNECTING)) return;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/admin?token=${encodeURIComponent(state.token)}`);
  state.ws = ws;
  ws.onopen = () => { $("#ws-status-text").textContent = "Çevrimiçi (Yerel LAN)"; };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "floor_snapshot") {
      state.pcs = msg.pcs;
      const incoming = msg.notifications || [];
      let hasNew = false;
      for (const n of incoming) {
        if (!state.seenNotifIds.has(n.id)) {
          state.seenNotifIds.add(n.id);
          hasNew = true;
        }
      }
      state.notifications = incoming;
      renderFloor();
      if (hasNew && incoming.length > 0) {
        playAlertBeep();
        openNotificationsModal();
      }
    } else if (msg.type === "pc_updated") {
      const idx = state.pcs.findIndex((p) => p.pc_id === msg.pc.pc_id);
      if (idx >= 0) state.pcs[idx] = msg.pc;
      else state.pcs.push(msg.pc);
      renderFloor();
      if (state.watchingPcId === msg.pc.pc_id) renderProcessesModal(msg.pc);
    } else if (msg.type === "pc_telemetry") {
      const pc = state.pcs.find((p) => p.pc_id === msg.pc_id);
      if (pc) {
        pc.online = msg.online !== false;
        if (msg.locked !== undefined) pc.locked = msg.locked;
        pc.cpu_pct = msg.cpu_pct;
        pc.ram_pct = msg.ram_pct;
        pc.wifi_ssid = msg.wifi_ssid || "";
        pc.visible_wifis = msg.visible_wifis || [];
        pc.processes = msg.processes || [];
        pc.last_seen = msg.last_seen || pc.last_seen;
        if (state.watchingPcId === pc.pc_id) renderProcessesModal(pc);
        if (state.selectedPcId === pc.pc_id) renderDrawer();
      }
    } else if (msg.type === "notification_new") {
      handleIncomingNotification(msg.notification, true);
    } else if (msg.type === "notification_resolved") {
      state.notifications = state.notifications.filter((n) => n.id !== msg.notification.id);
      renderTopbar();
      if (!$("#modal-notifs").classList.contains("hidden")) {
        if (state.notifications.length) openNotificationsModal();
        else $("#modal-notifs").classList.add("hidden");
      }
    } else if (msg.type === "screen_frame" && msg.pc_id === state.watchingPcId) {
      const img = $("#screen-img");
      img.src = `data:${msg.mime || "image/jpeg"};base64,${msg.data_b64}`;
      img.classList.remove("hidden");
      $("#screen-placeholder").classList.add("hidden");
    }
  };
  ws.onclose = () => {
    $("#ws-status-text").textContent = "Bağlanıyor...";
    state.ws = null;
    setTimeout(connectWS, 2000);
  };
}

// Safety sync only when WS is not open (otherwise WS pushes in <50ms)
setInterval(() => {
  if (!state.token || !state.operator) return;
  if (state.ws && state.ws.readyState === WebSocket.OPEN) return;
  refreshFloor(true).catch(() => {});
}, 4000);

setInterval(() => {
  const now = new Date();
  $("#top-clock").textContent = now.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  let dirty = false;
  for (const pc of state.pcs) {
    if (pc.session && pc.session.status === "active" && !pc.session.unlimited && pc.session.remaining_seconds > 0) {
      pc.session.remaining_seconds -= 1;
      dirty = true;
    }
  }
  if (dirty) renderFloor();
}, 1000);

function applyRoleUI() {
  const isAdmin = state.operator?.role === "admin";
  $$(".admin-only").forEach((el) => el.classList.toggle("hidden", !isAdmin));
  $("#op-name").textContent = state.operator.full_name;
  $("#op-role").textContent = isAdmin ? "Yönetici" : "Nöbetçi";
  $("#op-avatar").textContent = (state.operator.full_name || "A")[0].toUpperCase();
}

function logout() {
  localStorage.removeItem("aksu_token");
  state.token = "";
  state.operator = null;
  if (state.ws) state.ws.close();
  $("#app-shell").classList.add("hidden");
  $("#login-overlay").classList.remove("hidden");
}

async function boot() {
  if (!state.token) return;
  try {
    const res = await api("/api/auth/me");
    state.operator = res.operator;
    applyRoleUI();
    $("#login-overlay").classList.add("hidden");
    $("#app-shell").classList.remove("hidden");
    await refreshFloor();
    refreshWaitlistBadge();
    connectWS();
    // Daily mandatory training check for duty operators
    try {
      const tr = await api("/api/training/status");
      if (tr.required && window.AksuGuide) {
        window.AksuGuide.openDailyTraining(true);
      }
    } catch {}
  } catch {
    logout();
  }
}

window.__aksuCompleteTraining = async () => {
  await api("/api/training/complete", { method: "POST" });
  toast("Günlük nöbetçi eğitimi tamamlandı. İyi nöbetler!");
};

$("#btn-open-training")?.addEventListener("click", () => {
  window.AksuGuide?.openDailyTraining(false);
});

$("#btn-toggle-maintenance")?.addEventListener("click", () => {
  const pc = state.pcs.find((p) => p.pc_id === state.selectedPcId);
  if (!pc) return;
  if (pc.maintenance) {
    api(`/api/pcs/${pc.pc_id}/maintenance`, { method: "POST", body: { maintenance: false, note: "" } })
      .then(() => { toast(`${pc.pc_id} bakımdan çıkarıldı`); refreshFloor(); })
      .catch((e) => toast(e.message, true));
  } else {
    openPromptModal(
      `${pc.pc_id} — Arıza / Bakım Moduna Al`,
      `<label class="field"><span>Arıza / Bakım Notu</span><input id="maint-note" type="text" placeholder="Örn: Fare sol tık bozuk / Monitör kablosu gevşek" /></label>`,
      async () => {
        const note = $("#maint-note").value.trim();
        await api(`/api/pcs/${pc.pc_id}/maintenance`, { method: "POST", body: { maintenance: true, note } });
        toast(`${pc.pc_id} bakım moduna alındı`);
        await refreshFloor();
      }
    );
    $("#mp-confirm").textContent = "Bakıma Al";
  }
});

$("#btn-open-handover")?.addEventListener("click", async () => {
  let recentHtml = "";
  try {
    const h = await api("/api/handover?limit=5");
    if (h.checklists?.length) {
      recentHtml = `<div style="margin-top:8px;padding-top:8px;border-top:1px solid rgba(255,255,255,0.08);font-size:11.5px;">
        <div class="muted" style="margin-bottom:4px;">Son Devir-Teslim Kayıtları:</div>
        ${h.checklists.slice(0, 3).map((c) => `<div>• <strong>${esc(c.operator_name || c.operator_username)}</strong> (${esc(String(c.created_at).slice(0, 16).replace("T", " "))}) — ${c.peripherals_ok ? "Ekipman Tam" : "EKSİK"}${c.notes ? ` • ${esc(c.notes)}` : ""}</div>`).join("")}
      </div>`;
    }
  } catch {}
  openPromptModal(
    "Günlük Nöbetçi Devir-Teslim & Kapanış Kontrolü",
    `<label class="check-row"><input id="ho-periph" type="checkbox" checked /> Tüm masalarda fare, klavye ve kulaklıklar eksiksiz</label>
     <label class="check-row"><input id="ho-maint" type="checkbox" checked /> Arızalı PC varsa Bakım Moduna alındı</label>
     <label class="check-row"><input id="ho-clean" type="checkbox" checked /> Gün sonu temizliği / oturum kontrolleri yapıldı</label>
     <label class="field"><span>Nöbetçi Notu (opsiyonel)</span><input id="ho-notes" type="text" placeholder="Örn: PC-04 kulaklığı tamir bekliyor..." /></label>
     ${recentHtml}`,
    async () => {
      await api("/api/handover", {
        method: "POST",
        body: {
          peripherals_ok: $("#ho-periph").checked,
          maintenance_marked: $("#ho-maint").checked,
          cleanup_done: $("#ho-clean").checked,
          notes: $("#ho-notes").value.trim(),
        },
      });
      toast("Devir-teslim kontrol listesi kaydedildi!");
    }
  );
  $("#mp-confirm").textContent = "Kaydet ve Teslim Et";
});

async function refreshWaitlistBadge() {
  try {
    const res = await api("/api/waitlist");
    const cnt = (res.waitlist || []).length;
    const b = $("#waitlist-badge");
    if (b) {
      b.textContent = cnt;
      b.classList.toggle("hidden", cnt === 0);
    }
  } catch {}
}

async function openWaitlistModal() {
  const res = await api("/api/waitlist");
  const list = res.waitlist || [];
  const b = $("#waitlist-badge");
  if (b) { b.textContent = list.length; b.classList.toggle("hidden", list.length === 0); }
  const rows = list.length
    ? list.map((w, idx) => `
        <div class="proc-item">
          <span><strong>#${idx + 1} ${esc(w.student_name)}</strong> <small class="muted">${esc(w.class_name || "-")} • ${esc(w.student_no || "-")} • ${w.requested_minutes} dk</small></span>
          <div class="row-gap">
            <button type="button" class="btn btn-cyan btn-sm" data-seat-wl="${w.id}" data-wl-name="${esc(w.student_name)}" data-wl-no="${esc(w.student_no || '')}" data-wl-cls="${esc(w.class_name || '')}">Oturt →</button>
            <button type="button" class="btn btn-danger-outline btn-sm" data-del-wl="${w.id}">Çıkar</button>
          </div>
        </div>`).join("")
    : `<div class="muted" style="font-size:12px;">Sırada bekleyen öğrenci yok.</div>`;

  openPromptModal(
    "Salon Bekleme Sırası (Waitlist)",
    `<div style="display:flex;flex-direction:column;gap:6px;max-height:180px;overflow-y:auto;margin-bottom:8px;">${rows}</div>
     <div style="border-top:1px solid rgba(255,255,255,0.08);padding-top:10px;display:flex;flex-direction:column;gap:8px;">
       <div class="row-gap">
         <input id="wl-name" type="text" placeholder="Öğrenci Ad Soyad" style="flex:1;" />
         <input id="wl-no" type="text" placeholder="Okul No" style="width:90px;" />
         <input id="wl-cls" type="text" placeholder="Sınıf" style="width:70px;" />
       </div>
     </div>`,
    async () => {
      const name = $("#wl-name").value.trim();
      if (!name) return;
      await api("/api/waitlist", {
        method: "POST",
        body: { student_name: name, student_no: $("#wl-no").value.trim(), class_name: $("#wl-cls").value.trim(), requested_minutes: 40 },
      });
      toast(`${name} sıraya eklendi`);
      refreshWaitlistBadge();
    }
  );
  $("#mp-confirm").textContent = "Sıraya Ekle";
  $$("[data-seat-wl]").forEach((btn) => btn.addEventListener("click", async () => {
    const freePc = state.pcs.find((p) => getPcStatus(p) === "available");
    if (!freePc) { toast("Şu anda boş bilgisayar yok", true); return; }
    await api(`/api/waitlist/${btn.dataset.seatWl}`, { method: "DELETE" }).catch(() => {});
    refreshWaitlistBadge();
    $("#modal-prompt").classList.add("hidden");
    openSessionModal("start", freePc.pc_id);
    $("#ms-student-name").value = btn.dataset.wlName || "";
    $("#ms-student-no").value = btn.dataset.wlNo || "";
    $("#ms-student-class").value = btn.dataset.wlCls || "";
    toast(`${btn.dataset.wlName} için ${freePc.pc_id} hazırlandı`);
  }));
  $$("[data-del-wl]").forEach((btn) => btn.addEventListener("click", async () => {
    await api(`/api/waitlist/${btn.dataset.delWl}`, { method: "DELETE" });
    toast("Sıradan çıkarıldı");
    openWaitlistModal();
  }));
}
$("#btn-open-waitlist")?.addEventListener("click", openWaitlistModal);

// 1-Click Quick Extend Chips in Drawer
$$("[data-quick-ext]").forEach((btn) => btn.addEventListener("click", async () => {
  if (!state.selectedPcId) return;
  const mins = parseInt(btn.dataset.quickExt, 10) || 10;
  try {
    await api(`/api/pcs/${state.selectedPcId}/session/extend`, { method: "POST", body: { add_minutes: mins } });
    toast(`${state.selectedPcId} oturumuna +${mins} dk eklendi`);
    await refreshFloor();
  } catch (err) { toast(err.message, true); }
}));

// Global Keyboard Shortcuts (/ search, N new session, B notifications, W waitlist, H handover, Esc close)
document.addEventListener("keydown", (e) => {
  if (!state.operator) return;
  const tag = (e.target?.tagName || "").toLowerCase();
  if (tag === "input" || tag === "textarea" || tag === "select") {
    if (e.key === "Escape") e.target.blur();
    return;
  }
  if (e.key === "/") { e.preventDefault(); $("#floor-search")?.focus(); }
  else if (e.key.toLowerCase() === "n") { openSessionModal("start"); }
  else if (e.key.toLowerCase() === "b") { openNotificationsModal(); }
  else if (e.key.toLowerCase() === "w") { openWaitlistModal(); }
  else if (e.key.toLowerCase() === "h") { $("#btn-open-handover")?.click(); }
  else if (e.key === "Escape") {
    $$(".modal-backdrop:not(#modal-guide)").forEach((m) => m.classList.add("hidden"));
    state.selectedPcId = null;
    renderFloor();
  }
});

// Dropdown toggles
$("#btn-bulk-menu").addEventListener("click", (e) => { e.stopPropagation(); $("#bulk-menu").classList.toggle("hidden"); });
$("#btn-drawer-more").addEventListener("click", (e) => { e.stopPropagation(); $("#drawer-more-menu").classList.toggle("hidden"); });
document.addEventListener("click", () => {
  $("#bulk-menu").classList.add("hidden");
  $("#drawer-more-menu").classList.add("hidden");
});

// Grid / List toggle
$("#btn-view-grid").addEventListener("click", () => {
  $("#pc-grid").classList.remove("list-mode");
  $("#btn-view-grid").classList.add("active");
  $("#btn-view-list").classList.remove("active");
});
$("#btn-view-list").addEventListener("click", () => {
  $("#pc-grid").classList.add("list-mode");
  $("#btn-view-list").classList.add("active");
  $("#btn-view-grid").classList.remove("active");
});

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#login-error").classList.add("hidden");
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: $("#login-user").value, password: $("#login-pass").value }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || "Giriş başarısız");
    const data = await res.json();
    state.token = data.token;
    localStorage.setItem("aksu_token", data.token);
    await boot();
  } catch (err) {
    $("#login-error").textContent = err.message;
    $("#login-error").classList.remove("hidden");
  }
});

$("#btn-logout").addEventListener("click", logout);
$("#floor-search").addEventListener("input", renderFloor);
$("#floor-status-filter").addEventListener("change", renderFloor);

$$(".rail-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".rail-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const view = btn.dataset.view;
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
    const titles = { floor: "Canlı Salon", analytics: "Raporlar", students: "Öğrenciler", settings: "Ayarlar" };
    $("#topbar-view-title").textContent = titles[view];
    if (view === "analytics") loadAnalytics();
    if (view === "students") loadStudents();
    if (view === "settings") loadSettings();
  });
});

$("#btn-close-drawer").addEventListener("click", () => { state.selectedPcId = null; renderFloor(); });
$("#btn-open-start-modal").addEventListener("click", () => openSessionModal("start"));
$("#btn-drawer-start").addEventListener("click", () => openSessionModal("start", state.selectedPcId));
$("#btn-drawer-extend").addEventListener("click", () => openSessionModal("extend", state.selectedPcId));
$("#btn-notifications").addEventListener("click", openNotificationsModal);

$$(".modal-close").forEach((b) => b.addEventListener("click", () => b.closest(".modal-backdrop").classList.add("hidden")));

$$(".quick-tile").forEach((t) => t.addEventListener("click", () => {
  $$(".quick-tile").forEach((x) => x.classList.remove("active"));
  t.classList.add("active");
  $("#ms-custom-mins").value = "";
  state.selectedDuration = parseInt(t.dataset.mins, 10);
  updateSessionPreview();
}));
$("#ms-custom-mins").addEventListener("input", () => updateSessionPreview());

$("#ms-student-search").addEventListener("input", async (e) => {
  const q = e.target.value.trim();
  const box = $("#ms-student-results");
  if (q.length < 2) { box.classList.add("hidden"); return; }
  const res = await api(`/api/students?q=${encodeURIComponent(q)}&limit=8`);
  if (!res.students.length) { box.classList.add("hidden"); return; }
  box.innerHTML = res.students.map((s) => `<div class="auto-item" data-no="${esc(s.student_no)}" data-name="${esc(s.full_name)}" data-cls="${esc(s.class_name)}"><span>${esc(s.full_name)}</span><span class="muted">${esc(s.class_name)} • ${esc(s.student_no)}</span></div>`).join("");
  box.classList.remove("hidden");
  box.querySelectorAll(".auto-item").forEach((it) => it.addEventListener("click", () => {
    $("#ms-student-name").value = it.dataset.name;
    $("#ms-student-no").value = it.dataset.no;
    $("#ms-student-class").value = it.dataset.cls;
    box.classList.add("hidden");
  }));
});

$("#ms-confirm").addEventListener("click", async () => {
  const pcId = state.modalMode === "extend" ? state.selectedPcId : $("#ms-pc-select").value;
  const custom = parseInt($("#ms-custom-mins").value, 10);
  const mins = Number.isFinite(custom) && custom > 0 ? custom : state.selectedDuration;
  try {
    if (state.modalMode === "extend") {
      await api(`/api/pcs/${pcId}/session/extend`, { method: "POST", body: { add_minutes: Math.max(1, mins) } });
      toast(`${pcId} oturumuna +${mins} dk eklendi`);
    } else {
      await api(`/api/pcs/${pcId}/session/start`, {
        method: "POST",
        body: {
          student_name: $("#ms-student-name").value,
          student_no: $("#ms-student-no").value,
          class_name: $("#ms-student-class").value,
          duration_minutes: mins || 40,
          unlimited: mins === 0,
          notes: ($("#ms-notes")?.value || "").trim(),
        },
      });
      toast(`${pcId} oturumu başlatıldı`);
    }
    $("#modal-session").classList.add("hidden");
    state.selectedPcId = pcId;
    await refreshFloor();
  } catch (err) { toast(err.message, true); }
});

$("#btn-drawer-pause").addEventListener("click", async () => {
  await api(`/api/pcs/${state.selectedPcId}/session/pause`, { method: "POST" });
  toast("Oturum durumu güncellendi");
  await refreshFloor();
});

async function endSelectedSession() {
  if (!state.selectedPcId) return;
  await api(`/api/pcs/${state.selectedPcId}/session/end`, { method: "POST", body: { close_apps: true } });
  toast(`${state.selectedPcId} oturumu sonlandırıldı`);
  await refreshFloor();
}
$("#btn-drawer-end").addEventListener("click", endSelectedSession);
$("#btn-drawer-stop").addEventListener("click", endSelectedSession);

$("#btn-view-wifis").addEventListener("click", () => {
  const pc = state.pcs.find((p) => p.pc_id === state.selectedPcId);
  if (!pc) return;
  const list = pc.visible_wifis || [];
  const rows = list.length
    ? list.map((w) => `<div class="proc-item"><span><strong>${esc(w.ssid)}</strong> <small class="muted">${esc(w.auth || "")}</small></span><span class="text-cyan">${esc(w.signal || "-")}</span></div>`).join("")
    : `<div class="muted">Henüz Wi-Fi tarama verisi alınmadı (5 sn içinde güncellenir).</div>`;
  openPromptModal(
    `${pc.pc_id} — Açık Wi-Fi Ağları (Bağlı: ${pc.wifi_ssid || "Yok"})`,
    `<div style="display:flex;flex-direction:column;gap:6px;max-height:280px;overflow-y:auto;">${rows}</div>`,
    async () => {
      await api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: "disconnect_wifi" } });
      toast(`${pc.pc_id} Wi-Fi bağlantısını kes komutu gönderildi`);
    }
  );
  $("#mp-confirm").textContent = "Wi-Fi Bağlantısını Kes";
});

$("#btn-drawer-move").addEventListener("click", () => {
  const freePcs = state.pcs.filter((p) => !p.session && p.pc_id !== state.selectedPcId);
  if (!freePcs.length) { toast("Taşınacak boş bilgisayar yok", true); return; }
  openPromptModal(
    `${state.selectedPcId} — Başka PC'ye Taşı`,
    `<label class="field"><span>Hedef Boş Bilgisayar</span><select id="move-target" class="select-dark">${freePcs.map((p) => `<option value="${esc(p.pc_id)}">${esc(p.pc_id)}</option>`).join("")}</select></label>`,
    async () => {
      const target = $("#move-target").value;
      await api(`/api/pcs/${state.selectedPcId}/session/move`, { method: "POST", body: { target_pc_id: target } });
      toast(`Oturum ${target} bilgisayarına taşındı`);
      state.selectedPcId = target;
      await refreshFloor();
    }
  );
});

$("#btn-toggle-usb").addEventListener("click", async () => {
  const pc = state.pcs.find((p) => p.pc_id === state.selectedPcId);
  if (!pc) return;
  const next = !pc.usb_write_enabled;
  await api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: "usb_write", enabled: next, duration_minutes: 15 } });
  toast(next ? `${pc.pc_id} USB yazma izni 15 dk açıldı` : `${pc.pc_id} USB tekrar salt okunur yapıldı`);
  await refreshFloor();
});

$("#btn-dismiss-tamper").addEventListener("click", async () => {
  await api(`/api/pcs/${state.selectedPcId}/command`, { method: "POST", body: { action: "dismiss_tamper" } });
  toast("Müdahale alarmı kapatıldı");
  await refreshFloor();
});

$$(".cmd-btn").forEach((btn) => btn.addEventListener("click", async () => {
  const cmd = btn.dataset.cmd;
  const pc = state.pcs.find((p) => p.pc_id === state.selectedPcId);
  if (!pc) return;
  if (cmd === "message") {
    const tpls = [
      "Lütfen kütüphanede sessiz olalım.",
      "Süreniz dolmak üzere, çalışmalarınızı kaydedin.",
      "Lütfen nöbetçi masasına gelin.",
      "Kütüphane 10 dakika içinde kapanacaktır.",
    ];
    openPromptModal(
      `${pc.pc_id} — Mesaj Gönder`,
      `<div class="msg-templates">${tpls.map((t) => `<button type="button" class="msg-tpl-btn" data-tpl="${esc(t)}">${esc(t)}</button>`).join("")}</div>
       <label class="field"><span>Mesaj</span><textarea id="msg-body" rows="3" placeholder="Öğrenciye mesajınız..."></textarea></label>`,
      async () => {
        await api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: "message", title: "Nöbetçi Mesajı", body: $("#msg-body").value } });
        toast("Mesaj gönderildi");
      }
    );
    $$("[data-tpl]").forEach((b) => b.addEventListener("click", () => { $("#msg-body").value = b.dataset.tpl; }));
    return;
  }
  if (cmd === "screen_watch_start" || cmd === "remote_control_start" || cmd === "processes") {
    state.watchingPcId = pc.pc_id;
    $("#screen-modal-title").textContent = cmd === "processes"
      ? `${pc.pc_id} — Açık Uygulamalar & Anlık Ekran Görüntüsü`
      : cmd === "remote_control_start"
        ? `${pc.pc_id} — Uzaktan Ekran Kontrolü`
        : `${pc.pc_id} — Canlı Ekran & Uygulamalar`;
    $("#screen-img").classList.add("hidden");
    $("#screen-placeholder").classList.remove("hidden");
    renderProcessesModal(pc);
    $("#modal-screen").classList.remove("hidden");
    setRemoteControl(cmd === "remote_control_start");
    if (cmd === "screen_watch_start" || cmd === "remote_control_start") {
      api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: "screen_watch_start" } }).catch(() => {});
    } else {
      api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: "screen_snapshot" } }).catch(() => {});
    }
    return;
  }
  await api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: cmd } });
  toast(`${pc.pc_id} -> ${cmd} komutu gönderildi`);
  await refreshFloor();
}));

$("#btn-stop-screen").addEventListener("click", () => {
  const pid = state.watchingPcId;
  state.watchingPcId = null;
  stopVoiceTalk();
  setRemoteControl(false);
  // Instant 0ms UI close; send stop command in background
  $("#modal-screen").classList.add("hidden");
  if (pid) {
    api(`/api/pcs/${pid}/command`, { method: "POST", body: { action: "screen_watch_stop" } }).catch(() => {});
  }
});

function setRemoteControl(on) {
  state.remoteControlOn = Boolean(on && state.isDutyPc);
  const btn = $("#btn-remote-control");
  const img = $("#screen-img");
  if (btn) {
    btn.textContent = state.remoteControlOn ? "Uzaktan Kontrol: AÇIK" : "Uzaktan Kontrol: KAPALI";
    btn.classList.toggle("btn-cyan", state.remoteControlOn);
    btn.classList.toggle("btn-dark", !state.remoteControlOn);
  }
  if (img) {
    img.style.cursor = state.remoteControlOn ? "crosshair" : "default";
  }
}

$("#btn-remote-control").addEventListener("click", async () => {
  if (!state.isDutyPc || !state.watchingPcId) return;
  const next = !state.remoteControlOn;
  setRemoteControl(next);
  if (next) {
    // Ensure live screen streaming is active when controlling
    await api(`/api/pcs/${state.watchingPcId}/command`, { method: "POST", body: { action: "screen_watch_start" } }).catch(() => {});
    toast("Uzaktan ekran kontrolü AÇILDI — ekrana tıklayıp yazabilirsiniz.");
  } else {
    toast("Uzaktan ekran kontrolü kapatıldı.");
  }
});

function sendRemoteInput(payload) {
  if (!state.remoteControlOn || !state.watchingPcId || !state.ws || state.ws.readyState !== WebSocket.OPEN) return;
  state.ws.send(JSON.stringify({ type: "remote_input", pc_id: state.watchingPcId, ...payload }));
}

function imgNormCoords(ev) {
  const rect = $("#screen-img").getBoundingClientRect();
  if (!rect.width || !rect.height) return null;
  const x = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
  const y = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
  return { x, y };
}

let _lastMoveTs = 0;
const _screenImg = $("#screen-img");
_screenImg.addEventListener("mousemove", (ev) => {
  if (!state.remoteControlOn) return;
  const now = performance.now();
  if (now - _lastMoveTs < 75) return;
  _lastMoveTs = now;
  const pt = imgNormCoords(ev);
  if (pt) sendRemoteInput({ kind: "move", ...pt });
});
_screenImg.addEventListener("click", (ev) => {
  if (!state.remoteControlOn) return;
  ev.preventDefault();
  const pt = imgNormCoords(ev);
  if (pt) sendRemoteInput({ kind: "click", button: "left", ...pt });
});
_screenImg.addEventListener("dblclick", (ev) => {
  if (!state.remoteControlOn) return;
  ev.preventDefault();
  const pt = imgNormCoords(ev);
  if (pt) sendRemoteInput({ kind: "dblclick", ...pt });
});
_screenImg.addEventListener("contextmenu", (ev) => {
  if (!state.remoteControlOn) return;
  ev.preventDefault();
  const pt = imgNormCoords(ev);
  if (pt) sendRemoteInput({ kind: "click", button: "right", ...pt });
});
_screenImg.addEventListener("wheel", (ev) => {
  if (!state.remoteControlOn) return;
  ev.preventDefault();
  sendRemoteInput({ kind: "wheel", delta: ev.deltaY > 0 ? -120 : 120 });
}, { passive: false });

document.addEventListener("keydown", (ev) => {
  if (!state.remoteControlOn || $("#modal-screen").classList.contains("hidden")) return;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
  if (["Shift", "Control", "Alt", "Meta"].includes(ev.key)) return;
  ev.preventDefault();
  sendRemoteInput({ kind: "key", key: ev.key, ctrl: ev.ctrlKey, alt: ev.altKey });
});

// ---- Live Voice Broadcast (16kHz Mono PCM WAV chunks over WS) ----
function encodeWav16k(float32Buf, inputRate) {
  const ratio = inputRate / 16000;
  const outLen = Math.max(1, Math.floor(float32Buf.length / ratio));
  const pcm = new Int16Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const s = Math.max(-1, Math.min(1, float32Buf[Math.floor(i * ratio)] || 0));
    pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  const buf = new ArrayBuffer(44 + pcm.length * 2);
  const v = new DataView(buf);
  const wStr = (off, s) => { for (let i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)); };
  wStr(0, "RIFF"); v.setUint32(4, 36 + pcm.length * 2, true); wStr(8, "WAVE");
  wStr(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, 16000, true); v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  wStr(36, "data"); v.setUint32(40, pcm.length * 2, true);
  for (let i = 0; i < pcm.length; i++) v.setInt16(44 + i * 2, pcm[i], true);
  let bin = "";
  const bytes = new Uint8Array(buf);
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}

function stopVoiceTalk() {
  state.voiceTalkOn = false;
  if (state.voiceStream) {
    state.voiceStream.getTracks().forEach((t) => t.stop());
    state.voiceStream = null;
  }
  if (state.voiceCtx) {
    state.voiceCtx.close().catch(() => {});
    state.voiceCtx = null;
  }
  const btn = $("#btn-voice-talk");
  if (btn) {
    btn.textContent = "Sesli Konuş: KAPALI";
    btn.classList.remove("btn-cyan");
    btn.classList.add("btn-dark");
  }
}

$("#btn-voice-talk").addEventListener("click", async () => {
  if (!state.isDutyPc || !state.watchingPcId) return;
  if (state.voiceTalkOn) {
    stopVoiceTalk();
    toast("Sesli yayın durduruldu.");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    let acc = [];
    let accLen = 0;
    const chunkSamples = Math.floor(ctx.sampleRate * 0.45);
    proc.onaudioprocess = (e) => {
      if (!state.voiceTalkOn || !state.watchingPcId || !state.ws || state.ws.readyState !== WebSocket.OPEN) return;
      const ch = new Float32Array(e.inputBuffer.getChannelData(0));
      acc.push(ch);
      accLen += ch.length;
      if (accLen >= chunkSamples) {
        const merged = new Float32Array(accLen);
        let off = 0;
        for (const a of acc) { merged.set(a, off); off += a.length; }
        acc = []; accLen = 0;
        const wavB64 = encodeWav16k(merged, ctx.sampleRate);
        state.ws.send(JSON.stringify({ type: "voice_audio", pc_id: state.watchingPcId, wav_b64: wavB64 }));
      }
    };
    src.connect(proc);
    proc.connect(ctx.destination);
    state.voiceStream = stream;
    state.voiceCtx = ctx;
    state.voiceTalkOn = true;
    const btn = $("#btn-voice-talk");
    btn.textContent = "Sesli Konuş: CANLI ●";
    btn.classList.remove("btn-dark");
    btn.classList.add("btn-cyan");
    toast(`${state.watchingPcId} hoparlörüne canlı sesli yayın başladı!`);
  } catch (err) {
    toast("Mikrofon açılamadı: " + (err.message || err), true);
  }
});

// ---- Local Duty PC Capabilities & Passwordless Duty Login ----
async function initLocalCapabilities() {
  try {
    const res = await fetch("/api/auth/local-capabilities");
    if (!res.ok) return;
    const cap = await res.json();
    state.isDutyPc = Boolean(cap.is_duty_pc);
    $("#btn-duty-quick-login").classList.toggle("hidden", !state.isDutyPc);
    $("#btn-remote-control").classList.toggle("hidden", !state.isDutyPc);
    $("#btn-voice-talk").classList.toggle("hidden", !state.isDutyPc);
    $("#btn-drawer-control").classList.toggle("hidden", !state.isDutyPc);
  } catch { /* ignore */ }
}

$("#btn-duty-quick-login").addEventListener("click", async () => {
  $("#login-error").classList.add("hidden");
  try {
    const res = await fetch("/api/auth/duty-local", { method: "POST" });
    if (!res.ok) throw new Error((await res.json()).detail || "Şifresiz giriş başarısız");
    const data = await res.json();
    state.token = data.token;
    localStorage.setItem("aksu_token", data.token);
    await boot();
  } catch (err) {
    $("#login-error").textContent = err.message;
    $("#login-error").classList.remove("hidden");
  }
});

$("#btn-broadcast").addEventListener("click", () => {
  const tpls = [
    "Kütüphane 10 dakika içinde kapanacaktır. Lütfen çalışmalarınızı kaydedin.",
    "Lütfen kütüphane sessizliğine özen gösterelim.",
    "Ders zili çaldı — oturumlar 5 dakika içinde kilitlenecektir.",
    "Çıkarken kulaklık ve sandalyelerinizi düzenli bırakın.",
  ];
  openPromptModal(
    "Tüm Bilgisayarlara Duyuru",
    `<div class="msg-templates">${tpls.map((t) => `<button type="button" class="msg-tpl-btn" data-bc-tpl="${esc(t)}">${esc(t)}</button>`).join("")}</div>
     <label class="field"><span>Duyuru Metni</span><textarea id="bc-body" rows="3" placeholder="Örn: Kütüphane 5 dakika sonra kapanacaktır."></textarea></label>`,
    async () => {
      await api("/api/pcs/bulk", { method: "POST", body: { action: "broadcast_message", title: "Kütüphane Duyurusu", body: $("#bc-body").value, level: "warning" } });
      toast("Toplu duyuru tüm PC'lere gönderildi");
    }
  );
  $$("[data-bc-tpl]").forEach((b) => b.addEventListener("click", () => { $("#bc-body").value = b.dataset.bcTpl; }));
});
$("#btn-bulk-wol").addEventListener("click", async () => { await api("/api/pcs/bulk", { method: "POST", body: { action: "wol_all" } }); toast("Tüm PC'lere Wake-on-LAN paketi gönderildi"); });
$("#btn-bulk-cleanup").addEventListener("click", async () => { await api("/api/pcs/bulk", { method: "POST", body: { action: "cleanup_all" } }); toast("Tüm PC'lere gün sonu temizliği komutu gönderildi"); });
$("#btn-bulk-shutdown").addEventListener("click", async () => { await api("/api/pcs/bulk", { method: "POST", body: { action: "shutdown_all" } }); toast("Tüm PC'lere kapatma komutu gönderildi"); });

$("#student-search").addEventListener("input", loadStudents);
$("#add-student-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/students", {
    method: "POST",
    body: {
      student_no: $("#new-st-no").value,
      full_name: $("#new-st-name").value,
      class_name: $("#new-st-class").value,
      password: $("#new-st-pass").value,
    },
  });
  e.target.reset();
  toast("Öğrenci kaydedildi");
  loadStudents();
});

$("#xls-import-input").addEventListener("change", async (e) => {
  const files = Array.from(e.target.files || []);
  if (!files.length) return;
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f));
  try {
    const res = await api("/api/students/import", { method: "POST", body: fd });
    const box = $("#import-result");
    const pwPart = (res.files || []).reduce((acc, f) => acc + (f.passwords_set || 0), 0);
    box.textContent = `İçe aktarma tamamlandı: ${res.added} yeni, ${res.updated} güncellenen öğrenci${pwPart ? `, ${pwPart} şifre tanımlandı` : ""} (${files.length} dosya).`;
    box.classList.remove("hidden");
    loadStudents();
  } catch (err) { toast(err.message, true); }
});

$("#add-op-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/operators", { method: "POST", body: { username: $("#new-op-user").value, full_name: $("#new-op-name").value, role: $("#new-op-role").value, password: $("#new-op-pass").value } });
    e.target.reset();
    toast("Operatör eklendi");
    loadStudents();
  } catch (err) { toast(err.message, true); }
});

$("#settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/settings", {
    method: "PUT",
    body: {
      emergency_pin: $("#set-pin").value.trim(),
      screen_watch_notice_seconds: parseInt($("#set-watch-notice").value, 10) || 3,
      banned_apps: $("#set-banned-apps").value.split("\n").map((x) => x.trim()).filter(Boolean),
      allowed_wifis: $("#set-allowed-wifis").value.split("\n").map((x) => x.trim()).filter(Boolean),
      library_rules: $("#set-rules").value.split("\n").map((x) => x.trim()).filter(Boolean),
      school_announcement: $("#set-announcement") ? $("#set-announcement").value.trim() : "",
      tamper_exempt_tools: $("#set-exempt-tools") ? $("#set-exempt-tools").value.split("\n").map((x) => x.trim()).filter(Boolean) : [],
    },
  });
  toast("Ayarlar kaydedildi ve bağlı tüm PC'lere iletildi");
});

async function downloadReport(fmt) {
  try {
    const res = await fetch(`/api/reports/export?format=${encodeURIComponent(fmt)}`, {
      headers: state.token ? { Authorization: `Bearer ${state.token}` } : {},
    });
    if (res.status === 401) {
      logout();
      return;
    }
    if (!res.ok) throw new Error(`Rapor indirilemedi (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = fmt === "pdf" ? "aksu-kutuphane-rapor.pdf" : "aksu-kutuphane-rapor.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  } catch (err) {
    toast(err.message || "Rapor indirilemedi", true);
  }
}
$("#btn-export-csv").addEventListener("click", () => downloadReport("csv"));
$("#btn-export-pdf").addEventListener("click", () => downloadReport("pdf"));

initLocalCapabilities();
boot();
