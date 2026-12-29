import asyncio
import json
import os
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

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8924576471:AAEL9zOylDiHWM2nlz899bvwpoYC8JppRLU")
OWNER_IDS = {8590714243}
VALID_REGIONS = ["BD", "IND", "SG", "ID", "ME", "PK"]
MAX_COUNT = 1000

# Proxy pool (socks5h:// বা http://) — ফাঁকা রাখলে Tor control fallback ব্যবহার হবে
PROXY_POOL = [
    # "socks5h://user:pass@ip1:port",
    # "http://ip2:port",
]
ROTATE_INTERVAL = 60  # সেকেন্ড (১ মিনিট)

TOR_CONTROL_HOST = "127.0.0.1"
TOR_CONTROL_PORT = 9051
TOR_CONTROL_PASSWORD = os.getenv("TOR_CONTROL_PASSWORD", "")
TOR_SOCKS_PROXY = os.getenv("TOR_PROXY", "socks5h://127.0.0.1:9050")

BTN_GEN = "Generate (10 IND)"
BTN_CUSTOM = "Custom Gen"
BTN_IP_STATUS = "IP Status"
BTN_ROTATE_IP = "Rotate IP Now"
BTN_ADMINS = "Admins"
BTN_ADD_ADMIN = "Add Admin"
BTN_DEL_ADMIN = "Remove Admin"
BTN_BACK = "Back"


class IPRotator:
    def __init__(self, proxies: list[str], interval: int = 60):
        self.proxies = proxies
        self.interval = interval
        self.idx = 0
        self.last_rotate = 0.0
        self.current_proxy: str | None = None
        self.mode = "DIRECT"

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

    def rotate_if_needed(self, force: bool = False) -> tuple[str | None, str]:
        now = time.monotonic()
        if not force and self.last_rotate and (now - self.last_rotate) < self.interval:
            return self.current_proxy, self.mode

        self.last_rotate = now
        if self.proxies:
            self.current_proxy = self.proxies[self.idx % len(self.proxies)]
            self.idx += 1
            self.mode = "PROXY_POOL"
        elif self._signal_tor_newnym():
            self.current_proxy = TOR_SOCKS_PROXY
            self.mode = "TOR_NEWNYM"
        else:
            self.current_proxy = None
            self.mode = "DIRECT"
        return self.current_proxy, self.mode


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
        [KeyboardButton(BTN_GEN), KeyboardButton(BTN_CUSTOM)],
        [KeyboardButton(BTN_IP_STATUS), KeyboardButton(BTN_ROTATE_IP)],
    ]
    if is_owner(uid):
        rows.append([KeyboardButton(BTN_ADMINS)])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def admin_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(BTN_ADD_ADMIN), KeyboardButton(BTN_DEL_ADMIN)],
            [KeyboardButton(BTN_BACK)],
        ],
        resize_keyboard=True,
    )


def export_account_json(start_time: float, combined_output: str, count: int, region: str, prefix: str, active: str) -> Path:
    candidates = []
    for p in BASE_DIR.rglob("*.json"):
        if p.name in {"admins.json", ACCOUNT_JSON_PATH.name}:
            continue
        try:
            if p.stat().st_mtime >= start_time - 2:
                candidates.append(p)
        except OSError:
            continue

    if candidates:
        latest = max(candidates, key=lambda x: x.stat().st_mtime)
        shutil.copyfile(latest, ACCOUNT_JSON_PATH)
        return ACCOUNT_JSON_PATH

    # Fallback: কোনো .json ফাইল না পেলে আউটপুট থেকে account.json তৈরি করা
    lines = [line.strip() for line in combined_output.splitlines() if line.strip()]
    fallback_data = {
        "meta": {
            "count": count,
            "region": region,
            "prefix": prefix,
            "active": active,
            "generated_at": int(time.time()),
            "ip_mode": rotator.mode,
            "proxy": rotator.current_proxy or "direct",
        },
        "lines": lines,
    }
    ACCOUNT_JSON_PATH.write_text(
        json.dumps(fallback_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return ACCOUNT_JSON_PATH


async def background_ip_rotator():
    while True:
        await asyncio.sleep(ROTATE_INTERVAL)
        rotator.rotate_if_needed(force=True)


async def run_generator(update: Update, count: int, region: str, prefix: str, active: str):
    if not APP_PATH.exists():
        await update.message.reply_text("Error: /app/app.py পাওয়া যায়নি। Repo-তে app.py যুক্ত করুন।")
        return

    proxy, mode = rotator.rotate_if_needed(force=False)
    msg = await update.message.reply_text(
        f"Running: count={count}, region={region}, prefix={prefix}, active={active}\n"
        f"IP Mode: {mode} ({proxy or 'direct'})"
    )
    payload = f"{count}\n{region}\n{prefix}\n{active}\n"

    child_env = os.environ.copy()
    if proxy:
        child_env["HTTP_PROXY"] = proxy
        child_env["HTTPS_PROXY"] = proxy
        child_env["ALL_PROXY"] = proxy

    start_time = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(APP_PATH)],
            input=payload,
            text=True,
            capture_output=True,
            env=child_env,
            timeout=300,
        )
        combined = (proc.stdout or "") + (f"\n[STDERR]\n{proc.stderr}" if proc.stderr else "")
        combined = combined.strip() or "No output."

        out_txt = BASE_DIR / f"output_{update.effective_user.id}.txt"
        out_txt.write_text(combined, encoding="utf-8")

        if len(combined) <= 3500:
            await msg.edit_text(f"<pre>{combined}</pre>", parse_mode="HTML")
        else:
            await msg.edit_text("Output বড় হওয়ায় log ফাইল পাঠানো হচ্ছে।")
            with out_txt.open("rb") as fh:
                await update.message.reply_document(document=fh, filename=out_txt.name)

        json_path = export_account_json(start_time, combined, count, region, prefix, active)
        with json_path.open("rb") as fh:
            await update.message.reply_document(document=fh, filename="account.json")

    except subprocess.TimeoutExpired:
        await msg.edit_text("Timeout: process শেষ হয়নি।")
    except Exception as exc:
        await msg.edit_text(f"Error: {exc}")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_authorized(uid):
        await update.message.reply_text("Unauthorized.")
        return
    context.user_data.clear()
    await update.message.reply_text("Menu ready.", reply_markup=main_menu(uid))


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_authorized(uid):
        await update.message.reply_text("Unauthorized.")
        return

    text = (update.message.text or "").strip()
    state = context.user_data.get("state")

    if text == BTN_BACK:
        context.user_data.pop("state", None)
        await update.message.reply_text("Main menu.", reply_markup=main_menu(uid))
        return

    if text == BTN_IP_STATUS:
        remaining = (
            max(0, int(ROTATE_INTERVAL - (time.monotonic() - rotator.last_rotate)))
            if rotator.last_rotate
            else 0
        )
        await update.message.reply_text(
            f"Mode: {rotator.mode}\nCurrent: {rotator.current_proxy or 'direct'}\nNext rotate: ~{remaining}s"
        )
        return

    if text == BTN_ROTATE_IP:
        proxy, mode = rotator.rotate_if_needed(force=True)
        await update.message.reply_text(f"Rotated -> Mode: {mode}\nProxy: {proxy or 'direct'}")
        return

    if text == BTN_GEN:
        await run_generator(update, 10, "IND", "SOURAV", "Y")
        return

    if text == BTN_CUSTOM:
        context.user_data["state"] = "wait_custom"
        await update.message.reply_text(
            f"লিখুন: <count> <region> <prefix> <Y/N>\nউদাহরণ: 25 IND SOURAV Y (Max: {MAX_COUNT})"
        )
        return

    if text == BTN_ADMINS and is_owner(uid):
        admins = load_admins()
        await update.message.reply_text(
            f"Total admins: {len(admins)}\nIDs: {sorted(admins) or 'None'}",
            reply_markup=admin_menu(),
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

    if state == "wait_custom":
        parts = text.split()
        if len(parts) != 4 or not parts[0].isdigit():
            await update.message.reply_text("Format ভুল। উদাহরণ: 25 IND SOURAV Y")
            return
        count = int(parts[0])
        region = parts[1].upper()
        prefix = parts[2]
        active = parts[3].upper()
        if count < 1 or count > MAX_COUNT or region not in VALID_REGIONS or active not in {"Y", "N"}:
            await update.message.reply_text(
                f"Count 1-{MAX_COUNT}, region BD/IND/SG/ID/ME/PK, active Y/N হতে হবে।"
            )
            return
        context.user_data.pop("state", None)
        await run_generator(update, count, region, prefix, active)
        return

    if state == "wait_add_admin" and is_owner(uid):
        if not text.isdigit():
            await update.message.reply_text("শুধু সংখ্যায় ID দিন।")
            return
        admins = load_admins()
        admins.add(int(text))
        save_admins(admins)
        context.user_data.pop("state", None)
        await update.message.reply_text(f"Admin added: {text}", reply_markup=admin_menu())
        return

    if state == "wait_del_admin" and is_owner(uid):
        if not text.isdigit():
            await update.message.reply_text("শুধু সংখ্যায় ID দিন।")
            return
        admins = load_admins()
        admins.discard(int(text))
        save_admins(admins)
        context.user_data.pop("state", None)
        await update.message.reply_text(f"Admin removed: {text}", reply_markup=admin_menu())
        return

    await update.message.reply_text("Button ব্যবহার করুন।", reply_markup=main_menu(uid))


async def post_init(application):
    application.create_task(background_ip_rotator())


def main():
    app = ApplicationBuilder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.run_polling()


if __name__ == "__main__":
    main()
