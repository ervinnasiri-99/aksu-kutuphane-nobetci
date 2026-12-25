from __future__ import annotations

import hmac
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .auth import create_token, decode_token, get_current_operator, require_admin, verify_password
from .config import ADMIN_UI_DIR, AGENT_SECRET, SCHOOL_NAME
from .db import Database
from .importers import parse_student_file
from .reports import export_sessions_csv, export_sessions_pdf, get_analytics_summary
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
        await hub.start()
        yield
        await hub.stop()

    app = FastAPI(title=f"{SCHOOL_NAME} - Kütüphane Nöbetçi API", version="1.0.0", lifespan=lifespan)
    app.state.db = db
    app.state.hub = hub

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ---------- Auth ----------
    @app.post("/api/auth/login")
    async def login(req: LoginRequest):
        op = db.get_operator_by_username(req.username.strip().lower())
        if not op or not verify_password(req.password, op["password_hash"]):
            raise HTTPException(status_code=401, detail="Kullanıcı adı veya şifre hatalı")
        token = create_token({"id": op["id"], "username": op["username"], "full_name": op["full_name"], "role": op["role"]})
        db.add_log("operator_login", f"{op['full_name']} ({op['role']}) giriş yaptı", operator_username=op["username"])
        return {
            "token": token,
            "operator": {"id": op["id"], "username": op["username"], "full_name": op["full_name"], "role": op["role"]},
        }

    @app.get("/api/auth/me")
    async def me(operator: Dict[str, Any] = Depends(get_current_operator)):
        return {"operator": operator, "school_name": SCHOOL_NAME}

    # ---------- PCs & Sessions ----------
    @app.get("/api/pcs")
    async def list_pcs(_op: Dict[str, Any] = Depends(get_current_operator)):
        return {"pcs": db.list_pcs()}

    @app.post("/api/pcs/{pc_id}/session/start")
    async def start_session(pc_id: str, req: StartSessionRequest, op: Dict[str, Any] = Depends(get_current_operator)):
        pc = db.get_pc(pc_id)
        if not pc:
            raise HTTPException(status_code=404, detail="Bilgisayar bulunamadı")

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
            duration_minutes=req.duration_minutes,
            unlimited=req.unlimited,
            student_id=student_id,
            notes=req.notes,
        )
        db.add_log(
            "session_start",
            f"{pc_id} oturumu başlatıldı ({'Sınırsız' if req.unlimited else f'{req.duration_minutes} dk'})",
            pc_id=pc_id,
            operator_username=op["username"],
            student_name=student_name,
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
        notif = db.resolve_notification(notif_id, req.decision, op["username"])
        if not notif:
            raise HTTPException(status_code=404, detail="Bildirim bulunamadı")
        pc_id = notif["pc_id"]
        payload = notif.get("payload", {})

        if req.decision == "approved":
            if notif["type"] in ("extend_request", "usb_write_request") and payload.get("session_id") is not None:
                cur_sess = db.get_active_session_for_pc(pc_id)
                if not cur_sess or int(cur_sess["id"]) != int(payload["session_id"]):
                    db.resolve_notification(notif_id, "rejected", op["username"])
                    raise HTTPException(
                        status_code=409,
                        detail="Bu talep önceki bir oturuma ait olduğu için yeni öğrenciye uygulanmadı.",
                    )
            if notif["type"] == "session_request":
                s_no = str(payload.get("student_no", "")).strip()
                found = db.get_student_by_no(s_no) if s_no else None
                s_name = (found["full_name"] if found else payload.get("student_name")) or f"Öğrenci #{s_no}"
                s_cls = (found["class_name"] if found else payload.get("class_name")) or ""
                mins = int(payload.get("requested_minutes") or req.duration_minutes or 40)
                db.start_session(pc_id, s_name, s_no, s_cls, op["username"], duration_minutes=mins, student_id=found["id"] if found else None)
                await hub.push_session_state(pc_id)
            elif notif["type"] == "extend_request":
                mins = int(payload.get("requested_minutes") or req.duration_minutes or 40)
                db.extend_session(pc_id, mins)
                await hub.push_session_state(pc_id)
            elif notif["type"] == "usb_write_request":
                mins = int(req.duration_minutes or 15)
                until = (datetime.now().astimezone() + timedelta(minutes=mins)).isoformat(timespec="seconds")
                db.set_pc_field(pc_id, usb_write_enabled=1, usb_write_until=until)
                await hub.send_to_agent(pc_id, {"type": "usb_write_grant", "enabled": True, "duration_minutes": mins})
        elif req.decision == "rejected":
            await hub.send_to_agent(pc_id, {
                "type": "request_result",
                "request_id": str(payload.get("request_id") or notif_id),
                "request_type": notif["type"],
                "decision": "rejected",
                "reason": "Talebiniz nöbetçi tarafından reddedildi.",
            })
        elif notif["type"] == "tamper_alert":
            db.set_pc_field(pc_id, tamper_active=0)
            await hub.send_to_agent(pc_id, {"type": "dismiss_tamper", "operator": op["full_name"]})

        db.add_log("notification_resolved", f"Bildirim #{notif_id} ({notif['type']}) -> {req.decision}", pc_id=pc_id, operator_username=op["username"])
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
        student = db.upsert_student(req.student_no, req.full_name, req.class_name)
        db.add_log("student_upsert", f"Öğrenci kaydedildi: {student['full_name']} ({student['student_no']})", operator_username=op["username"])
        return {"student": student}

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
    async def get_settings(_op: Dict[str, Any] = Depends(get_current_operator)):
        return {"settings": db.get_settings()}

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

    @app.delete("/api/operators/{operator_id}")
    async def delete_operator(operator_id: int, op: Dict[str, Any] = Depends(require_admin)):
        if not db.delete_operator(operator_id):
            raise HTTPException(status_code=400, detail="Operatör silinemedi")
        db.add_log("operator_deleted", f"Operatör #{operator_id} silindi", operator_username=op["username"])
        return {"ok": True}

    # ---------- WebSockets ----------
    @app.websocket("/ws/admin")
    async def ws_admin(ws: WebSocket, token: str = ""):
        if not decode_token(token):
            await ws.close(code=4401)
            return
        await ws.accept()
        hub.admins.add(ws)
        try:
            await hub.send_floor_snapshot(ws)
            while True:
                await ws.receive_text()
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
        db.register_pc(pc_id, ip=ws.client.host if ws.client else "")
        await hub.push_session_state(pc_id)
        await hub.broadcast_pc_update(pc_id)

        try:
            while True:
                msg = await ws.receive_json()
                mtype = msg.get("type")

                if mtype == "register":
                    db.register_pc(
                        pc_id,
                        hostname=msg.get("hostname", pc_id),
                        mac=msg.get("mac", ""),
                        ip=msg.get("ip") or (ws.client.host if ws.client else ""),
                        os_info=msg.get("os", "Windows 11"),
                    )
                    await hub.push_session_state(pc_id)
                    await hub.broadcast_pc_update(pc_id)

                elif mtype == "heartbeat":
                    db.update_pc_heartbeat(
                        pc_id,
                        locked=msg.get("locked"),
                        cpu_pct=float(msg.get("cpu_pct", 0)),
                        ram_pct=float(msg.get("ram_pct", 0)),
                        usb_write_enabled=msg.get("usb_write_enabled"),
                        active_window=msg.get("active_window", ""),
                        processes=msg.get("processes", []),
                    )
                    await hub.broadcast_pc_update(pc_id)

                elif mtype in ("session_request", "extend_request", "usb_write_request"):
                    s_no = str(msg.get("student_no", "")).strip()
                    found = db.get_student_by_no(s_no) if s_no else None
                    s_name = (found["full_name"] if found else msg.get("student_name")) or (f"No: {s_no}" if s_no else "Öğrenci")
                    titles = {
                        "session_request": f"{pc_id} — Oturum İsteği ({s_name})",
                        "extend_request": f"{pc_id} — Süre Uzatma İsteği",
                        "usb_write_request": f"{pc_id} — USB Yazma İzni İsteği",
                    }
                    detail = msg.get("reason") or (
                        f"Okul No: {s_no} | Sınıf: {found['class_name'] if found else msg.get('class_name', '-')}"
                        if mtype == "session_request"
                        else f"İstenen: {msg.get('requested_minutes', 15)} dk"
                    )
                    notif = db.create_notification(pc_id, mtype, titles[mtype], detail=detail, severity="info", payload=msg)
                    await hub.broadcast_admins({"type": "notification_new", "notification": notif})

                elif mtype == "tamper_alert":
                    db.set_pc_field(pc_id, tamper_active=1)
                    s_name = msg.get("student_name", "")
                    detail = msg.get("detail", "İstemciye yetkisiz müdahale tespit edildi!")
                    notif = db.create_notification(
                        pc_id,
                        "tamper_alert",
                        f"ALARM: {pc_id} Müdahale Tespit Edildi!",
                        detail=f"{s_name + ' — ' if s_name else ''}{detail}",
                        severity="critical",
                        payload=msg,
                    )
                    db.add_log("tamper_alert", detail, pc_id=pc_id, student_name=s_name, severity="critical", meta=msg)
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
            hub.agents.pop(pc_id, None)
            db.set_pc_online(pc_id, False)
            await hub.broadcast_pc_update(pc_id)

    # ---------- Static Admin UI ----------
    if ADMIN_UI_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(ADMIN_UI_DIR)), name="static")

        @app.get("/")
        async def index():
            return FileResponse(str(ADMIN_UI_DIR / "index.html"))

    return app


app = create_app()
