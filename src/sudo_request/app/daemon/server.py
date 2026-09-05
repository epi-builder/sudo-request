from __future__ import annotations

import os
import signal
import socketserver
import time
from pathlib import Path
from typing import Any

from sudo_request.app.daemon.lifecycle import RequestLifecycle, RequestPhase
from sudo_request.app.daemon.peer import home_for_uid, peer_uid, user_for_uid
from sudo_request.app.daemon.state import DaemonState
from sudo_request.app.daemon.sudo_window import broad_window_exists, close_broad_window, open_broad_window
from sudo_request.app.daemon.watchdog import schedule_watchdog
from sudo_request.lib.audit import append_jsonl
from sudo_request.lib.approval.telegram import TelegramClient
from sudo_request.lib.config import load_config, read_token
from sudo_request.lib.constants import ACTIVE_STATE_PATH, DAEMON_LOG, DROPIN_PATH, EXIT_DAEMON_FAILURE, SOCKET_DIR, SOCKET_PATH
from sudo_request.lib.ipc import recv_json_line, send_json_line
from sudo_request.lib.security.payload import build_payload, payload_hash, validate_username


STATE = DaemonState(ACTIVE_STATE_PATH)


class RequestHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        try:
            message = recv_json_line(self.rfile)
            response = self.dispatch(message)
        except Exception as exc:
            append_jsonl(DAEMON_LOG, "ipc_error", {"error": str(exc)})
            response = {"ok": False, "status": "daemon_error", "exit_code": EXIT_DAEMON_FAILURE, "error": str(exc)}
        send_json_line(self.request, response)

    def dispatch(self, message: dict[str, Any]) -> dict[str, Any]:
        kind = message.get("type")
        if kind == "run_request":
            return self.handle_run_request(message)
        if kind == "close_request":
            return self.handle_close_request(message)
        if kind == "lifecycle_event":
            return self.handle_lifecycle_event(message)
        if kind == "status":
            return self.handle_status()
        if kind == "cancel":
            return self.handle_cancel(message)
        if kind == "cleanup":
            return self.handle_cleanup()
        return {"ok": False, "status": "bad_request", "exit_code": 125, "error": f"unknown request type: {kind}"}

    def handle_run_request(self, message: dict[str, Any]) -> dict[str, Any]:
        uid = peer_uid(self.request)
        user = user_for_uid(uid)
        home = home_for_uid(uid)
        validate_username(user)
        argv = list(message.get("argv") or [])
        cwd = str(message.get("cwd") or home)
        path_value = str(message.get("path") or os.defpath)
        cfg = load_config(home)
        requested_window_seconds = message.get("window_seconds")
        if requested_window_seconds is None:
            window_seconds = cfg.broad_window_seconds_default
        else:
            window_seconds = int(requested_window_seconds)
        if window_seconds <= 0:
            return {"ok": False, "status": "policy_block", "exit_code": 125, "error": "window_seconds must be positive"}
        if window_seconds > cfg.broad_window_seconds_max:
            return {
                "ok": False,
                "status": "policy_block",
                "exit_code": 125,
                "error": f"requested window_seconds {window_seconds}s exceeds max {cfg.broad_window_seconds_max}s",
            }
        payload = build_payload(uid, user, str(home), cwd, argv, path_value, cfg.approval_timeout_seconds)
        payload["requested_window_seconds"] = window_seconds
        payload["max_window_seconds"] = cfg.broad_window_seconds_max
        payload["payload_hash"] = payload_hash({k: v for k, v in payload.items() if k != "payload_hash"})
        request_id = payload["request_id"]
        lifecycle = RequestLifecycle.from_payload(payload)

        if not STATE.begin(lifecycle):
            return {"ok": False, "status": "busy", "exit_code": 125, "error": "another request is active"}

        append_jsonl(DAEMON_LOG, "request_created", payload)
        telegram: TelegramClient | None = None
        try:
            token = read_token(cfg.telegram_bot_token_file)
            if not cfg.telegram_allowed_user_ids:
                raise ValueError("telegram_allowed_user_ids is empty")
            telegram = TelegramClient(token)
            approval_messages = []
            payload["approval_messages"] = approval_messages
            for chat_id in cfg.telegram_allowed_user_ids:
                message_id = telegram.send_approval_request(chat_id, payload)
                approval_messages.append({"chat_id": chat_id, "message_id": message_id})
            STATE.set_approval_messages(request_id, approval_messages)
            payload["payload_hash"] = payload_hash({k: v for k, v in payload.items() if k not in {"payload_hash", "approval_messages"}})
            decision = telegram.wait_for_approval_decision(payload, cfg.telegram_allowed_user_ids, cfg.approval_timeout_seconds)
            append_jsonl(DAEMON_LOG, "approval_decision", {"request_id": request_id, "status": decision.status, "approver_id": decision.approver_id})

            if decision.status == "timeout":
                STATE.set_phase(request_id, RequestPhase.EXPIRED)
                STATE.clear(request_id)
                return {"ok": False, "status": "timeout", "exit_code": 124, "request_id": request_id, "error": decision.message}
            if decision.status == "denied":
                STATE.set_phase(request_id, RequestPhase.DENIED)
                STATE.clear(request_id)
                return {"ok": False, "status": "denied", "exit_code": 126, "request_id": request_id, "error": "approval denied"}

            STATE.set_phase(request_id, RequestPhase.APPROVED)
            STATE.set_window_expires_at(request_id, open_broad_window(user, window_seconds))
            STATE.set_phase(request_id, RequestPhase.WINDOW_OPEN)
            schedule_watchdog(STATE, request_id, window_seconds, send_cleanup_critical_alert_from_snapshot, mark_approval_messages_from_snapshot)
            append_jsonl(DAEMON_LOG, "window_opened", {"request_id": request_id, "user": user, "dropin": str(DROPIN_PATH), "seconds": window_seconds})
            return {"ok": True, "status": "approved", "request_id": request_id, "payload_hash": payload["payload_hash"], "window_seconds": window_seconds}
        except Exception as exc:
            self.mark_failed_request_best_effort(telegram, payload, str(exc))
            cleanup_ok = close_broad_window()
            if not cleanup_ok:
                self.send_cleanup_critical_alert_best_effort(uid, payload, "run_request_error")
            STATE.set_phase(request_id, RequestPhase.FAILED)
            STATE.clear(request_id)
            append_jsonl(DAEMON_LOG, "request_failed", {"request_id": request_id, "error": str(exc), "cleanup_ok": cleanup_ok})
            return {"ok": False, "status": "daemon_error", "exit_code": 127, "request_id": request_id, "error": str(exc)}

    def handle_close_request(self, message: dict[str, Any]) -> dict[str, Any]:
        uid = peer_uid(self.request)
        request_id = str(message.get("request_id") or "")
        notification = STATE.notification_payload(request_id or None)
        cleanup_ok = close_broad_window()
        STATE.set_phase(request_id, RequestPhase.CLOSED if cleanup_ok else RequestPhase.FAILED)
        if not cleanup_ok:
            if notification is None:
                self.send_cleanup_critical_alert_best_effort(uid, None, "close_request")
            else:
                self.send_cleanup_critical_alert_best_effort_from_snapshot(notification, "close_request", request_id)
        STATE.clear(request_id or None)
        append_jsonl(DAEMON_LOG, "window_closed", {"request_id": request_id, "cleanup_ok": cleanup_ok})
        return {"ok": cleanup_ok, "status": "closed" if cleanup_ok else "cleanup_failed"}

    def handle_lifecycle_event(self, message: dict[str, Any]) -> dict[str, Any]:
        uid = peer_uid(self.request)
        request_id = str(message.get("request_id") or "")
        payload_hash_value = str(message.get("payload_hash") or "")
        phase_value = str(message.get("phase") or "")
        exit_code = message.get("exit_code")
        with STATE.lock:
            request = STATE.active_request
            if request is None:
                return {"ok": False, "status": "not_active", "exit_code": 125, "error": "no active request"}
            if request.request_id != request_id or request.payload_hash != payload_hash_value or request.uid != uid:
                return {"ok": False, "status": "request_mismatch", "exit_code": 125, "error": "lifecycle event does not match active request"}
        if phase_value == "running":
            phase = RequestPhase.RUNNING
            telegram_status = "RUNNING"
            exit_code_int = None
        elif phase_value == "done":
            phase = RequestPhase.DONE
            exit_code_int = int(exit_code)
            telegram_status = f"DONE exit={exit_code_int}"
        elif phase_value == "failed":
            phase = RequestPhase.FAILED
            exit_code_int = int(exit_code) if exit_code is not None else None
            telegram_status = "FAILED" if exit_code_int is None else f"FAILED exit={exit_code_int}"
        else:
            return {"ok": False, "status": "bad_request", "exit_code": 125, "error": f"unknown lifecycle phase: {phase_value}"}

        STATE.set_phase(request_id, phase, exit_code_int)
        with STATE.lock:
            request = STATE.active_request
            payload = request.to_approval_payload() if request is not None else None
        if payload is not None:
            self.mark_approval_messages(uid, payload, telegram_status)
        append_jsonl(DAEMON_LOG, "lifecycle_event", {"request_id": request_id, "phase": phase.value, "exit_code": exit_code_int})
        return {"ok": True, "status": "updated"}

    def mark_approval_messages(self, uid: int, payload: dict[str, Any], status: str) -> None:
        try:
            home = home_for_uid(uid)
            cfg = load_config(home)
            telegram = TelegramClient(read_token(cfg.telegram_bot_token_file))
            for message in payload.get("approval_messages", []):
                chat_id = message.get("chat_id")
                message_id = message.get("message_id")
                if chat_id is not None and message_id is not None:
                    telegram.mark_status(int(chat_id), int(message_id), payload, status)
        except Exception as exc:
            append_jsonl(DAEMON_LOG, "telegram_status_update_failed", {"request_id": payload.get("request_id"), "status": status, "error": str(exc)})

    def mark_failed_request_best_effort(self, telegram: TelegramClient | None, payload: dict[str, Any], error: str) -> None:
        if telegram is None:
            return
        for message in payload.get("approval_messages", []):
            chat_id = message.get("chat_id")
            message_id = message.get("message_id")
            if chat_id is None or message_id is None:
                continue
            try:
                telegram.mark_status(int(chat_id), int(message_id), payload, "FAILED")
            except Exception as exc:
                append_jsonl(
                    DAEMON_LOG,
                    "telegram_status_update_failed",
                    {"request_id": payload.get("request_id"), "status": "FAILED", "error": str(exc), "request_error": error},
                )

    def send_cleanup_critical_alert_best_effort_from_snapshot(
        self,
        notification: tuple[int, dict[str, Any]] | None,
        source: str,
        request_id: str,
    ) -> None:
        if notification is None:
            append_jsonl(
                DAEMON_LOG,
                "cleanup_critical_alert_skipped",
                {"request_id": request_id or None, "source": source, "reason": "no_active_request"},
            )
            return
        uid, payload = notification
        self.send_cleanup_critical_alert_best_effort(uid, payload, source)

    def send_cleanup_critical_alert_best_effort(self, uid: int, payload: dict[str, Any] | None, source: str) -> None:
        request_id = payload.get("request_id") if payload is not None else None
        try:
            home = home_for_uid(uid)
            cfg = load_config(home)
            telegram = TelegramClient(read_token(cfg.telegram_bot_token_file))
            if not cfg.telegram_allowed_user_ids:
                raise ValueError("telegram_allowed_user_ids is empty")
        except Exception as exc:
            append_jsonl(
                DAEMON_LOG,
                "cleanup_critical_alert_failed",
                {"request_id": request_id, "source": source, "error": str(exc)},
            )
            return

        for chat_id in cfg.telegram_allowed_user_ids:
            try:
                message_id = telegram.send_cleanup_critical_alert(int(chat_id), payload, source, str(DROPIN_PATH))
                append_jsonl(
                    DAEMON_LOG,
                    "cleanup_critical_alert_sent",
                    {"request_id": request_id, "source": source, "chat_id": int(chat_id), "message_id": message_id},
                )
            except Exception as exc:
                append_jsonl(
                    DAEMON_LOG,
                    "cleanup_critical_alert_failed",
                    {"request_id": request_id, "source": source, "chat_id": int(chat_id), "error": str(exc)},
                )

    def handle_status(self) -> dict[str, Any]:
        return {"ok": True, "status": "ok", "daemon_pid": os.getpid(), **STATE.status(), "dropin_exists": broad_window_exists()}

    def handle_cancel(self, message: dict[str, Any]) -> dict[str, Any]:
        uid = peer_uid(self.request)
        request_id = str(message.get("request_id") or "")
        notification = STATE.notification_payload(request_id or None)
        cleanup_ok = close_broad_window()
        STATE.set_phase(request_id, RequestPhase.CANCELLED if cleanup_ok else RequestPhase.FAILED)
        if not cleanup_ok:
            if notification is None:
                self.send_cleanup_critical_alert_best_effort(uid, None, "cancel")
            else:
                self.send_cleanup_critical_alert_best_effort_from_snapshot(notification, "cancel", request_id)
        STATE.clear(request_id or None)
        append_jsonl(DAEMON_LOG, "request_cancelled", {"request_id": request_id, "cleanup_ok": cleanup_ok})
        return {"ok": cleanup_ok, "status": "cancelled" if cleanup_ok else "cleanup_failed"}

    def handle_cleanup(self) -> dict[str, Any]:
        uid = peer_uid(self.request)
        notification = STATE.notification_payload()
        cleanup_ok = close_broad_window()
        if not cleanup_ok:
            if notification is None:
                self.send_cleanup_critical_alert_best_effort(uid, None, "cleanup")
            else:
                self.send_cleanup_critical_alert_best_effort_from_snapshot(notification, "cleanup", "")
        STATE.clear(None)
        append_jsonl(DAEMON_LOG, "cleanup", {"cleanup_ok": cleanup_ok})
        return {"ok": cleanup_ok, "status": "clean" if cleanup_ok else "cleanup_failed"}


def mark_approval_messages_from_snapshot(uid: int, payload: dict[str, Any], status: str) -> None:
    handler = RequestHandler.__new__(RequestHandler)
    handler.mark_approval_messages(uid, payload, status)


def send_cleanup_critical_alert_from_snapshot(
    notification: tuple[int, dict[str, Any]] | None,
    source: str,
    request_id: str,
) -> None:
    handler = RequestHandler.__new__(RequestHandler)
    handler.send_cleanup_critical_alert_best_effort_from_snapshot(notification, source, request_id)


def restore_active_request_state(state: DaemonState | None = None) -> RequestLifecycle | None:
    if state is None:
        state = STATE
    restored_request = state.load()
    if restored_request is not None and restored_request.window_expires_at is None:
        append_jsonl(
            DAEMON_LOG,
            "active_request_restore_discarded",
            {"request_id": restored_request.request_id, "phase": restored_request.phase.value, "reason": "window_never_opened"},
        )
        state.clear(restored_request.request_id)
        restored_request = None
    cleanup_ok = close_broad_window()
    if restored_request is not None:
        append_jsonl(
            DAEMON_LOG,
            "active_request_restored",
            {
                "request_id": restored_request.request_id,
                "phase": restored_request.phase.value,
                "window_expires_at": restored_request.window_expires_at,
                "startup_cleanup_ok": cleanup_ok,
            },
        )
        if not cleanup_ok and restored_request.window_expires_at is not None:
            remaining_seconds = max(1, restored_request.window_expires_at - int(time.time()))
            schedule_watchdog(state, restored_request.request_id, remaining_seconds, send_cleanup_critical_alert_from_snapshot, mark_approval_messages_from_snapshot)
    return restored_request


class UnixServer(socketserver.ThreadingUnixStreamServer):
    allow_reuse_address = True
    daemon_threads = True


def run_foreground(socket_path: Path = SOCKET_PATH) -> int:
    if os.geteuid() != 0:
        raise PermissionError("daemon must run as root")
    SOCKET_DIR.mkdir(parents=True, exist_ok=True)
    restore_active_request_state(STATE)
    try:
        socket_path.unlink()
    except FileNotFoundError:
        pass
    server = UnixServer(str(socket_path), RequestHandler)
    os.chmod(socket_path, 0o666)

    def stop(_signum, _frame) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    append_jsonl(DAEMON_LOG, "daemon_started", {"socket": str(socket_path)})
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        close_broad_window()
        server.server_close()
        socket_path.unlink(missing_ok=True)
        append_jsonl(DAEMON_LOG, "daemon_stopped", {})
    return 0
