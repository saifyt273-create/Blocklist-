import asyncio
import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from telegram import KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

BASE_DIR = Path(__file__).resolve().parent
APP_PATH = BASE_DIR / "app.py"
ADMINS_FILE = BASE_DIR / "admins.json"
ACCOUNT_JSON_PATH = BASE_DIR / "account.json"
SITAL_JSON_PATH = BASE_DIR / "SITAL.json"
MERGED_JSON_PATH = BASE_DIR / "accounts_merged.json"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8924576471:AAHBGFC9L-MBB0Zo28lRmklTdikXjTHgzh4")
OWNER_IDS = {8590714243}
VALID_REGIONS = ["BD", "IND", "SG", "ID", "ME", "PK"]
MAX_COUNT = 1000

DEFAULT_PREFIX = os.getenv("GUEST_PREFIX", "SOURAV")
DEFAULT_ACTIVE = os.getenv("GUEST_ACTIVE", "Y")

PROXY_POOL: list[str] = []
ROTATE_INTERVAL = 60
APP_TIMEOUT_SECONDS = 1800  # 30 minutes

TOR_SOCKS_HOST = "127.0.0.1"
TOR_SOCKS_PORT = 9050
TOR_CONTROL_HOST = "127.0.0.1"
TOR_CONTROL_PORT = 9051
TOR_CONTROL_PASSWORD = os.getenv("TOR_CONTROL_PASSWORD", "")
TOR_SOCKS_PROXY = os.getenv("TOR_PROXY", f"socks5h://{TOR_SOCKS_HOST}:{TOR_SOCKS_PORT}")

BTN_GEN_BD = "🇧🇩 Generate BD"
BTN_GEN_IND = "🇮🇳 Generate IND"
BTN_STATUS = "📊 System Status"
BTN_SYS_CHECK = "🩺 System Check"
BTN_ROTATE_TOR = "🔄 Rotate Tor IP"
BTN_ADMIN_LIST = "👥 Admin List"
BTN_ADD_ADMIN = "➕ Add Admin"
BTN_DEL_ADMIN = "➖ Remove Admin"
BTN_HOW_TO_USE = "ℹ️ How to Use"

BTN_10_IDS = "10 IDs"
BTN_50_IDS = "50 IDs"
BTN_100_IDS = "100 IDs"
BTN_BACK = "⬅️ Back"

JOB_LOCK = asyncio.Lock()
JOB_RUNNING = False
ROTATOR_TASK: asyncio.Task | None = None

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x1b\][^\x07]*\x07|\[(?:H|2J|3J)")


def clean_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _tcp_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _fetch_exit_ip_via_tor() -> str:
    if not _tcp_open(TOR_SOCKS_HOST, TOR_SOCKS_PORT):
        return "Tor 9050 closed"
    curl_bin = shutil.which("curl")
    if not curl_bin:
        return "curl missing"
    for url in ("https://api.ipify.org", "https://ifconfig.me/ip"):
        try:
            proc = subprocess.run(
                [
                    curl_bin,
                    "-sS",
                    "--max-time",
                    "12",
                    "--socks5-hostname",
                    f"{TOR_SOCKS_HOST}:{TOR_SOCKS_PORT}",
                    url,
                ],
                text=True,
                capture_output=True,
                timeout=18,
            )
            ip = (proc.stdout or "").strip()
            if proc.returncode == 0 and ip:
                return ip
        except Exception:
            continue
    return "Unavailable"


class IPRotator:
    def __init__(self, proxies: list[str], interval: int = 60):
        self.proxies = proxies
        self.interval = interval
        self.idx = 0
        self.last_rotate = 0.0
        self.current_proxy: str | None = None
        self.mode = "DIRECT"
        self.last_exit_ip: str = "Unknown"

    def _signal_tor_newnym(self) -> bool:
        try:
            with socket.create_connection((TOR_CONTROL_HOST, TOR_CONTROL_PORT), timeout=3) as s:
                auth = (
                    f'AUTHENTICATE "{TOR_CONTROL_PASSWORD}"\r\n'
                    if TOR_CONTROL_PASSWORD
                    else "AUTHENTICATE\r\n"
                )
                s.sendall(auth.encode())
                if b"250" not in s.recv(1024):
                    return False
                s.sendall(b"SIGNAL NEWNYM\r\n")
                return b"250" in s.recv(1024)
        except Exception:
            return False

    def rotate_sync(self, force: bool = False) -> tuple[str | None, str, str]:
        now = time.monotonic()
        if not force and self.last_rotate and (now - self.last_rotate) < self.interval:
            return self.current_proxy, self.mode, self.last_exit_ip

        self.last_rotate = now
        if self.proxies:
            self.current_proxy = self.proxies[self.idx % len(self.proxies)]
            self.idx += 1
            self.mode = "PROXY_POOL"
            self.last_exit_ip = self.current_proxy
        elif self._signal_tor_newnym():
            self.current_proxy = TOR_SOCKS_PROXY
            self.mode = "TOR_NEWNYM"
            time.sleep(1.5)
            self.last_exit_ip = _fetch_exit_ip_via_tor()
        else:
            self.current_proxy = None
            self.mode = "DIRECT"
            self.last_exit_ip = "Unavailable"
        return self.current_proxy, self.mode, self.last_exit_ip


rotator = IPRotator(PROXY_POOL, ROTATE_INTERVAL)


def load_admins() -> set[int]:
    if not ADMINS_FILE.exists():
        return set()
    try:
        data = json.loads(ADMINS_FILE.read_text(encoding="utf-8"))
        return {int(x) for x in data}
    except Exception:
        return set()


def save_admins(admins: set[int]) -> None:
    ADMINS_FILE.write_text(json.dumps(sorted(admins)), encoding="utf-8")


def is_owner(uid: int) -> bool:
    return uid in OWNER_IDS


def is_authorized(uid: int) -> bool:
    return uid in OWNER_IDS or uid in load_admins()


def main_menu(uid: int) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(BTN_GEN_BD), KeyboardButton(BTN_GEN_IND)],
        [KeyboardButton(BTN_STATUS), KeyboardButton(BTN_SYS_CHECK)],
        [KeyboardButton(BTN_ROTATE_TOR), KeyboardButton(BTN_HOW_TO_USE)],
    ]
    if is_owner(uid):
        rows.append([KeyboardButton(BTN_ADMIN_LIST), KeyboardButton(BTN_ADD_ADMIN)])
        rows.append([KeyboardButton(BTN_DEL_ADMIN)])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def amount_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(BTN_10_IDS), KeyboardButton(BTN_50_IDS)],
            [KeyboardButton(BTN_100_IDS), KeyboardButton(BTN_BACK)],
        ],
        resize_keyboard=True,
    )


async def safe_edit_or_reply(update: Update, msg, text: str, parse_mode: str | None = None):
    if msg is not None:
        try:
            await msg.edit_text(text, parse_mode=parse_mode)
            return
        except Exception:
            pass
    if update.message is not None:
        await update.message.reply_text(text, parse_mode=parse_mode)


def _merge_accounts_into_master(new_items: list) -> int:
    existing: list = []
    if MERGED_JSON_PATH.exists():
        try:
            parsed = json.loads(clean_ansi(MERGED_JSON_PATH.read_text(encoding="utf-8")))
            if isinstance(parsed, list):
                existing = parsed
        except Exception:
            existing = []

    seen = set()
    merged: list = []
    for item in existing + new_items:
        key = json.dumps(item, sort_keys=True, ensure_ascii=False) if isinstance(item, dict) else str(item)
        if key not in seen:
            seen.add(key)
            merged.append(item)

    MERGED_JSON_PATH.write_text(
        json.dumps(merged, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return len(merged)


def resolve_real_account_json(start_time: float, allow_older: bool = False) -> tuple[Path | None, int, int]:
    for path in (ACCOUNT_JSON_PATH, SITAL_JSON_PATH):
        if not path.exists():
            continue
        try:
            if not allow_older and path.stat().st_mtime < start_time - 5:
                continue
            raw = clean_ansi(path.read_text(encoding="utf-8"))
            data = json.loads(raw)
            if isinstance(data, list) and len(data) > 0:
                if path != ACCOUNT_JSON_PATH:
                    ACCOUNT_JSON_PATH.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                total_merged = _merge_accounts_into_master(data)
                return ACCOUNT_JSON_PATH, len(data), total_merged
        except Exception:
            continue
    return None, 0, 0


def _run_app_sync(payload: str, child_env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(APP_PATH)],
        input=payload,
        text=True,
        capture_output=True,
        env=child_env,
        timeout=APP_TIMEOUT_SECONDS,
    )


async def background_ip_rotator():
    while True:
        await asyncio.sleep(ROTATE_INTERVAL)
        try:
            await asyncio.to_thread(rotator.rotate_sync, True)
        except Exception:
            pass


async def run_batch_generation(update: Update, region: str, count: int):
    global JOB_RUNNING
    if JOB_LOCK.locked():
        await update.message.reply_text("⚠️ A generation task is already running!")
        return

    async with JOB_LOCK:
        JOB_RUNNING = True
        start_time = time.time()
        status_msg = None
        try:
            if not APP_PATH.exists():
                await update.message.reply_text(
                    "❌ Error: /app/app.py পাওয়া যায়নি। Repo-তে app.py যুক্ত করুন।"
                )
                return

            proxy, mode, exit_ip = await asyncio.to_thread(rotator.rotate_sync, False)
            status_msg = await update.message.reply_text(
                "🚀 Initializing Tor Batch Generation...\n\n"
                f"🌐 Server: {region}\n"
                f"🎯 Target: {count} IDs\n"
                f"⏳ Timeout Limit: 30 min\n"
                f"📊 Progress: 0/{count} (0%)\n"
                f"🔌 IP Mode: {mode}\n"
                f"🌍 Exit IP: {exit_ip}"
            )

            payload = f"{count}\n{region}\n{DEFAULT_PREFIX}\n{DEFAULT_ACTIVE}\n"
            child_env = os.environ.copy()
            child_env["TERM"] = "xterm-256color"
            if proxy:
                child_env["HTTP_PROXY"] = proxy
                child_env["HTTPS_PROXY"] = proxy
                child_env["ALL_PROXY"] = proxy

            run_task = asyncio.create_task(asyncio.to_thread(_run_app_sync, payload, child_env))

            elapsed = 0
            while not run_task.done():
                await asyncio.sleep(15)
                if run_task.done():
                    break
                elapsed += 15
                pct = min(95, int((elapsed / APP_TIMEOUT_SECONDS) * 100))
                try:
                    await status_msg.edit_text(
                        "🚀 Tor Batch Generation Running...\n\n"
                        f"🌐 Server: {region}\n"
                        f"🎯 Target: {count} IDs\n"
                        f"📊 Progress: ~{pct}% ({elapsed}s / 1800s)\n"
                        f"🔌 IP Mode: {mode}"
                    )
                except Exception:
                    pass

            proc = await run_task
            combined = (proc.stdout or "") + (f"\n[STDERR]\n{proc.stderr}" if proc.stderr else "")
            combined = clean_ansi(combined).strip() or "No output."

            real_json, account_count, total_merged = resolve_real_account_json(start_time)
            pct_final = min(100, int((account_count / max(1, count)) * 100))

            out_txt = BASE_DIR / f"output_{update.effective_user.id}.txt"
            out_txt.write_text(combined, encoding="utf-8")

            summary = (
                "✅ Batch Finished\n\n"
                f"🌐 Server: {region}\n"
                f"🎯 Target: {count} IDs\n"
                f"📊 Generated: {account_count}/{count} ({pct_final}%)\n"
                f"📦 Merged Total: {total_merged}"
            )

            if len(combined) <= 2800:
                await safe_edit_or_reply(
                    update,
                    status_msg,
                    f"{summary}\n\n<pre>{html.escape(combined)}</pre>",
                    parse_mode="HTML",
                )
            else:
                await safe_edit_or_reply(update, status_msg, summary, parse_mode=None)
                with out_txt.open("rb") as fh:
                    await update.message.reply_document(document=fh, filename=out_txt.name)

            if real_json and real_json.exists():
                with real_json.open("rb") as fh:
                    await update.message.reply_document(document=fh, filename="account.json")
                if MERGED_JSON_PATH.exists():
                    with MERGED_JSON_PATH.open("rb") as fh:
                        await update.message.reply_document(document=fh, filename="accounts_merged.json")
            else:
                reason = (
                    "429 rate-limit detected."
                    if "429" in combined
                    else "No JSON account list generated."
                )
                await update.message.reply_text(
                    f"⚠️ 0/{count} accounts generated ({reason}) — fallback account.json পাঠানো হয়নি।"
                )

        except subprocess.TimeoutExpired as exc:
            partial_out = clean_ansi((exc.stdout or "") + (exc.stderr or "")).strip()
            out_txt = BASE_DIR / f"output_{update.effective_user.id}.txt"
            if partial_out:
                out_txt.write_text(partial_out, encoding="utf-8")

            real_json, account_count, total_merged = resolve_real_account_json(
                start_time, allow_older=True
            )
            await safe_edit_or_reply(
                update,
                status_msg,
                "⏱️ Timeout (30 min): process শেষ হয়নি।\n"
                f"📊 Partial Found: {account_count} (Merged Total: {total_merged})",
            )
            if partial_out and out_txt.exists():
                with out_txt.open("rb") as fh:
                    await update.message.reply_document(document=fh, filename=out_txt.name)
            if real_json and real_json.exists():
                with real_json.open("rb") as fh:
                    await update.message.reply_document(document=fh, filename="account.json")
        except Exception as exc:
            await update.message.reply_text(f"❌ Error: {exc}")
        finally:
            JOB_RUNNING = False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_authorized(uid):
        await update.message.reply_text("Unauthorized.")
        return
    context.user_data.clear()
    await update.message.reply_text("GAST ACCOUNT BOT ready.", reply_markup=main_menu(uid))


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_authorized(uid):
        await update.message.reply_text("Unauthorized.")
        return

    text = (update.message.text or "").strip()
    state = context.user_data.get("state")

    if text == BTN_BACK:
        context.user_data.clear()
        await update.message.reply_text("Main menu.", reply_markup=main_menu(uid))
        return

    if text == BTN_GEN_BD:
        context.user_data["selected_region"] = "BD"
        context.user_data["state"] = "wait_amount"
        await update.message.reply_text(
            "🇧🇩 BD SERVER SELECTED\n\n"
            f"Select a preset amount below or type a custom number (1 - {MAX_COUNT}):",
            reply_markup=amount_menu(),
        )
        return

    if text == BTN_GEN_IND:
        context.user_data["selected_region"] = "IND"
        context.user_data["state"] = "wait_amount"
        await update.message.reply_text(
            "🇮🇳 IND SERVER SELECTED\n\n"
            f"Select a preset amount below or type a custom number (1 - {MAX_COUNT}):",
            reply_markup=amount_menu(),
        )
        return

    if text == BTN_STATUS:
        context.user_data.clear()
        remaining = (
            max(0, int(ROTATE_INTERVAL - (time.monotonic() - rotator.last_rotate)))
            if rotator.last_rotate
            else 0
        )
        admins = load_admins()
        await update.message.reply_text(
            "📊 System Status\n\n"
            f"• Job Running: {'Yes' if JOB_RUNNING else 'No'}\n"
            f"• Tor/IP Mode: {rotator.mode}\n"
            f"• Last Exit IP: {rotator.last_exit_ip}\n"
            f"• Next Auto Rotate: ~{remaining}s\n"
            f"• Timeout Limit: 30 min\n"
            f"• Admins: {len(admins)}"
        )
        return

    if text == BTN_SYS_CHECK:
        context.user_data.clear()
        app_ok = APP_PATH.exists()
        openssl_ok = shutil.which("openssl") is not None
        socks_ok = _tcp_open(TOR_SOCKS_HOST, TOR_SOCKS_PORT)
        ctrl_ok = _tcp_open(TOR_CONTROL_HOST, TOR_CONTROL_PORT)
        exit_ip = await asyncio.to_thread(_fetch_exit_ip_via_tor)
        await update.message.reply_text(
            "🩺 System Check\n\n"
            f"• app.py: {'OK' if app_ok else 'Missing'}\n"
            f"• openssl: {'OK' if openssl_ok else 'Missing'}\n"
            f"• Tor SOCKS (9050): {'Open' if socks_ok else 'Closed'}\n"
            f"• Tor Control (9051): {'Open' if ctrl_ok else 'Closed'}\n"
            f"• Exit IP: {exit_ip}"
        )
        return

    if text == BTN_ROTATE_TOR:
        context.user_data.clear()
        wait_msg = await update.message.reply_text("🔄 Rotating Tor IP...")
        _, mode, exit_ip = await asyncio.to_thread(rotator.rotate_sync, True)
        await safe_edit_or_reply(
            update,
            wait_msg,
            f"✅ Tor IP Rotated Successfully!\n"
            f"🌐 New Exit IP: {exit_ip}\n"
            f"🔌 Mode: {mode}",
        )
        return

    if text == BTN_HOW_TO_USE:
        context.user_data.clear()
        await update.message.reply_text(
            "ℹ️ How to Use\n\n"
            "1. Generate BD বা Generate IND চাপুন।\n"
            "2. 10 IDs / 50 IDs / 100 IDs চাপুন অথবা 1–1000 এর মধ্যে সংখ্যা লিখুন।\n"
            "3. System Check দিয়ে Tor, openssl ও Exit IP যাচাই করুন।\n"
            "4. Account তৈরি হলে account.json ও accounts_merged.json চ্যাটে পাবেন।"
        )
        return

    if text == BTN_ADMIN_LIST and is_owner(uid):
        context.user_data.clear()
        admins = sorted(load_admins())
        await update.message.reply_text(
            f"👥 Admin List ({len(admins)})\n" + ("\n".join(map(str, admins)) if admins else "None")
        )
        return

    if text == BTN_ADD_ADMIN and is_owner(uid):
        context.user_data["state"] = "wait_add_admin"
        await update.message.reply_text("নতুন admin-এর numeric Telegram ID পাঠান।")
        return

    if text == BTN_DEL_ADMIN and is_owner(uid):
        context.user_data["state"] = "wait_del_admin"
        await update.message.reply_text("যে admin-কে বাদ দেবেন তার numeric ID পাঠান।")
        return

    if state == "wait_amount":
        region = context.user_data.get("selected_region", "IND")
        preset_map = {BTN_10_IDS: 10, BTN_50_IDS: 50, BTN_100_IDS: 100}
        if text in preset_map:
            count = preset_map[text]
        elif text.isdigit():
            count = int(text)
        else:
            await update.message.reply_text(f"১ থেকে {MAX_COUNT} এর মধ্যে সংখ্যা দিন বা preset বাটন চাপুন।")
            return

        if not (1 <= count <= MAX_COUNT):
            await update.message.reply_text(f"সংখ্যাটি 1 থেকে {MAX_COUNT} এর মধ্যে হতে হবে।")
            return

        context.user_data.clear()
        await update.message.reply_text(
            f"⚡ Starting {region} Generation ({count} IDs)...",
            reply_markup=main_menu(uid),
        )
        await run_batch_generation(update, region, count)
        return

    if state == "wait_add_admin" and is_owner(uid):
        if not text.isdigit():
            await update.message.reply_text("শুধু সংখ্যায় ID দিন।")
            return
        admins = load_admins()
        admins.add(int(text))
        save_admins(admins)
        context.user_data.clear()
        await update.message.reply_text(f"✅ Admin added: {text}", reply_markup=main_menu(uid))
        return

    if state == "wait_del_admin" and is_owner(uid):
        if not text.isdigit():
            await update.message.reply_text("শুধু সংখ্যায় ID দিন।")
            return
        admins = load_admins()
        admins.discard(int(text))
        save_admins(admins)
        context.user_data.clear()
        await update.message.reply_text(f"🗑️ Admin removed: {text}", reply_markup=main_menu(uid))
        return

    await update.message.reply_text("Button ব্যবহার করুন।", reply_markup=main_menu(uid))


async def post_init(application):
    global ROTATOR_TASK
    loop = asyncio.get_running_loop()
    ROTATOR_TASK = loop.create_task(background_ip_rotator())


async def post_shutdown(application):
    global ROTATOR_TASK
    if ROTATOR_TASK and not ROTATOR_TASK.done():
        ROTATOR_TASK.cancel()


def main():
    app = (
        ApplicationBuilder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.run_polling()


if __name__ == "__main__":
    main()
