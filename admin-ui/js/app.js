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
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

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
    if (filt !== "all" && st !== filt) continue;

    const isSel = state.selectedPcId === pc.pc_id;
    const badgeSvg = st === "active" ? SVG.play : st === "available" ? SVG.plus : st === "paused" ? SVG.pause : SVG.wifiOff;

    let bodyHtml = "";
    if (st === "available") {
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
          <span class="pc-user-cell truncate">${SVG.user}<span class="truncate">${pc.session.student_name}</span></span>
          <span class="pc-tag ${pc.usb_write_enabled ? "usb" : ""}">${pc.usb_write_enabled ? "USB" : (pc.session.class_name || "MTAL")}</span>
        </div>
      `;
    }

    cards.push(`
      <div class="pc-card ${st} ${isSel ? "selected" : ""} ${pc.tamper_active ? "tamper" : ""}" data-pc="${pc.pc_id}">
        <div class="pc-card-top">
          <span class="pc-name">${pc.pc_id}</span>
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
  const dotCls = st === "active" ? "green" : st === "paused" ? "amber" : st === "available" ? "cyan" : "red";
  const stLabel = st === "active" ? "Aktif Oturum" : st === "paused" ? "Duraklatıldı" : st === "available" ? "Boş (Hazır)" : "Bağlantı Koptu";
  stLine.innerHTML = `<i class="dot ${dotCls}"></i> ${stLabel}`;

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
  $("#ms-pc-select").innerHTML = state.pcs.map((p) => `<option value="${p.pc_id}" ${p.pc_id === targetPc ? "selected" : ""}>${p.pc_id} (${p.session ? "Dolu" : "Boş"})</option>`).join("");
  $("#ms-pc-select-wrap").classList.toggle("hidden", mode === "extend");
  $("#ms-student-section").classList.toggle("hidden", mode === "extend");
  $("#ms-confirm").textContent = mode === "extend" ? "✓ Süreyi Ekle" : "✓ Onayla ve Başlat";

  if (mode === "start") {
    $("#ms-student-search").value = "";
    $("#ms-student-name").value = "";
    $("#ms-student-no").value = "";
    $("#ms-student-class").value = "";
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
    list.innerHTML = state.notifications.map((n) => `
      <div class="notif-card ${n.severity === "critical" ? "critical" : ""}">
        <div class="row-between">
          <span class="notif-tag">${n.type}</span>
          <span class="muted">${fmtClock(n.created_at)}</span>
        </div>
        <strong>${n.title}</strong>
        <div class="muted">${n.detail || ""}</div>
        <div class="notif-actions">
          ${n.type === "tamper_alert"
            ? `<button class="btn btn-danger btn-sm" data-resolve="${n.id}" data-dec="dismissed">Alarmı Kapat</button>`
            : `<button class="btn btn-dark btn-sm" data-resolve="${n.id}" data-dec="rejected">Reddet</button>
               <button class="btn btn-cyan btn-sm" data-resolve="${n.id}" data-dec="approved">Onayla</button>`}
        </div>
      </div>
    `).join("");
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
      <span class="truncate"><strong>${pr.name}</strong> ${pr.title ? `— ${pr.title}` : ""}</span>
      <button class="btn btn-danger-outline btn-sm" data-kill-pid="${pr.pid}" data-kill-name="${pr.name}">Kapat</button>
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

async function refreshFloor() {
  const [pcsRes, notifRes] = await Promise.all([api("/api/pcs"), api("/api/notifications?status=pending")]);
  state.pcs = pcsRes.pcs;
  state.notifications = notifRes.notifications;
  renderFloor();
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
        <div class="row-between"><span>${i[labelKey]}</span><strong>${i.sessions} oturum</strong></div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.round((i.sessions / max) * 100)}%"></div></div>
      </div>
    `).join("") : `<div class="muted">Henüz veri yok.</div>`;
  };
  renderBars($("#chart-classes"), sum.top_classes, "class_name");
  renderBars($("#chart-pcs"), sum.by_pc, "pc_id");

  $("#logs-table tbody").innerHTML = logs.logs.slice(0, 60).map((l) => `
    <tr>
      <td>${l.created_at.replace("T", " ")}</td>
      <td class="sev-${l.severity}">${l.severity.toUpperCase()}</td>
      <td>${l.pc_id || "-"}</td>
      <td>${l.operator_username}</td>
      <td>${l.student_name || "-"}</td>
      <td>${l.message}</td>
    </tr>
  `).join("");
}

async function loadStudents() {
  const q = $("#student-search").value || "";
  const res = await api(`/api/students?q=${encodeURIComponent(q)}&limit=200`);
  $("#students-table tbody").innerHTML = res.students.map((s) => `
    <tr><td>${s.student_no}</td><td>${s.full_name}</td><td>${s.class_name}</td></tr>
  `).join("") || `<tr><td colspan="3" class="muted">Kayıtlı öğrenci yok.</td></tr>`;

  if (state.operator?.role === "admin") {
    const ops = await api("/api/operators");
    $("#operators-table tbody").innerHTML = ops.operators.map((o) => `
      <tr>
        <td>${o.username}</td><td>${o.full_name}</td><td>${o.role === "admin" ? "Yönetici" : "Nöbetçi"}</td>
        <td>${o.username !== "ogretmen" ? `<button class="btn btn-danger-outline btn-sm" data-del-op="${o.id}">Sil</button>` : ""}</td>
      </tr>
    `).join("");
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
  $("#set-pin").value = s.emergency_pin || "2026";
  $("#set-watch-notice").value = s.screen_watch_notice_seconds || 3;
  $("#set-banned-apps").value = (s.banned_apps || []).join("\n");
  $("#set-rules").value = (s.library_rules || []).join("\n");
}

function connectWS() {
  if (!state.token) return;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/admin?token=${encodeURIComponent(state.token)}`);
  state.ws = ws;
  ws.onopen = () => { $("#ws-status-text").textContent = "Çevrimiçi"; };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "floor_snapshot") {
      state.pcs = msg.pcs;
      state.notifications = msg.notifications;
      renderFloor();
    } else if (msg.type === "pc_updated") {
      const idx = state.pcs.findIndex((p) => p.pc_id === msg.pc.pc_id);
      if (idx >= 0) state.pcs[idx] = msg.pc;
      else state.pcs.push(msg.pc);
      renderFloor();
      if (state.watchingPcId === msg.pc.pc_id) renderProcessesModal(msg.pc);
    } else if (msg.type === "notification_new") {
      state.notifications.unshift(msg.notification);
      renderTopbar();
      toast(msg.notification.title, msg.notification.severity === "critical");
    } else if (msg.type === "notification_resolved") {
      state.notifications = state.notifications.filter((n) => n.id !== msg.notification.id);
      renderTopbar();
    } else if (msg.type === "screen_frame" && msg.pc_id === state.watchingPcId) {
      const img = $("#screen-img");
      img.src = `data:${msg.mime || "image/jpeg"};base64,${msg.data_b64}`;
      img.classList.remove("hidden");
      $("#screen-placeholder").classList.add("hidden");
    }
  };
  ws.onclose = () => {
    $("#ws-status-text").textContent = "Bağlanıyor...";
    setTimeout(connectWS, 3000);
  };
}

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
    connectWS();
  } catch {
    logout();
  }
}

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
  box.innerHTML = res.students.map((s) => `<div class="auto-item" data-no="${s.student_no}" data-name="${s.full_name}" data-cls="${s.class_name}"><span>${s.full_name}</span><span class="muted">${s.class_name} • ${s.student_no}</span></div>`).join("");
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

$("#btn-drawer-end").addEventListener("click", async () => {
  await api(`/api/pcs/${state.selectedPcId}/session/end`, { method: "POST", body: { close_apps: true } });
  toast(`${state.selectedPcId} oturumu sonlandırıldı`);
  await refreshFloor();
});

$("#btn-drawer-move").addEventListener("click", () => {
  const freePcs = state.pcs.filter((p) => !p.session && p.pc_id !== state.selectedPcId);
  if (!freePcs.length) { toast("Taşınacak boş bilgisayar yok", true); return; }
  openPromptModal(
    `${state.selectedPcId} — Başka PC'ye Taşı`,
    `<label class="field"><span>Hedef Boş Bilgisayar</span><select id="move-target" class="select-dark">${freePcs.map((p) => `<option value="${p.pc_id}">${p.pc_id}</option>`).join("")}</select></label>`,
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
    openPromptModal(`${pc.pc_id} — Mesaj Gönder`, `<label class="field"><span>Mesaj</span><textarea id="msg-body" rows="3" placeholder="Öğrenciye mesajınız..."></textarea></label>`, async () => {
      await api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: "message", title: "Nöbetçi Mesajı", body: $("#msg-body").value } });
      toast("Mesaj gönderildi");
    });
    return;
  }
  if (cmd === "screen_watch_start" || cmd === "processes") {
    state.watchingPcId = pc.pc_id;
    $("#screen-modal-title").textContent = `${pc.pc_id} — Canlı Ekran & Uygulamalar`;
    $("#screen-img").classList.add("hidden");
    $("#screen-placeholder").classList.remove("hidden");
    renderProcessesModal(pc);
    $("#modal-screen").classList.remove("hidden");
    if (cmd === "screen_watch_start") {
      await api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: "screen_watch_start" } });
    }
    return;
  }
  await api(`/api/pcs/${pc.pc_id}/command`, { method: "POST", body: { action: cmd } });
  toast(`${pc.pc_id} -> ${cmd} komutu gönderildi`);
  await refreshFloor();
}));

$("#btn-stop-screen").addEventListener("click", async () => {
  if (state.watchingPcId) {
    await api(`/api/pcs/${state.watchingPcId}/command`, { method: "POST", body: { action: "screen_watch_stop" } }).catch(() => {});
  }
  state.watchingPcId = null;
  $("#modal-screen").classList.add("hidden");
});

$("#btn-broadcast").addEventListener("click", () => {
  openPromptModal("Tüm Bilgisayarlara Duyuru", `<label class="field"><span>Duyuru Metni</span><textarea id="bc-body" rows="3" placeholder="Örn: Kütüphane 5 dakika sonra kapanacaktır."></textarea></label>`, async () => {
    await api("/api/pcs/bulk", { method: "POST", body: { action: "broadcast_message", title: "Kütüphane Duyurusu", body: $("#bc-body").value, level: "warning" } });
    toast("Toplu duyuru tüm PC'lere gönderildi");
  });
});
$("#btn-bulk-wol").addEventListener("click", async () => { await api("/api/pcs/bulk", { method: "POST", body: { action: "wol_all" } }); toast("Tüm PC'lere Wake-on-LAN paketi gönderildi"); });
$("#btn-bulk-cleanup").addEventListener("click", async () => { await api("/api/pcs/bulk", { method: "POST", body: { action: "cleanup_all" } }); toast("Tüm PC'lere gün sonu temizliği komutu gönderildi"); });
$("#btn-bulk-shutdown").addEventListener("click", async () => { await api("/api/pcs/bulk", { method: "POST", body: { action: "shutdown_all" } }); toast("Tüm PC'lere kapatma komutu gönderildi"); });

$("#student-search").addEventListener("input", loadStudents);
$("#add-student-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/students", { method: "POST", body: { student_no: $("#new-st-no").value, full_name: $("#new-st-name").value, class_name: $("#new-st-class").value } });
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
    box.textContent = `İçe aktarma tamamlandı: ${res.added} yeni, ${res.updated} güncellenen öğrenci (${files.length} dosya).`;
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
      library_rules: $("#set-rules").value.split("\n").map((x) => x.trim()).filter(Boolean),
    },
  });
  toast("Ayarlar kaydedildi ve bağlı tüm PC'lere iletildi");
});

function downloadReport(fmt) {
  window.open(`/api/reports/export?format=${fmt}&token=${encodeURIComponent(state.token)}`, "_blank");
}
$("#btn-export-csv").addEventListener("click", () => downloadReport("csv"));
$("#btn-export-pdf").addEventListener("click", () => downloadReport("pdf"));

boot();
