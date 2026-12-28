from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .auth import (
    check_login_rate_limit,
    clear_login_failures,
    create_token,
    decode_token,
    get_current_operator,
    record_login_failure,
    require_admin,
    verify_password,
)
from .config import ADMIN_UI_DIR, AGENT_SECRET, CRON_SECRET, SCHOOL_NAME, TOKEN_SECRET

_log = logging.getLogger("aksu.api")
from .db import Database, VAULT_MAX_FILE_BYTES, VAULT_MAX_TOTAL_BYTES
from .importers import parse_student_file
from .reports import export_sessions_csv, export_sessions_pdf, get_analytics_summary
from .school_feed import get_school_news
from .wol import send_wol
from .ws_hub import Hub


class LoginRequest(BaseModel):
    username: str
    password: str


class StartSessionRequest(BaseModel):
    student_id: Optional[int] = None
    student_no: str = ""
    student_name: str = ""
    class_name: str = ""
    duration_minutes: int = 40
    unlimited: bool = False
    notes: str = ""


class ExtendSessionRequest(BaseModel):
    add_minutes: int = 40


class MoveSessionRequest(BaseModel):
    target_pc_id: str


class EndSessionRequest(BaseModel):
    close_apps: bool = True
    reason: str = "Nöbetçi oturumu sonlandırdı"


class PcCommandRequest(BaseModel):
    action: str
    title: str = "Nöbetçi Duyurusu"
    body: str = ""
    level: str = "info"
    pid: Optional[int] = None
    process_name: str = ""
    enabled: bool = True
    duration_minutes: int = 15


class BulkCommandRequest(BaseModel):
    action: str
    title: str = "Kütüphane Duyurusu"
    body: str = ""
    level: str = "info"


class ResolveNotificationRequest(BaseModel):
    decision: str  # approved | rejected | dismissed
    duration_minutes: int = 40


class StudentCreateRequest(BaseModel):
    student_no: str
    full_name: str
    class_name: str = ""
    password: str = ""


class StudentPasswordRequest(BaseModel):
    password: str


class BanStudentRequest(BaseModel):
    days: int = 3
    reason: str = "Kütüphane kural ihlali"


class MaintenanceRequest(BaseModel):
    maintenance: bool = True
    note: str = ""


class HandoverRequest(BaseModel):
    peripherals_ok: bool = True
    maintenance_marked: bool = True
    cleanup_done: bool = True
    notes: str = ""


class WaitlistCreateRequest(BaseModel):
    student_no: str = ""
    student_name: str
    class_name: str = ""
    requested_minutes: int = 40


class VaultPruneItem(BaseModel):
    folder: str
    rel_path: str


class VaultPruneRequest(BaseModel):
    pc_id: str
    session_id: int
    keep: List[VaultPruneItem] = []


class OperatorCreateRequest(BaseModel):
    username: str
    full_name: str
    role: str = "duty"
    password: str


def create_app(db_path: Optional[str] = None) -> FastAPI:
    db = Database(db_path)  # type: ignore[arg-type]
    hub = Hub(db)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if TOKEN_SECRET == "aksu-mtal-kutuphane-dev-secret-2026":
            _log.warning("SECURITY: AKSU_TOKEN_SECRET varsayilan gelistirme degerinde. Uretimde degistirin.")
        if AGENT_SECRET == "aksu-agent-shared-key-2026":
            _log.warning("SECURITY: AKSU_AGENT_SECRET varsayilan gelistirme degerinde. Uretimde degistirin.")
        await hub.start()
        yield
        await hub.stop()

    app = FastAPI(title=f"{SCHOOL_NAME} - Kütüphane Nöbetçi API", version="1.0.0", lifespan=lifespan)
    app.state.db = db
    app.state.hub = hub

    cors_env = os.environ.get("AKSU_CORS_ORIGINS", "").strip()
    cors_origins = [o.strip() for o in cors_env.split(",") if o.strip()] if cors_env else ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=bool(cors_env),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "connect-src 'self' ws: wss:; "
            "frame-ancestors 'none'; "
            "base-uri 'self'"
        )
        return resp

    # ---------- Auth ----------
    def _verify_recovery_admin(uname: str, password: str) -> Optional[Dict[str, Any]]:
        """Transparent env-based Break-Glass recovery admin (never stored in DB or Git)."""
        rec_user = os.environ.get("AKSU_RECOVERY_USER", "kurtarma").strip().lower()
        rec_hash = os.environ.get("AKSU_RECOVERY_PASS_HASH", "").strip()
        rec_pass = os.environ.get("AKSU_RECOVERY_PASS", "").strip()
        if not (rec_hash or rec_pass) or uname != rec_user:
            return None
        ok = False
        if rec_hash:
            ok = verify_password(password, rec_hash)
        elif rec_pass:
            ok = hmac.compare_digest(password, rec_pass)
        if not ok:
            return None
        return {
            "id": 0,
            "username": rec_user,
            "full_name": "Sistem Kurtarma Yöneticisi",
            "role": "admin",
            "is_recovery": True,
        }

    @app.post("/api/auth/login")
    async def login(req: LoginRequest, request: Request):
        uname = req.username.strip().lower()
        client_ip = request.client.host if request.client else "unknown"
        rl_key = f"{uname}:{client_ip}"
        check_login_rate_limit(rl_key)

        rec = _verify_recovery_admin(uname, req.password)
        if rec:
            clear_login_failures(rl_key)
            token = create_token(rec)
            db.add_log(
                "recovery_admin_login",
                f"Break-Glass Kurtarma Yöneticisi ({rec['username']}) giriş yaptı (IP: {client_ip})",
                operator_username=rec["username"],
                severity="warning",
            )
            return {"token": token, "operator": rec}

        op = db.get_operator_by_username(uname)
        if not op or not verify_password(req.password, op["password_hash"]):
            record_login_failure(rl_key)
            raise HTTPException(status_code=401, detail="Kullanıcı adı veya şifre hatalı")
        clear_login_failures(rl_key)
        token = create_token({
            "id": op["id"],
            "username": op["username"],
            "full_name": op["full_name"],
            "role": op["role"],
            "tv": int(op.get("token_version") or 1),
        })
        db.add_log("operator_login", f"{op['full_name']} ({op['role']}) giriş yaptı", operator_username=op["username"])
        return {
            "token": token,
            "operator": {"id": op["id"], "username": op["username"], "full_name": op["full_name"], "role": op["role"]},
        }

    def _is_local_duty_host(host: str) -> bool:
        return (host or "").strip().lower() in ("127.0.0.1", "::1", "localhost")

    @app.get("/api/auth/local-capabilities")
    async def local_capabilities(request: Request):
        host = request.client.host if request.client else ""
        is_local = _is_local_duty_host(host)
        return {"is_duty_pc": is_local, "remote_control": is_local, "voice_broadcast": is_local}

    @app.post("/api/auth/duty-local")
    async def duty_local_login(request: Request):
        host = request.client.host if request.client else ""
        if not _is_local_duty_host(host):
            raise HTTPException(status_code=403, detail="Şifresiz nöbetçi girişi yalnızca nöbetçi bilgisayarından yapılabilir.")
        op = db.get_operator_by_username("nobetci")
        if not op or not op["active"]:
            raise HTTPException(status_code=404, detail="Nöbetçi hesabı bulunamadı.")
        token = create_token({
            "id": op["id"],
            "username": op["username"],
            "sub": op["username"],
            "role": op["role"],
            "full_name": op["full_name"],
            "tv": int(op.get("token_version") or 1),
        })
        db.add_log("login", f"{op['full_name']} yerel şifresiz nöbetçi girişi yaptı", operator_username=op["username"])
        return {
            "token": token,
            "operator": {"id": op["id"], "username": op["username"], "full_name": op["full_name"], "role": op["role"]},
        }

    @app.get("/api/auth/me")
    async def me(operator: Dict[str, Any] = Depends(get_current_operator)):
        return {"operator": operator, "school_name": SCHOOL_NAME}

    @app.get("/api/training/status")
    async def training_status(operator: Dict[str, Any] = Depends(get_current_operator)):
        st = db.get_training_status_today(operator["username"])
        return {
            "required": operator.get("role") == "duty" and not st["completed_today"],
            **st,
        }

    @app.post("/api/training/complete")
    async def training_complete(operator: Dict[str, Any] = Depends(get_current_operator)):
        st = db.record_training_completed(operator["username"], operator.get("full_name", ""))
        return {"ok": True, "required": False, **st}

    # ---------- PCs & Sessions ----------
    @app.get("/api/pcs")
    async def list_pcs(_op: Dict[str, Any] = Depends(get_current_operator)):
        return {"pcs": [hub.enrich_pc(p) for p in db.list_pcs()]}

    @app.post("/api/pcs/{pc_id}/session/start")
    async def start_session(pc_id: str, req: StartSessionRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        pc = db.get_pc(pc_id)
        if not pc:
            raise HTTPException(status_code=404, detail="Bilgisayar bulunamadı")
        if pc.get("maintenance"):
            raise HTTPException(
                status_code=400,
                detail=f"{pc_id} şu anda arıza/bakım modunda ({pc.get('maintenance_note') or 'Bakımda'}). Oturum açmadan önce bakımdan çıkarın.",
            )

        student_name = req.student_name.strip()
        student_no = req.student_no.strip()
        class_name = req.class_name.strip()
        student_id = req.student_id

        if student_no and not student_name:
            found = db.get_student_by_no(student_no)
            if found:
                student_id = found["id"]
                student_name = found["full_name"]
                class_name = class_name or found["class_name"]

        if not student_name:
            raise HTTPException(status_code=400, detail="Öğrenci adı veya okul numarası gereklidir")

        is_admin = op.get("role") == "admin"
        existing_student = db.get_student_by_no(student_no) if student_no else None
        if existing_student and db._is_ban_active(existing_student.get("banned_until")):
            until_str = str(existing_student.get("banned_until") or "")[:16].replace("T", " ")
            raise HTTPException(
                status_code=403,
                detail=f"Bu öğrenci {until_str} tarihine kadar kütüphaneden yasaklıdır ({existing_student.get('ban_reason') or 'Kural ihlali'}). Yasağı yalnızca öğretmen kaldırabilir.",
            )
        if not is_admin and existing_student and existing_student.get("password_hash"):
            raise HTTPException(
                status_code=403,
                detail="Bu öğrencinin şifresi tanımlı! Güvenlik gereği şifreli öğrenci adına nöbetçi manuel oturum açamaz; öğrenci kilit ekranından kendi şifresiyle talep göndermelidir.",
            )

        auth_method = "admin_override" if is_admin else "duty_guest"
        eff_unlimited = bool(req.unlimited) if is_admin else False
        eff_minutes = int(req.duration_minutes) if is_admin else min(40, max(1, int(req.duration_minutes or 40)))

        # Save manual entry to student list if student_no provided
        if student_no:
            saved = db.upsert_student(student_no, student_name, class_name)
            student_id = saved["id"]

        sess = db.start_session(
            pc_id=pc_id,
            student_name=student_name,
            student_no=student_no,
            class_name=class_name,
            operator_username=op["username"],
            duration_minutes=eff_minutes,
            unlimited=eff_unlimited,
            student_id=student_id,
            notes=req.notes,
            auth_method=auth_method,
        )
        log_sev = "info" if is_admin else "warning"
        reason_tag = f" • Gerekçe: {req.notes.strip()}" if req.notes.strip() else ""
        db.add_log(
            "session_start_manual",
            f"{pc_id} şifresiz manuel/misafir oturum başlatıldı ({'Sınırsız' if eff_unlimited else f'{eff_minutes} dk'}, Profil Kasası kapalı){reason_tag}",
            pc_id=pc_id,
            operator_username=op["username"],
            student_name=student_name,
            severity=log_sev,
        )
        await hub.push_session_state(pc_id)
        await hub.broadcast_pc_update(pc_id)
        return {"session": sess, "pc": db.get_pc(pc_id)}

    @app.post("/api/pcs/{pc_id}/session/extend")
    async def extend_session(pc_id: str, req: ExtendSessionRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        sess = db.extend_session(pc_id, req.add_minutes)
        if not sess:
            raise HTTPException(status_code=404, detail="Aktif oturum bulunamadı")
        db.add_log(
            "session_extend",
            f"{pc_id} oturumuna +{req.add_minutes} dk eklendi",
            pc_id=pc_id,
            operator_username=op["username"],
            student_name=sess["student_name"],
        )
        await hub.push_session_state(pc_id)
        await hub.broadcast_pc_update(pc_id)
        return {"session": sess, "pc": db.get_pc(pc_id)}

    @app.post("/api/pcs/{pc_id}/session/pause")
    async def pause_session(pc_id: str, op: Dict[str, Any] = Depends(get_current_operator)):
        sess = db.toggle_pause_session(pc_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Duraklatılacak aktif oturum bulunamadı")
        state_tr = "duraklatıldı" if sess["status"] == "paused" else "devam ettirildi"
        db.add_log("session_pause", f"{pc_id} oturumu {state_tr}", pc_id=pc_id, operator_username=op["username"], student_name=sess["student_name"])
        await hub.push_session_state(pc_id)
        await hub.broadcast_pc_update(pc_id)
        return {"session": sess, "pc": db.get_pc(pc_id)}

    @app.post("/api/pcs/{pc_id}/session/move")
    async def move_session(pc_id: str, req: MoveSessionRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        try:
            sess = db.move_session(pc_id, req.target_pc_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        if not sess:
            raise HTTPException(status_code=404, detail="Taşınacak aktif oturum bulunamadı")
        db.add_log(
            "session_move",
            f"Oturum {pc_id} -> {req.target_pc_id} taşındı",
            pc_id=req.target_pc_id,
            operator_username=op["username"],
            student_name=sess["student_name"],
        )
        await hub.push_session_state(pc_id)
        await hub.push_session_state(req.target_pc_id)
        await hub.broadcast_pc_update(pc_id)
        await hub.broadcast_pc_update(req.target_pc_id)
        return {"session": sess}

    @app.post("/api/pcs/{pc_id}/session/end")
    async def end_session(pc_id: str, req: EndSessionRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        sess = db.end_session(pc_id)
        await hub.send_to_agent(pc_id, {"type": "session_end", "close_apps": req.close_apps, "reason": req.reason})
        db.add_log(
            "session_end",
            f"{pc_id} oturumu sonlandırıldı",
            pc_id=pc_id,
            operator_username=op["username"],
            student_name=sess["student_name"] if sess else "",
        )
        await hub.broadcast_pc_update(pc_id)
        return {"ok": True, "pc": db.get_pc(pc_id)}

    @app.post("/api/pcs/{pc_id}/command")
    async def pc_command(pc_id: str, req: PcCommandRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        pc = db.get_pc(pc_id)
        if not pc:
            raise HTTPException(status_code=404, detail="Bilgisayar bulunamadı")
        if pc.get("maintenance"):
            raise HTTPException(
                status_code=400,
                detail=f"{pc_id} şu anda arıza/bakım modunda ({pc.get('maintenance_note') or 'Bakımda'}). Oturum açmadan önce bakımdan çıkarın.",
            )
        action = req.action
        delivered = False

        if action in ("lock", "unlock", "shutdown", "restart"):
            delivered = await hub.send_to_agent(pc_id, {"type": "power_cmd", "action": action})
            if action == "lock":
                sess = db.get_active_session_for_pc(pc_id)
                if sess and sess["status"] == "active":
                    db.toggle_pause_session(pc_id)
                    await hub.push_session_state(pc_id)
                db.set_pc_field(pc_id, locked=1)
            elif action == "unlock":
                db.set_pc_field(pc_id, locked=0)
        elif action == "wol":
            delivered = send_wol(pc.get("mac_address", ""))
        elif action == "message":
            delivered = await hub.send_to_agent(pc_id, {
                "type": "show_message",
                "title": req.title,
                "body": req.body,
                "level": req.level,
                "sound": True,
            })
        elif action == "kill_process":
            delivered = await hub.send_to_agent(pc_id, {"type": "kill_process", "pid": req.pid, "name": req.process_name})
        elif action == "usb_write":
            until = (datetime.now().astimezone() + timedelta(minutes=req.duration_minutes)).isoformat(timespec="seconds") if req.enabled else None
            db.set_pc_field(pc_id, usb_write_enabled=int(req.enabled), usb_write_until=until)
            delivered = await hub.send_to_agent(pc_id, {
                "type": "usb_write_grant",
                "enabled": req.enabled,
                "duration_minutes": req.duration_minutes,
            })
        elif action == "screen_watch_start":
            settings = db.get_settings()
            db.set_pc_field(pc_id, watching_by=op["full_name"])
            delivered = await hub.send_to_agent(pc_id, {
                "type": "screen_watch_start",
                "operator": op["full_name"],
                "notice_seconds": int(settings.get("screen_watch_notice_seconds", 3)),
                "banner_text": "EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR",
            })
        elif action == "screen_watch_stop":
            db.set_pc_field(pc_id, watching_by=None)
            delivered = await hub.send_to_agent(pc_id, {"type": "screen_watch_stop"})
        elif action == "screen_snapshot":
            delivered = await hub.send_to_agent(pc_id, {"type": "screen_snapshot"})
        elif action == "cleanup":
            delivered = await hub.send_to_agent(pc_id, {
                "type": "cleanup_trigger",
                "cmd_id": str(uuid.uuid4()),
                "close_apps": True,
                "clear_folders": ["Desktop", "Downloads", "Documents"],
                "clear_browsers": True,
            })
        elif action == "dismiss_tamper":
            db.set_pc_field(pc_id, tamper_active=0)
            delivered = await hub.send_to_agent(pc_id, {"type": "dismiss_tamper", "operator": op["full_name"]})
        elif action == "disconnect_wifi":
            delivered = await hub.send_to_agent(pc_id, {"type": "wifi_grant", "ssid": "", "allowed": False})
        else:
            raise HTTPException(status_code=400, detail=f"Bilinmeyen komut: {action}")

        db.add_log(f"cmd_{action}", f"{pc_id} -> {action} komutu gönderildi", pc_id=pc_id, operator_username=op["username"])
        await hub.broadcast_pc_update(pc_id)
        return {"ok": True, "delivered": delivered, "pc": db.get_pc(pc_id)}

    @app.post("/api/pcs/bulk")
    async def bulk_command(req: BulkCommandRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        pcs = db.list_pcs()
        count = 0
        for pc in pcs:
            pid = pc["pc_id"]
            if req.action == "wol_all":
                if send_wol(pc.get("mac_address", "")):
                    count += 1
            elif req.action == "shutdown_all":
                if await hub.send_to_agent(pid, {"type": "power_cmd", "action": "shutdown"}):
                    count += 1
            elif req.action == "cleanup_all":
                if await hub.send_to_agent(pid, {
                    "type": "cleanup_trigger",
                    "cmd_id": str(uuid.uuid4()),
                    "close_apps": True,
                    "clear_folders": ["Desktop", "Downloads", "Documents"],
                    "clear_browsers": True,
                }):
                    count += 1
            elif req.action == "broadcast_message":
                if await hub.send_to_agent(pid, {
                    "type": "show_message",
                    "title": req.title,
                    "body": req.body,
                    "level": req.level,
                    "sound": True,
                }):
                    count += 1
        db.add_log(f"bulk_{req.action}", f"Toplu işlem ({req.action}) {count} PC'ye iletildi", operator_username=op["username"])
        return {"ok": True, "delivered_count": count}

    # ---------- Notifications ----------
    @app.get("/api/notifications")
    async def get_notifications(status: Optional[str] = None, _op: Dict[str, Any] = Depends(get_current_operator)):
        return {"notifications": db.list_notifications(status_filter=status, limit=50)}

    @app.post("/api/notifications/{notif_id}/resolve")
    async def resolve_notification(
        notif_id: int, req: ResolveNotificationRequest, op: Dict[str, Any] = Depends(get_current_operator)
    ):
        notif = await asyncio.to_thread(db.resolve_notification, notif_id, req.decision, op["username"])
        if not notif:
            raise HTTPException(status_code=404, detail="Bildirim bulunamadı")
        pc_id = notif["pc_id"]
        payload = notif.get("payload", {})

        if req.decision == "approved":
            if notif["type"] in ("extend_request", "usb_write_request") and payload.get("session_id") is not None:
                cur_sess = await asyncio.to_thread(db.get_active_session_for_pc, pc_id)
                if not cur_sess or int(cur_sess["id"]) != int(payload["session_id"]):
                    await asyncio.to_thread(db.resolve_notification, notif_id, "rejected", op["username"])
                    raise HTTPException(
                        status_code=409,
                        detail="Bu talep önceki bir oturuma ait olduğu için yeni öğrenciye uygulanmadı.",
                    )
            if notif["type"] == "session_request":
                s_no = str(payload.get("student_no", "")).strip()
                found = await asyncio.to_thread(db.get_student_by_no, s_no) if s_no else None
                s_name = (found["full_name"] if found else payload.get("student_name")) or f"Öğrenci #{s_no}"
                s_cls = (found["class_name"] if found else payload.get("class_name")) or ""
                mins = int(payload.get("requested_minutes") or req.duration_minutes or 40)
                await asyncio.to_thread(
                    db.start_session,
                    pc_id, s_name, s_no, s_cls, op["username"],
                    duration_minutes=mins, student_id=found["id"] if found else None,
                    auth_method="password" if payload.get("password_verified") else "duty_guest",
                )
                await hub.push_session_state(pc_id)
            elif notif["type"] == "extend_request":
                mins = int(payload.get("requested_minutes") or req.duration_minutes or 40)
                await asyncio.to_thread(db.extend_session, pc_id, mins)
                await hub.push_session_state(pc_id)
            elif notif["type"] == "usb_write_request":
                mins = int(req.duration_minutes or 15)
                until = (datetime.now().astimezone() + timedelta(minutes=mins)).isoformat(timespec="seconds")
                await asyncio.to_thread(db.set_pc_field, pc_id, usb_write_enabled=1, usb_write_until=until)
                await hub.send_to_agent(pc_id, {"type": "usb_write_grant", "enabled": True, "duration_minutes": mins})
            elif notif["type"] == "wifi_request":
                ssid = str(payload.get("ssid", "")).strip()
                await hub.send_to_agent(pc_id, {"type": "wifi_grant", "ssid": ssid, "allowed": True})
        elif req.decision == "rejected":
            if notif["type"] == "wifi_request":
                ssid = str(payload.get("ssid", "")).strip()
                await hub.send_to_agent(pc_id, {"type": "wifi_grant", "ssid": ssid, "allowed": False})
            await hub.send_to_agent(pc_id, {
                "type": "request_result",
                "request_id": str(payload.get("request_id") or notif_id),
                "request_type": notif["type"],
                "decision": "rejected",
                "reason": "Talebiniz nöbetçi tarafından reddedildi.",
            })
        elif notif["type"] == "tamper_alert":
            await asyncio.to_thread(db.set_pc_field, pc_id, tamper_active=0)
            await hub.send_to_agent(pc_id, {"type": "dismiss_tamper", "operator": op["full_name"]})

        await asyncio.to_thread(
            db.add_log, "notification_resolved", f"Bildirim #{notif_id} ({notif['type']}) -> {req.decision}",
            pc_id=pc_id, operator_username=op["username"],
        )
        await hub.broadcast_pc_update(pc_id)
        await hub.broadcast_admins({"type": "notification_resolved", "notification": notif})
        return {"notification": notif}

    # ---------- Students ----------
    @app.get("/api/students")
    async def list_students(
        q: str = "",
        class_name: str = "",
        limit: int = Query(100, le=1000),
        _op: Dict[str, Any] = Depends(get_current_operator),
    ):
        return {"students": db.search_students(q, class_name, limit), "classes": db.list_classes()}

    @app.post("/api/students")
    async def add_student(req: StudentCreateRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        student = db.upsert_student(req.student_no, req.full_name, req.class_name, password=req.password)
        db.add_log("student_upsert", f"Öğrenci kaydedildi: {student['full_name']} ({student['student_no']})", operator_username=op["username"])
        return {"student": student}

    @app.post("/api/students/{student_no}/password")
    async def set_student_password_endpoint(
        student_no: str,
        req: StudentPasswordRequest,
        op: Dict[str, Any] = Depends(require_admin),
    ):
        try:
            student = db.set_student_password(student_no, req.password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not student:
            raise HTTPException(status_code=404, detail="Öğrenci bulunamadı")
        db.add_log("student_password_set", f"Öğrenci şifresi güncellendi: {student['full_name']} ({student['student_no']})", operator_username=op["username"])
        return {"student": student}

    @app.post("/api/students/{student_no}/setup-code")
    async def create_student_setup_code_endpoint(
        student_no: str,
        op: Dict[str, Any] = Depends(get_current_operator),
    ):
        res = db.create_student_setup_code(student_no, ttl_minutes=15)
        if not res:
            raise HTTPException(status_code=404, detail="Öğrenci bulunamadı. Önce öğrenciyi listeye ekleyin.")
        student, code = res
        db.add_log(
            "student_setup_code_issued",
            f"Tek kullanımlık şifre kurulum kodu üretildi: {student['full_name']} ({student['student_no']})",
            operator_username=op["username"],
            student_name=student["full_name"],
            severity="warning",
        )
        return {"code": code, "setup_code": code, "expires_minutes": 15, "student": student}

    @app.post("/api/students/{student_no}/ban")
    async def ban_student_endpoint(
        student_no: str,
        req: BanStudentRequest,
        op: Dict[str, Any] = Depends(require_admin),
    ):
        student = db.ban_student(student_no, days=req.days, reason=req.reason)
        if not student:
            raise HTTPException(status_code=404, detail="Öğrenci bulunamadı")
        db.add_log(
            "student_banned",
            f"{student['full_name']} ({student['student_no']}) {req.days} gün kütüphaneden yasaklandı — {req.reason}",
            operator_username=op["username"],
            student_name=student["full_name"],
            severity="warning",
        )
        return {"student": student}

    @app.delete("/api/students/{student_no}/ban")
    async def unban_student_endpoint(
        student_no: str,
        op: Dict[str, Any] = Depends(require_admin),
    ):
        student = db.unban_student(student_no)
        if not student:
            raise HTTPException(status_code=404, detail="Öğrenci bulunamadı")
        db.add_log(
            "student_unbanned",
            f"{student['full_name']} ({student['student_no']}) kütüphane yasağı kaldırıldı ve ihlal puanı sıfırlandı",
            operator_username=op["username"],
            student_name=student["full_name"],
        )
        return {"student": student}

    @app.post("/api/pcs/{pc_id}/maintenance")
    async def toggle_pc_maintenance(
        pc_id: str,
        req: MaintenanceRequest,
        op: Dict[str, Any] = Depends(get_current_operator),
    ):
        pc = db.set_pc_maintenance(pc_id, req.maintenance, req.note)
        if not pc:
            raise HTTPException(status_code=404, detail="Bilgisayar bulunamadı")
        msg_txt = (
            f"{pc_id} bakım/arıza moduna alındı ({req.note or 'Sebep belirtilmedi'})"
            if req.maintenance
            else f"{pc_id} bakım modundan çıkarıldı (kullanıma hazır)"
        )
        db.add_log("pc_maintenance", msg_txt, pc_id=pc_id, operator_username=op["username"], severity="warning" if req.maintenance else "info")
        await hub.broadcast_pc_update(pc_id)
        return {"pc": hub.enrich_pc(pc)}

    @app.get("/api/handover")
    async def list_handovers(limit: int = Query(30, le=100), _op: Dict[str, Any] = Depends(get_current_operator)):
        return {"checklists": db.list_handover_checklists(limit)}

    @app.post("/api/handover")
    async def submit_handover(req: HandoverRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        entry = db.create_handover_checklist(
            operator_username=op["username"],
            operator_name=op.get("full_name", op["username"]),
            peripherals_ok=req.peripherals_ok,
            maintenance_marked=req.maintenance_marked,
            cleanup_done=req.cleanup_done,
            notes=req.notes,
        )
        summary = f"Devir-teslim kaydedildi (Çevre birimleri: {'Tam' if req.peripherals_ok else 'EKSİK'}, Bakım: {'İşaretli' if req.maintenance_marked else 'Hayır'}, Temizlik: {'Yapıldı' if req.cleanup_done else 'Hayır'})"
        if req.notes.strip():
            summary += f" • Not: {req.notes.strip()}"
        db.add_log(
            "duty_handover",
            summary,
            operator_username=op["username"],
            severity="warning" if not req.peripherals_ok else "info",
        )
        return {"checklist": entry}

    @app.get("/api/waitlist")
    async def get_waitlist(_op: Dict[str, Any] = Depends(get_current_operator)):
        return {"waitlist": db.list_waitlist()}

    @app.post("/api/waitlist")
    async def add_waitlist_entry(req: WaitlistCreateRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        if not req.student_name.strip():
            raise HTTPException(status_code=400, detail="Öğrenci adı gereklidir")
        entry = db.add_waitlist(
            student_name=req.student_name,
            student_no=req.student_no,
            class_name=req.class_name,
            requested_minutes=req.requested_minutes,
            added_by=op["username"],
        )
        return {"entry": entry, "waitlist": db.list_waitlist()}

    @app.delete("/api/waitlist/{entry_id}")
    async def remove_waitlist_entry(entry_id: int, _op: Dict[str, Any] = Depends(get_current_operator)):
        ok = db.remove_waitlist(entry_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Sıra kaydı bulunamadı")
        return {"ok": True, "waitlist": db.list_waitlist()}

    # ---------- Student Profile Vault (Agent-only, session-bound) ----------
    def _authorize_vault_agent(authorization: str, pc_id: str, session_id: int, allow_recently_ended: bool = False) -> Dict[str, Any]:
        bearer = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
        if not bearer or not hmac.compare_digest(bearer, AGENT_SECRET):
            raise HTTPException(status_code=401, detail="Yetkisiz istemci")
        sess = db.get_session_by_id(session_id)
        if not sess or sess["pc_id"] != pc_id:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı")
        if (sess.get("auth_method") or "password") != "password":
            raise HTTPException(status_code=403, detail="Profil kasası yalnızca öğrenci şifresiyle doğrulanan oturumlarda açılır.")
        if sess["status"] not in ("active", "paused"):
            if not allow_recently_ended:
                raise HTTPException(status_code=403, detail="Aktif oturum yok")
            ended_at = sess.get("ended_at")
            if ended_at:
                try:
                    end_dt = ended_at if isinstance(ended_at, datetime) else datetime.fromisoformat(str(ended_at))
                    if end_dt.tzinfo is None:
                        end_dt = end_dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
                    if (datetime.now().astimezone() - end_dt).total_seconds() > 180:
                        raise HTTPException(status_code=403, detail="Oturum senkron süresi doldu")
                except ValueError:
                    pass
        student_id = sess.get("student_id")
        if not student_id and sess.get("student_no"):
            st = db.get_student_by_no(sess["student_no"])
            student_id = st["id"] if st else None
        if not student_id:
            raise HTTPException(status_code=400, detail="Bu oturum kayıtlı bir öğrenci profiline bağlı değil")
        return {"session": sess, "student_id": int(student_id)}

    @app.get("/api/vault/manifest")
    async def vault_manifest(
        pc_id: str,
        session_id: int,
        authorization: str = Header(default=""),
    ):
        ctx = _authorize_vault_agent(authorization, pc_id, session_id, allow_recently_ended=True)
        files = db.list_vault_files(ctx["student_id"])
        used = sum(int(f["size_bytes"]) for f in files)
        return {
            "student_id": ctx["student_id"],
            "quota_bytes": VAULT_MAX_TOTAL_BYTES,
            "max_file_bytes": VAULT_MAX_FILE_BYTES,
            "used_bytes": used,
            "files": files,
        }

    @app.get("/api/vault/file/{file_id}")
    async def vault_download_file(
        file_id: int,
        pc_id: str,
        session_id: int,
        authorization: str = Header(default=""),
    ):
        ctx = _authorize_vault_agent(authorization, pc_id, session_id, allow_recently_ended=False)
        res = db.get_vault_file_bytes(ctx["student_id"], file_id)
        if not res:
            raise HTTPException(status_code=404, detail="Dosya bulunamadı")
        meta, raw = res
        return Response(content=raw, media_type="application/octet-stream", headers={"X-Vault-Sha256": meta["sha256"]})

    @app.put("/api/vault/file")
    async def vault_upload_file(
        request: Request,
        pc_id: str,
        session_id: int,
        folder: str,
        rel_path: str,
        sha256: str = "",
        append: bool = False,
        total_size: Optional[int] = None,
        authorization: str = Header(default=""),
    ):
        ctx = _authorize_vault_agent(authorization, pc_id, session_id, allow_recently_ended=True)
        chunk = await request.body()
        try:
            saved = db.write_vault_file_chunk(
                ctx["student_id"],
                folder=folder,
                rel_path=rel_path,
                chunk=chunk,
                sha256=sha256,
                append=append,
                total_size=total_size,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"ok": True, **saved}

    @app.post("/api/vault/prune")
    async def vault_prune(
        req: VaultPruneRequest,
        authorization: str = Header(default=""),
    ):
        ctx = _authorize_vault_agent(authorization, req.pc_id, req.session_id, allow_recently_ended=True)
        removed = db.prune_vault_files(ctx["student_id"], [(k.folder, k.rel_path) for k in req.keep])
        return {"ok": True, "removed": removed}

    @app.post("/api/students/import")
    async def import_students(
        files: List[UploadFile] = File(...),
        op: Dict[str, Any] = Depends(require_admin),
    ):
        total_added = 0
        total_updated = 0
        per_file = []
        for f in files:
            content = await f.read()
            try:
                rows, inferred_cls = parse_student_file(f.filename or "liste.xls", content)
                stats = db.bulk_upsert_students(rows)
                total_added += stats["added"]
                total_updated += stats["updated"]
                per_file.append({"file": f.filename, "class_name": inferred_cls, **stats})
            except Exception as exc:
                per_file.append({"file": f.filename, "error": str(exc), "total": 0})
        db.add_log(
            "students_import",
            f"{len(files)} dosyadan {total_added} yeni, {total_updated} güncellenen öğrenci aktarıldı",
            operator_username=op["username"],
        )
        return {"added": total_added, "updated": total_updated, "files": per_file}

    # ---------- Analytics, Logs & Reports ----------
    @app.get("/api/analytics/summary")
    async def analytics_summary(days: int = 30, _op: Dict[str, Any] = Depends(get_current_operator)):
        return get_analytics_summary(db, days=days)

    @app.get("/api/logs")
    async def get_logs(severity: str = "", event_type: str = "", limit: int = 200, _op: Dict[str, Any] = Depends(get_current_operator)):
        return {"logs": db.list_logs(severity=severity, event_type=event_type, limit=limit), "sessions": db.list_sessions_history(limit=100)}

    @app.get("/api/reports/export")
    async def export_report(format: str = "csv", _op: Dict[str, Any] = Depends(get_current_operator)):
        if format == "pdf":
            data = export_sessions_pdf(db)
            return Response(
                content=data,
                media_type="application/pdf",
                headers={"Content-Disposition": 'attachment; filename="aksu-kutuphane-rapor.pdf"'},
            )
        data = export_sessions_csv(db)
        return Response(
            content=data,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="aksu-kutuphane-rapor.csv"'},
        )

    # ---------- Settings & Operators (Admin Only) ----------
    @app.get("/api/settings")
    async def get_settings(op: Dict[str, Any] = Depends(get_current_operator)):
        data = db.get_settings()
        data.pop("emergency_pin_hash", None)
        if op.get("role") != "admin":
            data.pop("emergency_pin", None)
        return {"settings": data}

    @app.put("/api/settings")
    async def update_settings(updates: Dict[str, Any], op: Dict[str, Any] = Depends(require_admin)):
        settings = db.update_settings(updates)
        db.add_log("settings_updated", "Kütüphane ayarları güncellendi", operator_username=op["username"])
        # Push updated banned_apps/rules to all connected agents
        for pc_id in list(hub.agents.keys()):
            await hub.push_session_state(pc_id)
        return {"settings": settings}

    @app.get("/api/operators")
    async def list_operators(_op: Dict[str, Any] = Depends(require_admin)):
        return {"operators": db.list_operators()}

    @app.post("/api/operators")
    async def create_operator(req: OperatorCreateRequest, op: Dict[str, Any] = Depends(require_admin)):
        if req.role not in ("admin", "duty"):
            raise HTTPException(status_code=400, detail="Rol 'admin' veya 'duty' olmalıdır")
        try:
            created = db.create_operator(req.username, req.full_name, req.role, req.password)
        except Exception:
            raise HTTPException(status_code=409, detail="Bu kullanıcı adı zaten mevcut")
        db.add_log("operator_created", f"Yeni operatör eklendi: {created['username']} ({created['role']})", operator_username=op["username"])
        return {"operator": created}

    @app.post("/api/operators/{operator_id}/password")
    async def reset_operator_password(
        operator_id: int,
        req: StudentPasswordRequest,
        op: Dict[str, Any] = Depends(require_admin),
    ):
        try:
            updated = db.set_operator_password(operator_id, req.password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not updated:
            raise HTTPException(status_code=404, detail="Operatör bulunamadı")
        db.add_log(
            "operator_password_reset",
            f"{updated['username']} şifresi sıfırlandı ve tüm eski oturumları iptal edildi",
            operator_username=op["username"],
            severity="warning",
        )
        return {"operator": updated}

    @app.delete("/api/operators/{operator_id}")
    async def delete_operator(operator_id: int, op: Dict[str, Any] = Depends(require_admin)):
        if not db.delete_operator(operator_id):
            raise HTTPException(status_code=400, detail="Operatör silinemedi")
        db.add_log("operator_deleted", f"Operatör #{operator_id} silindi", operator_username=op["username"])
        return {"ok": True}

    # ---------- WebSockets ----------
    @app.websocket("/ws/admin")
    async def ws_admin(ws: WebSocket, token: str = ""):
        op = decode_token(token)
        if not op:
            await ws.close(code=4401)
            return
        is_local = _is_local_duty_host(ws.client.host if ws.client else "")
        await ws.accept()
        hub.admins.add(ws)
        try:
            await hub.send_floor_snapshot(ws)
            while True:
                raw = await ws.receive_text()
                if not is_local:
                    continue
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                if not isinstance(msg, dict):
                    continue
                mtype = msg.get("type")
                target_pc = str(msg.get("pc_id") or "").strip()
                if mtype == "remote_input" and target_pc:
                    kind = str(msg.get("kind") or "")
                    if kind not in ("move", "click", "dblclick", "wheel", "key"):
                        continue
                    pc_rec = await asyncio.to_thread(db.get_pc, target_pc)
                    if not pc_rec or not pc_rec.get("watching_by"):
                        continue
                    try:
                        nx = max(0.0, min(1.0, float(msg.get("x", 0))))
                        ny = max(0.0, min(1.0, float(msg.get("y", 0))))
                    except (TypeError, ValueError):
                        continue
                    await hub.send_to_agent(target_pc, {
                        "type": "remote_input",
                        "kind": kind,
                        "x": nx,
                        "y": ny,
                        "button": str(msg.get("button", "left"))[:12],
                        "delta": int(msg.get("delta", 0)) if isinstance(msg.get("delta", 0), (int, float)) else 0,
                        "key": str(msg.get("key", ""))[:32],
                        "ctrl": bool(msg.get("ctrl")),
                        "alt": bool(msg.get("alt")),
                    })
                elif mtype == "voice_audio" and target_pc:
                    wav_b64 = str(msg.get("wav_b64") or "")
                    if 40 < len(wav_b64) < 700_000:
                        await hub.send_to_agent(target_pc, {
                            "type": "voice_audio",
                            "wav_b64": wav_b64,
                            "operator": op.get("full_name", "Nöbetçi"),
                        })
        except WebSocketDisconnect:
            hub.admins.discard(ws)

    @app.websocket("/ws/agent/{pc_id}")
    async def ws_agent(ws: WebSocket, pc_id: str, token: str = ""):
        auth_header = ws.headers.get("authorization", "")
        bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        presented = bearer or token
        if not presented or not hmac.compare_digest(presented, AGENT_SECRET):
            await ws.close(code=4401)
            return
        await ws.accept()
        hub.agents[pc_id] = ws
        await asyncio.to_thread(db.register_pc, pc_id, ip=ws.client.host if ws.client else "")
        await hub.push_session_state(pc_id)
        await hub.broadcast_pc_update(pc_id)

        try:
            while True:
                msg = await ws.receive_json()
                mtype = msg.get("type")

                if mtype == "register":
                    await asyncio.to_thread(
                        db.register_pc,
                        pc_id,
                        hostname=msg.get("hostname", pc_id),
                        mac=msg.get("mac", ""),
                        ip=msg.get("ip") or (ws.client.host if ws.client else ""),
                        os_info=msg.get("os", "Windows 11"),
                    )
                    await hub.push_session_state(pc_id)
                    await hub.broadcast_pc_update(pc_id)

                elif mtype == "heartbeat":
                    hub.pc_wifi[pc_id] = {
                        "wifi_ssid": str(msg.get("wifi_ssid", "") or ""),
                        "visible_wifis": msg.get("visible_wifis") or [],
                    }
                    prev_live = hub.pc_live.get(pc_id) or {}
                    now_ts = datetime.now().astimezone().isoformat(timespec="seconds")
                    locked_val = msg.get("locked")
                    procs_list = msg.get("processes", []) or []
                    # Audit log newly opened visible user-space apps during unlocked sessions
                    if locked_val is False:
                        prev_apps = set(prev_live.get("open_app_keys") or [])
                        cur_apps = set()
                        for pr in procs_list:
                            aname = str(pr.get("name") or "").strip()
                            atitle = str(pr.get("title") or "").strip()
                            if not aname:
                                continue
                            akey = f"{aname}|{atitle[:60]}"
                            cur_apps.add(akey)
                            if akey not in prev_apps:
                                label = f"{aname} — {atitle}" if atitle else aname
                                asyncio.create_task(asyncio.to_thread(
                                    db.add_log, "app_opened", f"{pc_id} uygulama açıldı: {label}",
                                    pc_id=pc_id, severity="info",
                                ))
                    else:
                        cur_apps = set()
                    hub.pc_live[pc_id] = {
                        "locked": locked_val,
                        "cpu_pct": float(msg.get("cpu_pct", 0)),
                        "ram_pct": float(msg.get("ram_pct", 0)),
                        "usb_write_enabled": msg.get("usb_write_enabled"),
                        "active_window": msg.get("active_window", ""),
                        "processes": procs_list,
                        "open_app_keys": list(cur_apps),
                        "last_seen": now_ts,
                        "last_db_sync": prev_live.get("last_db_sync", 0.0),
                    }
                    # Only hit remote Postgres if locked state changed or >60s since last sync
                    import time as _t
                    need_db = (prev_live.get("locked") != locked_val) or ((_t.monotonic() - float(prev_live.get("last_db_sync", 0.0))) > 60.0)
                    if need_db:
                        hub.pc_live[pc_id]["last_db_sync"] = _t.monotonic()
                        await asyncio.to_thread(
                            db.update_pc_heartbeat,
                            pc_id,
                            locked=locked_val,
                            cpu_pct=float(msg.get("cpu_pct", 0)),
                            ram_pct=float(msg.get("ram_pct", 0)),
                            usb_write_enabled=msg.get("usb_write_enabled"),
                            active_window=msg.get("active_window", ""),
                            processes=msg.get("processes", []),
                        )
                        await hub.broadcast_pc_update(pc_id)
                    else:
                        await hub.broadcast_admins({
                            "type": "pc_telemetry",
                            "pc_id": pc_id,
                            "online": True,
                            "locked": bool(locked_val) if locked_val is not None else True,
                            "cpu_pct": float(msg.get("cpu_pct", 0)),
                            "ram_pct": float(msg.get("ram_pct", 0)),
                            "wifi_ssid": hub.pc_wifi[pc_id]["wifi_ssid"],
                            "visible_wifis": hub.pc_wifi[pc_id]["visible_wifis"],
                            "processes": msg.get("processes", []),
                            "last_seen": now_ts,
                        })

                elif mtype == "setup_password":
                    s_no = str(msg.get("student_no", "")).strip()
                    code = str(msg.get("setup_code", "")).strip()
                    new_pw = str(msg.get("new_password", "")).strip()
                    req_id = str(msg.get("request_id") or uuid.uuid4().hex)
                    updated, err = db.redeem_student_setup_code(s_no, code, new_pw)
                    if not updated:
                        await hub.send_to_agent(pc_id, {
                            "type": "request_result",
                            "request_id": req_id,
                            "request_type": "setup_password",
                            "decision": "rejected",
                            "reason": err,
                        })
                    else:
                        db.add_log(
                            "student_password_self_set",
                            f"{pc_id}: {updated['full_name']} ({updated['student_no']}) tek kullanımlık kodla kendi şifresini oluşturdu",
                            pc_id=pc_id,
                            student_name=updated["full_name"],
                        )
                        await hub.send_to_agent(pc_id, {
                            "type": "request_result",
                            "request_id": req_id,
                            "request_type": "setup_password",
                            "decision": "approved",
                            "reason": "Şifreniz başarıyla oluşturuldu! Şimdi okul numaranız ve yeni şifrenizle giriş yapabilirsiniz.",
                        })

                elif mtype == "session_request":
                    s_no = str(msg.get("student_no", "")).strip()
                    s_pw = str(msg.get("password", "")).strip()
                    req_id = str(msg.get("request_id") or uuid.uuid4().hex)
                    mins = int(msg.get("requested_minutes") or 40)
                    student, err = db.verify_student_credentials(s_no, s_pw)
                    if not student:
                        db.add_log(
                            "student_auth_failed",
                            f"{pc_id} hatalı öğrenci giriş denemesi (Okul No: {s_no or '-'}) — {err}",
                            pc_id=pc_id,
                            severity="warning",
                        )
                        await hub.send_to_agent(
                            pc_id,
                            {
                                "type": "request_result",
                                "request_id": req_id,
                                "request_type": "session_request",
                                "decision": "rejected",
                                "reason": err,
                            },
                        )
                        continue
                    safe_payload = {
                        "type": "session_request",
                        "request_id": req_id,
                        "student_id": student["id"],
                        "student_no": student["student_no"],
                        "student_name": student["full_name"],
                        "class_name": student["class_name"],
                        "requested_minutes": mins,
                        "password_verified": True,
                    }
                    title = f"{pc_id} — Oturum Onayı: {student['full_name']} ({student['class_name'] or '-'})"
                    detail = f"Okul No: {student['student_no']} • Sınıf: {student['class_name'] or '-'} • Süre: {mins} dk • Şifre Doğrulandı"
                    notif = db.create_notification(pc_id, "session_request", title, detail=detail, severity="info", payload=safe_payload)
                    await hub.broadcast_admins({"type": "notification_new", "notification": notif})

                elif mtype in ("extend_request", "usb_write_request"):
                    titles = {
                        "extend_request": f"{pc_id} — Süre Uzatma İsteği",
                        "usb_write_request": f"{pc_id} — USB Yazma İzni İsteği",
                    }
                    detail = msg.get("reason") or f"İstenen: {msg.get('requested_minutes', 15)} dk"
                    notif = db.create_notification(pc_id, mtype, titles[mtype], detail=detail, severity="info", payload=msg)
                    await hub.broadcast_admins({"type": "notification_new", "notification": notif})

                elif mtype == "wifi_request":
                    ssid = str(msg.get("ssid", "")).strip() or "Bilinmeyen Ağ"
                    sig = str(msg.get("signal", "")).strip()
                    title = f"{pc_id} — Yetkisiz Wi-Fi / Hotspot ({ssid})"
                    detail = f"MEB/FATİH dışı ağ tespit edildi ve kesildi: {ssid}{f' ({sig})' if sig else ''}. İzin verilsin mi?"
                    notif = db.create_notification(
                        pc_id,
                        "wifi_request",
                        title,
                        detail=detail,
                        severity="warning",
                        payload={
                            "type": "wifi_request",
                            "ssid": ssid,
                            "bssid": str(msg.get("bssid", "")),
                            "signal": sig,
                            "session_id": msg.get("session_id"),
                        },
                    )
                    db.add_log("wifi_unauthorized", f"{pc_id} MEB dışı Wi-Fi/Hotspot bağlantısı engellendi: {ssid}", pc_id=pc_id, severity="warning")
                    await hub.broadcast_admins({"type": "notification_new", "notification": notif})

                elif mtype == "help_request":
                    cat = str(msg.get("category") or "Yardım").strip()
                    det = str(msg.get("detail") or "").strip()
                    s_name = str(msg.get("student_name") or "").strip()
                    title = f"{pc_id} — Yardım / Arıza Talebi ({cat})"
                    detail = f"{s_name + ' — ' if s_name else ''}{det or 'Öğrenci nöbetçiden yardım istiyor.'}"
                    notif = db.create_notification(
                        pc_id, "help_request", title, detail=detail, severity="warning", payload=msg
                    )
                    db.add_log("help_request", detail, pc_id=pc_id, student_name=s_name, severity="warning")
                    await hub.broadcast_admins({"type": "notification_new", "notification": notif})

                elif mtype == "hardware_unplug":
                    active_sess = db.get_active_session_for_pc(pc_id)
                    s_name = (active_sess["student_name"] if active_sess else "") or str(msg.get("student_name") or "")
                    detail = str(msg.get("detail") or "USB klavye/fare/kulaklık bağlantısı kesildi (5 sn boyunca geri takılmadı).")
                    title = f"{pc_id} — Donanım Sökülme Uyarısı"
                    full_detail = f"{s_name + ' — ' if s_name else ''}{detail}"
                    notif = db.create_notification(
                        pc_id, "hardware_unplug", title, detail=full_detail, severity="warning", payload=msg
                    )
                    db.add_log("hardware_unplug", full_detail, pc_id=pc_id, student_name=s_name, severity="warning")
                    await hub.broadcast_admins({"type": "notification_new", "notification": notif})

                elif mtype == "tamper_alert":
                    db.set_pc_field(pc_id, tamper_active=1)
                    active_sess = db.get_active_session_for_pc(pc_id)
                    s_name = msg.get("student_name") or (active_sess["student_name"] if active_sess else "")
                    s_no = (active_sess.get("student_no") if active_sess else "") or ""
                    detail = msg.get("detail", "İstemciye yetkisiz müdahale tespit edildi!")
                    safe_meta = dict(msg)
                    ev_b64 = str(safe_meta.get("evidence_b64") or "")
                    if len(ev_b64) > 220_000:
                        safe_meta.pop("evidence_b64", None)
                    strikes, auto_banned = (0, False)
                    if s_no:
                        strikes, auto_banned = db.record_tamper_strike(s_no, detail)
                        if auto_banned:
                            detail = f"{detail} • OTOMATİK 3 GÜN YASAKLANDI (3/3 ihlal)"
                            db.add_log(
                                "student_auto_banned",
                                f"{s_name} ({s_no}) 3 Anti-Tamper ihlali nedeniyle 3 gün otomatik yasaklandı",
                                pc_id=pc_id,
                                student_name=s_name,
                                severity="critical",
                            )
                    notif = db.create_notification(
                        pc_id,
                        "tamper_alert",
                        f"ALARM: {pc_id} Müdahale Tespit Edildi!" + (" (3 GÜN BAN)" if auto_banned else ""),
                        detail=f"{s_name + ' — ' if s_name else ''}{detail}",
                        severity="critical",
                        payload={**safe_meta, "tamper_strikes": strikes, "auto_banned": auto_banned},
                    )
                    db.add_log("tamper_alert", detail, pc_id=pc_id, student_name=s_name, severity="critical", meta=safe_meta)
                    await hub.broadcast_pc_update(pc_id)
                    await hub.broadcast_admins({"type": "notification_new", "notification": notif})

                elif mtype == "screen_frame":
                    await hub.broadcast_admins({
                        "type": "screen_frame",
                        "pc_id": pc_id,
                        "mime": msg.get("mime", "image/jpeg"),
                        "data_b64": msg.get("data_b64", ""),
                    })

                elif mtype == "cmd_result":
                    db.add_log("cmd_result", f"{pc_id}: {msg.get('message', '')}", pc_id=pc_id, severity="info" if msg.get("ok") else "warning")

        except WebSocketDisconnect:
            if hub.agents.get(pc_id) is ws:
                hub.agents.pop(pc_id, None)
                await asyncio.to_thread(db.set_pc_online, pc_id, False)
                await hub.broadcast_pc_update(pc_id)

    # ---------- Health, School MEB Feed & Daily Supabase Keep-Alive ----------
    @app.get("/api/health")
    async def health():
        return {"ok": True, "backend": "postgres" if db.is_postgres else "sqlite"}

    @app.get("/api/school-news")
    async def school_news_endpoint(refresh: bool = False):
        items = await asyncio.to_thread(get_school_news, 6, refresh)
        return {"items": items, "source": "https://aksuucakbakim.meb.k12.tr"}

    @app.api_route("/api/internal/keepalive", methods=["GET", "POST"])
    async def supabase_keepalive(request: Request, authorization: str = Header(default="")):
        if CRON_SECRET:
            expected = f"Bearer {CRON_SECRET}"
            if not hmac.compare_digest(authorization.strip(), expected):
                raise HTTPException(status_code=401, detail="Unauthorized")
        else:
            host = request.client.host if request.client else ""
            if not _is_local_duty_host(host):
                raise HTTPException(status_code=401, detail="CRON_SECRET yapılandırılmamış")
        ping = db.record_keepalive(source="vercel-schedule", note="daily keepalive")
        return {"ok": True, "ping": ping}

    # ---------- Static Admin UI ----------
    if ADMIN_UI_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(ADMIN_UI_DIR)), name="static")

        @app.get("/")
        async def index():
            return FileResponse(str(ADMIN_UI_DIR / "index.html"))

    return app


app = create_app()
