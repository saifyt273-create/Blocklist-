import hashlib
import hmac
import ipaddress
import json
import os
import random
import re
import secrets
import socket
import string
import threading
import time
import uuid
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import requests
import telebot
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from telebot import types

# ═══════════════ TELEGRAM BOT & ADMIN CONFIG ═══════════════
BOT_TOKEN = (os.getenv("BOT_TOKEN") or "8924576471:AAH4k-loKGQAcspsaaGbIQ5RvbczQ4Dlp-A").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable set koro.")

OWNER_IDS = [8590714243]
for extra in os.getenv("EXTRA_OWNER_IDS", "").split(","):
    extra = extra.strip()
    if extra.isdigit() and int(extra) not in OWNER_IDS:
        OWNER_IDS.append(int(extra))

ADMIN_FILE = "admins.json"
ACCOUNTS_FILE = "accounts.json"
TOKEN_CACHE_FILE = "token_cache.json"
PROXIES_FILE = "proxies.txt"

FILE_LOCK = threading.Lock()
STATE_LOCK = threading.Lock()
MAX_LIMIT = 1000

ACTIVE_JOB = {
    "running": False,
    "job_id": None,
    "chat_id": None,
    "region": None,
    "target": 0,
    "done": 0,
    "stop_event": threading.Event(),
}

def load_admins():
    admins = list(OWNER_IDS)
    if os.path.exists(ADMIN_FILE):
        try:
            with open(ADMIN_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    for item in data:
                        uid = int(item)
                        if uid not in admins:
                            admins.append(uid)
        except Exception:
            pass
    return admins

def save_admins(admin_list):
    merged = list(dict.fromkeys(OWNER_IDS + [int(x) for x in admin_list]))
    with FILE_LOCK:
        tmp = ADMIN_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2)
        os.replace(tmp, ADMIN_FILE)
    return merged

ADMIN_IDS = load_admins()

def is_owner(user_id):
    return int(user_id) in OWNER_IDS

def is_admin(user_id):
    return int(user_id) in ADMIN_IDS

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ═══════════════ NETWORK & TOR PROXY ═══════════════
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.filterwarnings("ignore")

TOR_SOCKS_URL = os.getenv("TOR_PROXY", "socks5h://127.0.0.1:9050")
TOR_PROXY = {"http": TOR_SOCKS_URL, "https": TOR_SOCKS_URL}
USE_TOR = os.getenv("USE_TOR", "1") == "1"
TOR_CONTROL_HOST = os.getenv("TOR_CONTROL_HOST", "127.0.0.1")
TOR_CONTROL_PORT = int(os.getenv("TOR_CONTROL_PORT", "9051"))
TOR_ROTATE_INTERVAL = int(os.getenv("TOR_ROTATE_INTERVAL", "60"))

_TOR_ROTATE_LOCK = threading.Lock()
_LAST_TOR_ROTATE = 0.0

def rotate_tor_ip(force=False):
    global _LAST_TOR_ROTATE
    with _TOR_ROTATE_LOCK:
        now = time.time()
        if not force and (now - _LAST_TOR_ROTATE < 10):
            return False
        try:
            with socket.create_connection((TOR_CONTROL_HOST, TOR_CONTROL_PORT), timeout=3) as s:
                s.sendall(b'AUTHENTICATE ""\r\nSIGNAL NEWNYM\r\nQUIT\r\n')
                s.recv(1024)
            _LAST_TOR_ROTATE = time.time()
            time.sleep(1.5)
            return True
        except Exception:
            return False

def get_current_tor_ip():
    proxies = TOR_PROXY if USE_TOR else None
    try:
        r = requests.get("https://api.ipify.org", proxies=proxies, timeout=6, verify=False)
        if r.status_code == 200:
            return r.text.strip()
    except Exception:
        pass
    return "Disconnected / Checking..."

def _auto_tor_rotator(interval=60):
    while True:
        time.sleep(interval)
        if not USE_TOR:
            continue
        with STATE_LOCK:
            busy = ACTIVE_JOB["running"]
        # Batch cholar somoy force rotate hole active request break korte pare; idle thakle rotate safe
        if not busy:
            rotate_tor_ip(force=True)

class ProxyPool:
    def __init__(self):
        self.proxies = []
        self.index = 0
        self.lock = threading.Lock()

    def load(self):
        loaded = []
        if os.path.exists(PROXIES_FILE):
            with open(PROXIES_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    p = line.strip()
                    if p and not p.startswith("#"):
                        loaded.append(p)
        with self.lock:
            self.proxies = loaded

    def enabled(self):
        with self.lock:
            return bool(self.proxies)

    def current(self):
        with self.lock:
            if not self.proxies:
                return None
            p = self.proxies[self.index % len(self.proxies)]
            self.index = (self.index + 1) % len(self.proxies)
            return p

proxy_pool = ProxyPool()
proxy_pool.load()

# ═══════════════ OB56 CONFIG ═══════════════
AES_KEY = b"4>!?DMF*4U+:T$.4"
AES_IV = b"tru1*eN!tIC.b}j~"

CLIENT_ID = "100067"
CLIENT_SECRET = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
APP_VERSION = "2.136.1"
CLIENT_VERSION = "1.135.4"
RELEASE_TAG = "OB56"
UNITY_VERSION = "2018.4.12f1"
UNITY_UA = f"UnityPlayer/{UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"
EQUIP_UNITY_VERSION = "2022.3.47f1"
EQUIP_UA = "UnityPlayer/2022.3.47f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"

NICK_PREFIX = "@pyyyy_"

REGIONS = {
    "IND": "hi", "BD": "bn", "PK": "ur", "ME": "ar",
    "ID": "id", "VN": "vi", "TH": "th", "TW": "zh",
    "CIS": "ru", "SAC": "es", "BR": "pt",
}

XOR_KEY = [
    0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,
    0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,
]

FIELD_22 = bytes.fromhex(
    "4747524501010100620200001052aa0d669c6a368f08338060d2ee0690053af8"
    "4a41edcd3558556ec10f24f46c93ac64ca41a16732c46a2cb071246a79b89290"
    "32f9e1b6f4ef331bd53cabf29b09b97349a46e9863c0314e1a0d80819fef8aab"
    "f03876b3d037db354a7ccb5c1bce96411fb3753f6f50e44c69c4ed617fa30efb"
    "8ffc0517ff2f636739be1f304d999cfd6fd48bf69454199794c3dc88f55a4bdb"
    "d66534d5a061359cdfd1fb680cd37918df9fdb3cf7d80067b0a3506c90063cf6"
    "2b2ccec11e23913a2fd7c4ef091331967bb518a5ad1e551146b90821be800883"
    "abadde39d6c80a5d798611466c748f075481806c5842ce45e6bd4e3368ec08fe"
    "2ec41ceb880cd86249eb71693f79f0bccf9e590c3fae12519fe08c7a1905d092"
    "7690109e0df28574bb14847225db1a59230e6662ed7730e15ff9a6c815cb41b4"
    "20edeada735a4b03e181037c37c2c850257311df2f07b0a56e759372cbd0268e"
    "3f13a292ee4373e38ab5096e0342a5e0d7fec6da2bbc265d74baadd2b24ee4f7"
    "4862f82c21d6694bac53f8ce80312a30068a6276a641c19b11d0305c6fe2f531"
    "ac7de578b29f543697f5c73663e6f23aa15277b6122dcd4d4171e38f9ac0b173"
    "f39c58416a16c5c1f4a35acd065ce78f449cf538a249339e763272d458e4ed86"
    "c976591a9c066b3a37111e44091eb6b5a795249f3e5145db022a6055f2cc6759"
    "36391312f688f89627845df222a91156555225be36f9714a0ba50246d0f003bd"
    "a3c9c1292ab73b4f79635ddd023218eda93a302d79e023404c14396544a930b9"
    "8ed54771aca7fec10d095587685b473e81a9619764fad9256529dcd6e911f4f4"
    "629612287d4ee3ec5389f6ec4ec020b0e2aac017232a9197be9e46239ce690fe"
    "5d4872b2e98e651510c971667f3aca8b59f3e9d50e43"
)

FIELD_108 = bytes.fromhex(
    "474752450101010082020000243aa1bf13554be33f0200f6d1767341689308bc"
    "b2ea6977a24ad323be3aad7b0f970045730779eb3f10f98ec4545e7fc20809af"
    "d8b9ac72e102d368fd113c6fdf63de2e115e752baf5f9de63ba60fcfad85e322"
    "d3b8f43f0acf550f20197c806017da72975385ac1b7b60af2a62d17c2cdd4d00"
    "bd79ba4f3ee333332f616c8ac050469ca0da21d28f747dfc1f4341d4cde7dc5a"
    "5b68077ae3193ce4b5af27f051136e7e89730aba2eee8815a8543347bbbb1cd2"
    "bec50fea4f3854a446515374517da113d03a6d5ba41fa40e92a210818dc16330"
    "162541af3cfbb64f959294ddfaffb6a2786008888443b5b62de9a66f935dfcb8"
    "131549899b44ba189660b994e37b05e11f1e6c8a87382334c77c5e6dc12dded7"
    "bdedb9162a20c67b8a68cd796eee4b1d4ccba7afbfb4f333dbd8c2e1244026b9"
    "3dceeb1e105c3ab5b8fc8a81b621a2fa4bb5c6ce3419f5f4a774a5d36d6e4f5a"
    "b1696320b06f00d15df1708f97c45d74fa320492ef57f3efecdc9a2c55e72f42"
    "3db2d801f0c2601f1d4840bd25154d8343af2213fdef18a0e8d8b3465e25a9c7"
    "d53fe048ba8df26ce698a67ae0417f44dd5f0a4800b191e335189b63a9a2e861"
    "bb2906a8965f7c600d2cd30fdc7f3ff76ca3a665236af3d8468e7e97abff75e7"
    "fa5c777e06f94fb7dec27e5895dbb1482c5edac0d152dc2980ca67861198eb4f"
    "c98192a460a4e84f36301bcda484ba20c7732a525581407670ca265c5515971f"
    "44a50b58f0ea226e0a6c787c471d8159933b973781354425723baba8ac941f92"
    "3980b361db944ae691bad32f7cfc0985516e102c9d6f8beab6952eda6109c423"
    "1439f2962a1698b9d5340b25d7c54eeeb3181f29727d5eea11d841344d22accc"
    "0c1fee17e91899dce883bcf1dde6860d8b8954925bd592014865185ac7fd86b4"
    "04189baaea684a857d98ed4b3ea0c2a7f8cdf3d86825"
)

COOKIE_POOL = [
    "datadome=y23Z3X17pgkMHEt5zY8dqxC6BIf7WJMgC0RXNbqifHT7t9zajKe_hegFb1Ie9_7JixXpz7FRGVodOn~mWPk_NrqIIhUOXDYqKOahzoRQcyEy77GWEMcdA9_MqPJeM5qv",
    "datadome=oYpIhVco_RFvLHe_T9KFd5wuY0gcQuNfrlt4rHJY5QOkwv4TGt8gPMK32MbHuBdzJyfXnXlfzNZT_2tHr2kys8AMYT2~T71QP1S78_7Pdx4JLOXdSrflPT6cOX2vsyJh",
    "datadome=xJ8LmPnQvRtYbKc2dWfGhS4eZa9iUjM3oXpN6qT1vR7yL5kC8mB0nD4fH2gE6aJ",
]

DEVICE_POOL = [
    ("Redmi Note 12 Pro", "Android OS 13 / API-33", "Xiaomi"),
    ("Samsung SM-M135F", "Android OS 13 / API-33", "Samsung"),
    ("Realme RMX3630", "Android OS 12 / API-31", "Realme"),
    ("Vivo V2149", "Android OS 13 / API-33", "Vivo"),
    ("OnePlus CPH2411", "Android OS 13 / API-33", "OnePlus"),
    ("Poco M4 Pro 5G", "Android OS 12 / API-31", "Xiaomi"),
]

REGION_URLS = {
    "IND": {"server": "https://loginbp.ppmainecoonghj.com/", "client": "https://clientbp.freefireind.in/"},
    "AMERICA": {"server": "https://loginbp.ppmainecoonghj.com/", "client": "https://client.us.freefiremobile.com/"},
    "OTHERS": {"server": "https://loginbp.ppmainecoonghj.com/", "client": "https://clientbp.ppmainecoonghj.com/"},
}
AMERICA_REGIONS = {"AMERICA", "US", "USA", "NA", "BR", "SAC", "CA", "MX", "LATAM"}
LOGIN_REGION_OVERRIDES = {"BR": "SAC"}
_CHOOSE_ALIASES = {"USA": "US", "NA": "US", "EUROPE": "EU", "CIS": "RU"}

REGION_IP_CIDRS = {
    "IND": ["49.36.0.0/14", "117.192.0.0/12", "106.51.0.0/16", "27.107.0.0/16", "182.64.0.0/11"],
    "BD": ["27.147.128.0/17", "37.111.192.0/19", "114.130.0.0/17", "115.127.0.0/17"],
    "ID": ["36.64.0.0/11", "101.255.0.0/16", "114.120.0.0/13", "180.240.0.0/12"],
    "TH": ["1.46.0.0/15", "27.55.0.0/16", "49.228.0.0/15", "171.96.0.0/13"],
    "VN": ["1.52.0.0/14", "14.160.0.0/11", "27.64.0.0/12", "113.160.0.0/12"],
    "PK": ["39.32.0.0/11", "111.68.96.0/19", "182.176.0.0/12"],
    "ME": ["2.88.0.0/13", "5.100.0.0/14", "37.104.0.0/13", "94.200.0.0/13"],
    "BR": ["177.0.0.0/13", "186.192.0.0/12", "189.0.0.0/11", "200.96.0.0/12"],
    "CIS": ["2.92.0.0/14", "5.136.0.0/13", "31.128.0.0/12"],
    "SAC": ["186.0.0.0/10", "190.0.0.0/11", "200.0.0.0/11"],
    "TW": ["1.160.0.0/12", "36.224.0.0/12", "114.24.0.0/12"],
}

def region_group(region):
    reg = str(region or "IND").upper()
    if reg in ("IND", "IN"):
        return "IND"
    if reg in AMERICA_REGIONS:
        return "AMERICA"
    return "OTHERS"

def region_server(region):
    return REGION_URLS[region_group(region)]["server"].rstrip("/")

def region_client(region):
    return REGION_URLS[region_group(region)]["client"].rstrip("/")

def region_client_ip(region):
    reg = str(region or "IND").upper()
    cidrs = REGION_IP_CIDRS.get(reg) or REGION_IP_CIDRS["IND"]
    try:
        net = ipaddress.ip_network(random.choice(cidrs), strict=False)
        total = 2 ** (32 - net.prefixlen)
        return str(net.network_address + random.randint(1, max(1, total - 2)))
    except Exception:
        return "49.36.128.45"

def apply_ip_headers(headers, client_ip):
    if client_ip:
        headers["X-Forwarded-For"] = client_ip
        headers["X-Real-IP"] = client_ip
        headers["Client-IP"] = client_ip
    return headers

# ═══════════════ CRYPTO / PROTOBUF HELPERS ═══════════════
def enc(plain, key=None, iv=None):
    return AES.new(key or AES_KEY, AES.MODE_CBC, iv or AES_IV).encrypt(pad(plain, AES.block_size))

def ev(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            b |= 0x80
        out.append(b)
        if not n:
            break
    return bytes(out)

def build_proto(fields):
    parts = []
    for k, v in fields.items():
        if isinstance(v, dict):
            nested = build_proto(v)
            parts.append(ev((k << 3) | 2) + ev(len(nested)) + nested)
        elif isinstance(v, int):
            parts.append(ev((k << 3) | 0) + ev(v))
        elif isinstance(v, (str, bytes)):
            e = v.encode() if isinstance(v, str) else v
            parts.append(ev((k << 3) | 2) + ev(len(e)) + e)
    return b"".join(parts)

def read_varint(buf, pos):
    result = shift = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
    raise ValueError("eof")

def parse_proto_raw(buf):
    fields = {}
    pos = 0
    while pos < len(buf):
        key, pos = read_varint(buf, pos)
        fnum, wire = key >> 3, key & 0x7
        if wire == 0:
            val, pos = read_varint(buf, pos)
            fields.setdefault(fnum, []).append(("varint", val))
        elif wire == 2:
            ln, pos = read_varint(buf, pos)
            fields.setdefault(fnum, []).append(("bytes", buf[pos:pos + ln]))
            pos += ln
        elif wire == 5:
            pos += 4
        elif wire == 1:
            pos += 8
        else:
            break
    return fields

def bytes_to_str(b):
    try:
        s = b.decode("utf-8")
        if s and "\x00" not in s and sum(1 for c in s if c.isprintable()) / len(s) > 0.9:
            return s
    except Exception:
        pass
    return None

def find_proto(raw, require_token=False):
    for off in range(min(200, len(raw))):
        try:
            fields = parse_proto_raw(raw[off:])
        except Exception:
            continue
        if require_token:
            has_jwt = any(
                wt == "bytes" and bytes_to_str(v) and bytes_to_str(v).startswith("eyJ")
                for entries in fields.values()
                for wt, v in entries
            )
            if not has_jwt:
                continue
        return off, fields
    return None, None

def map_login_fields(fields):
    out = {"account_id": None, "region": None, "token": None, "url": None}
    for fnum, entries in sorted(fields.items()):
        for wt, v in entries:
            if wt == "varint" and fnum == 1 and out["account_id"] is None:
                out["account_id"] = v
            elif wt == "bytes":
                s = bytes_to_str(v)
                if s:
                    if s.startswith("eyJ") and len(s) > 100 and out["token"] is None:
                        out["token"] = s
                    elif s.startswith("http") and out["url"] is None:
                        out["url"] = s
                    elif fnum == 2 and len(s) <= 5 and out["region"] is None:
                        out["region"] = s
    return out

def xor_open_id(open_id):
    raw = open_id.encode("utf-8")
    return bytes(x ^ XOR_KEY[i % len(XOR_KEY)] for i, x in enumerate(raw))

# ═══════════════ OB56 GUEST GEN ENGINE ═══════════════
def _make_session():
    s = requests.Session()
    s.verify = False
    if USE_TOR:
        s.proxies.update(TOR_PROXY)
    elif proxy_pool.enabled():
        p = proxy_pool.current()
        if p:
            s.proxies.update({"http": p, "https": p})
    return s

def _gen_password(prefix):
    a = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(4))
    b = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(4))
    p = re.sub(r"[^A-Za-z0-9]", "", prefix or "ASHIQ")[:6] or "ASHIQ"
    return f"{p}_{a}_ASHIQ_{b}"

def _rand_name(prefix):
    sup = {"0":"⁰","1":"¹","2":"²","3":"³","4":"⁴","5":"⁵","6":"⁶","7":"⁷","8":"⁸","9":"⁹"}
    digits = "".join(sup[d] for d in f"{random.randint(1,99999):05d}")
    p = (prefix or "pyyyy")[:7]
    return f"{p}{digits}"

def _lang_for(region):
    return REGIONS.get(str(region or "BD").upper(), "en")

def _ua(region):
    model, os_ver, _ = random.choice(DEVICE_POOL)
    return f"GarenaMSDK/4.0.44({model} ;{os_ver};{_lang_for(region)};{region.upper()};app {CLIENT_VERSION} 2019121489;)"

def _sign_body(body):
    return hmac.new(CLIENT_SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()

def _oauth_post(session, path, headers, data):
    for base in ("https://100067.connect.garena.com", "https://ffmconnect.ppmainecoonghj.com"):
        try:
            h = dict(headers)
            h["Host"] = base.split("//", 1)[-1].split("/", 1)[0]
            return session.post(f"{base}{path}", headers=h, data=data, timeout=25, verify=False)
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("oauth_post failed")

def _build_login_fields_for_profile(profile, open_id, auth_token, lang, region, client_ip, device_id, login_data=False):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    reg = str(region or "IND").upper()
    if profile == "max_profile":
        fields = {
            3: now, 4: "free fire", 5: 1, 7: "2.133.21",
            8: "Android OS 10 / API-29 (QP1A.190711.020/1617006012)",
            9: "Handheld", 10: "Vi India", 11: "WIFI", 12: 1600, 13: 720, 14: "320",
            15: "ARM64 FP ASIMD AES | 2301 | 8", 16: 2799,
            17: "PowerVR Rogue GE8320", 18: "OpenGL ES 3.2 build 1.11@5425693",
            19: f"Google|{uuid.uuid4()}", 20: client_ip, 21: lang, 22: str(open_id),
            23: "4", 24: "Handheld", 25: "realme RMX2189", 26: reg, 29: str(auth_token),
            30: 1, 41: "Vi India", 42: "WIFI", 57: "1ac4b80ecf0478a44203bf8fac6120f5",
            60: 19799, 61: 398, 62: 5056, 64: 630, 65: 19999, 66: 398, 67: 19799,
            73: 1, 74: "/data/app/com.dts.freefiremax-wM_nCGkPxQvCg13Ysj9JlQ==/lib/arm64",
            76: 2, 77: "38f4751a330688ab124c2c804cec90a5|/data/app/com.dts.freefiremax-wM_nCGkPxQvCg13Ysj9JlQ==/base.apk",
            78: 2, 79: 2, 81: "64", 83: "2019118527", 85: 3, 86: "OpenGLES3", 87: 3071, 88: 4,
            92: 26920, 93: "android_max",
            94: "KqsHT6NSaJMIoBpF19ueWylT2LLilQWlyDB5nQyQ2jsLu3lEd8JXKTxMx65YpoRiQkxpKiSBnUtmwpxCc5vDg6wfBGbnRWlykj7m2+kr9/ErkBD9",
            95: 111207, 96: '{"cur_rate":null,"support_etc2":true}', 97: 1,
            99: "0" if login_data else "4", 100: "4", 104: 13135, 105: 1,
            106: "https://dl-tata.freefireind.in/live/ABHotUpdates/|https://core-tata.freefireind.in/live/ABHotUpdates/|b6756df94c9ff39b46f783f0998378a7",
            107: "1.ba9dc3de1bf701c3",
        }
        if login_data:
            fields[90] = "New Delhi"
            fields[91] = "DL"
        return enc(build_proto(fields))

    fields = {
        3: now, 4: "free fire", 5: 1, 7: "1.132.21",
        8: "Android OS 10 / API-29 (QKQ1.190910.002/V12.5.3.0.QFGMIXM)",
        9: "Handheld", 10: "Banglalink", 11: "WIFI", 12: 1625, 13: 750, 14: "480",
        15: "ARM64 FP ASIMD AES | 2208 | 8", 16: 3736,
        17: "Adreno (TM) 512", 18: "OpenGL ES 3.2 V@415.0",
        19: device_id, 20: client_ip, 21: "en", 22: str(open_id), 23: "4", 24: "Handheld",
        25: "Xiaomi Redmi Note 7", 26: reg, 29: str(auth_token), 30: 1,
        41: "Banglalink", 42: "WIFI", 57: "7428b253defc164018c604a1ebbfebdf",
        60: 51013, 61: 5607, 62: 3471, 63: 10, 64: 5751, 65: 51013, 66: 5751, 67: 51013,
        73: 2, 74: "/data/app/com.dts.freefireth-nEgDZj5QvYYPnCotpnFl8A==/lib/arm64",
        76: 1, 77: "2005116b63d621a3d42d55a46afff998|/data/app/com.dts.freefireth-nEgDZj5QvYYPnCotpnFl8A==/base.apk",
        78: 3, 79: 2, 81: "64", 83: "2019121489", 86: "OpenGLES2", 87: 3071, 88: 4,
        92: 8643, 93: "android",
        94: "KqsHT0ON/tZL2/nZlhh0IpPba+i/fp/yRzmQMPDHXf3mvkLFBQrsme6WHtOLXga9MRCt7wXdiOEuyfWvj0kHjjpmth0=",
        95: 1111107, 96: '{"cur_rate":null,"support_etc2":false}', 97: 1, 98: 1,
        99: "0" if login_data else "4", 100: "4", 102: bytes.fromhex("165d4d15560a0f0537"),
        104: 2910, 105: 1,
        106: "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|6a424c8e961f5b2ca2bb70259b5a2685",
        107: "1.d730388340c30660", 108: FIELD_108,
    }
    if login_data:
        fields[90] = "Oran"
        fields[91] = "31"
        fields[103] = 1
    return enc(build_proto(fields))

def _post_choose_region(session, jwt, region, client_ip, mbase):
    region_alias = _CHOOSE_ALIASES.get(region.upper(), region.upper())
    body = enc(build_proto({1: region_alias}))
    h = {
        "Host": mbase.split("//", 1)[-1].split("/", 1)[0],
        "User-Agent": UNITY_UA,
        "Connection": "Keep-Alive",
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Bearer {jwt}",
        "X-Unity-Version": UNITY_VERSION,
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "ReleaseVersion": RELEASE_TAG,
    }
    apply_ip_headers(h, client_ip)
    r = session.post(f"{mbase}/ChooseRegion", data=body, headers=h, timeout=25, verify=False)
    return r.status_code == 200

def create_and_activate_ob56(region="IND", name_prefix=NICK_PREFIX):
    reg = str(region or "IND").upper()
    ip_reg = LOGIN_REGION_OVERRIDES.get(reg, reg)
    lang = _lang_for(ip_reg)
    client_ip = region_client_ip(ip_reg)
    password = _gen_password(name_prefix)
    name = _rand_name(name_prefix)
    device_id = "02-" + str(uuid.uuid4())

    session = _make_session()
    try:
        reg_payload = json.dumps({"app_id": 100067, "client_type": 2, "password": password, "source": 2}, separators=(",", ":"))
        h = {
            "Connection": "Keep-Alive", "Accept": "application/json",
            "Accept-Encoding": "gzip", "Content-Type": "application/json; charset=utf-8",
            "User-Agent": _ua(ip_reg), "Cookie": random.choice(COOKIE_POOL),
            "Authorization": f"Signature {_sign_body(reg_payload)}",
        }
        apply_ip_headers(h, client_ip)
        r = _oauth_post(session, "/api/v2/oauth/guest:register", h, reg_payload)
        if r.status_code != 200:
            raise RuntimeError(f"register HTTP {r.status_code}")
        j = r.json()
        if j.get("code") != 0:
            raise RuntimeError(f"register api_{j.get('code')}")
        uid = str(j["data"]["uid"])

        tok_payload = json.dumps({
            "client_id": int(CLIENT_ID), "client_secret": CLIENT_SECRET, "client_type": 2,
            "device_id": device_id, "password": password, "response_type": "token", "uid": int(uid),
        }, separators=(",", ":"))
        th = dict(h)
        th["Authorization"] = f"Signature {_sign_body(tok_payload)}"
        r = _oauth_post(session, "/api/v2/oauth/guest/token:grant", th, tok_payload)
        if r.status_code != 200:
            raise RuntimeError(f"token HTTP {r.status_code}")
        j = r.json()
        if j.get("code") != 0:
            raise RuntimeError(f"token api_{j.get('code')}")
        at = j["data"]["access_token"]
        oid = j["data"]["open_id"]

        mbase = region_server(ip_reg)
        proto = build_proto({
            1: name, 2: at, 3: oid, 4: device_id,
            5: 102000007, 6: 4, 7: 1, 9: "guest", 13: 1,
            14: xor_open_id(oid), 15: lang, 16: 2, 20: APP_VERSION, 21: 1, 22: FIELD_22,
        })
        mh = {
            "Host": mbase.split("//", 1)[-1].split("/", 1)[0],
            "User-Agent": UNITY_UA, "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
            "X-GA-SV": str(int(time.time())), "Authorization": f"Bearer {at}",
            "X-GA": "v1 1", "ReleaseVersion": RELEASE_TAG,
            "Content-Type": "application/octet-stream", "X-Unity-Version": UNITY_VERSION,
        }
        apply_ip_headers(mh, client_ip)
        r = session.post(f"{mbase}/MajorRegister", headers=mh, data=enc(proto), timeout=25, verify=False)
        if r.status_code != 200:
            raise RuntimeError(f"MajorRegister HTTP {r.status_code}")

        _, fields = find_proto(r.content)
        account_id = None
        assigned = name
        if fields:
            for wt, v in fields.get(3, []):
                if wt == "varint":
                    account_id = str(v)
            for wt, v in fields.get(9, []):
                if wt == "bytes":
                    s = bytes_to_str(v)
                    if s:
                        assigned = s
        if not account_id:
            raise RuntimeError("no account_id in MajorRegister")

        region_locked = _post_choose_region(session, at, reg, client_ip, mbase)

        used_prof = "max_profile" if region_group(reg) == "IND" else "v3_th"
        ml_payload = _build_login_fields_for_profile(used_prof, oid, at, lang, reg, client_ip, device_id, False)
        mlh = dict(mh)
        mlh["X-GA-SV"] = str(int(time.time()))
        mlh["Content-Type"] = "application/x-www-form-urlencoded"
        r = session.post(f"{mbase}/MajorLogin", headers=mlh, data=ml_payload, timeout=25, verify=False)

        jwt = ""
        server_url = region_client(reg)
        if r.status_code == 200 and len(r.content) >= 40:
            _, mfields = find_proto(r.content, require_token=True)
            if mfields:
                mapped = map_login_fields(mfields)
                jwt = mapped["token"] or ""
                server_url = mapped["url"] or server_url
                if mapped["account_id"]:
                    account_id = str(mapped["account_id"])

        nickname = assigned
        level = 2
        exp = 48
        if jwt:
            gl_payload = _build_login_fields_for_profile(used_prof, oid, jwt, lang, reg, client_ip, device_id, True)
            glh = {
                "Host": server_url.replace("https://", "").replace("http://", "").split("/")[0],
                "User-Agent": EQUIP_UA, "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
                "Authorization": f"Bearer {jwt}", "X-GA": "v1 1", "X-GA-SV": str(int(time.time())),
                "ReleaseVersion": RELEASE_TAG, "Content-Type": "application/octet-stream",
                "X-Unity-Version": EQUIP_UNITY_VERSION,
            }
            apply_ip_headers(glh, client_ip)
            gr = session.post(f"{server_url.rstrip('/')}/GetLoginData", headers=glh, data=gl_payload, timeout=25, verify=False)
            if gr.status_code == 200 and len(gr.content) >= 20:
                _, gfields = find_proto(gr.content)
                if gfields:
                    for wt, v in gfields.get(4, []):
                        if wt == "bytes":
                            s = bytes_to_str(v)
                            if s:
                                nickname = s
                    for wt, v in gfields.get(6, []):
                        if wt == "varint":
                            level = v
                    for wt, v in gfields.get(7, []):
                        if wt == "varint":
                            exp = v

        record = {
            "uid": uid,
            "password": password,
            "account_id": account_id,
            "name": nickname,
            "region": reg,
            "region_locked": region_locked,
            "release_version": RELEASE_TAG,
            "client_version": CLIENT_VERSION,
            "server_url": server_url,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        cache_entry = {
            "account_id": account_id,
            "nickname": nickname,
            "region": reg,
            "level": level,
            "exp": exp,
            "open_id": oid,
            "access_token": at,
            "token": jwt,
            "auth_uid": uid,
            "auth_password": password,
            "device_id": device_id,
            "client_ip": client_ip,
            "cached_at": int(time.time()),
        }
        _persist_account(record, cache_entry)
        return record
    finally:
        try:
            session.close()
        except Exception:
            pass

def _persist_account(record, cache_entry):
    with FILE_LOCK:
        accounts = []
        if os.path.exists(ACCOUNTS_FILE):
            try:
                with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
                    accounts = json.load(f)
            except Exception:
                accounts = []
        accounts.append(record)
        tmp = ACCOUNTS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(accounts, f, indent=2, ensure_ascii=False)
        os.replace(tmp, ACCOUNTS_FILE)

        cache = {}
        if os.path.exists(TOKEN_CACHE_FILE):
            try:
                with open(TOKEN_CACHE_FILE, "r", encoding="utf-8") as f:
                    cache = json.load(f)
            except Exception:
                cache = {}
        cache[record["uid"]] = cache_entry
        tmp_c = TOKEN_CACHE_FILE + ".tmp"
        with open(tmp_c, "w", encoding="utf-8") as f:
            json.dump(cache, f, indent=2, ensure_ascii=False)
        os.replace(tmp_c, TOKEN_CACHE_FILE)

# ═══════════════ BUTTON UI HELPERS ═══════════════
def _btn(text, style=None):
    if style:
        try:
            return types.KeyboardButton(text, style=style)
        except TypeError:
            pass
    return types.KeyboardButton(text)

def main_menu_kb(user_id):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.row(_btn("🇧🇩 Gen BD", "primary"), _btn("🇮🇳 Gen IND", "primary"))
    kb.row(_btn("📊 Status", "primary"), _btn("🔄 Rotate IP", "primary"))
    if is_owner(user_id):
        kb.row(_btn("👥 Admins", "success"), _btn("➕ Add Admin", "success"))
        kb.row(_btn("➖ Remove Admin", "danger"), _btn("ℹ️ Help", "primary"))
    else:
        kb.row(_btn("👥 Admins", "success"), _btn("ℹ️ Help", "primary"))
    return kb

def amount_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(_btn("10 IDs", "primary"), _btn("50 IDs", "primary"), _btn("100 IDs", "primary"))
    kb.row(_btn("250 IDs", "success"), _btn("500 IDs", "success"), _btn("1000 IDs", "success"))
    kb.row(_btn("⬅️ Back", "secondary"), _btn("❌ Cancel", "danger"))
    return kb

def back_cancel_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(_btn("⬅️ Back", "secondary"), _btn("❌ Cancel", "danger"))
    return kb

def job_inline_kb(job_id):
    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton("🔄 Rotate IP", callback_data=f"rot:{job_id}"),
        types.InlineKeyboardButton("🛑 Stop", callback_data=f"stop:{job_id}"),
    )
    return kb

# ═══════════════ BOT HANDLERS ═══════════════
@bot.message_handler(commands=["start", "menu"])
def send_welcome(message):
    uid = message.from_user.id
    if not is_admin(uid):
        bot.reply_to(message, "⛔ <b>Access Denied!</b>")
        return
    role = "Super Owner" if is_owner(uid) else "Admin"
    text = (
        "╔════════════════════════════╗\n"
        "     🔥 <b>OB56 GUEST GEN BOT</b> 🔥\n"
        "╚════════════════════════════╝\n"
        f"👤 <b>Role:</b> {role} (<code>{uid}</code>)\n"
        f"🛡️ <b>Network:</b> {'Tor SOCKS5' if USE_TOR else 'proxies.txt / Direct'}\n"
        f"⏱️ <b>Auto IP Rotate:</b> <code>{TOR_ROTATE_INTERVAL}s</code> (idle)\n"
        f"📦 <b>Max Batch:</b> <code>{MAX_LIMIT} IDs</code>"
    )
    bot.send_message(message.chat.id, text, reply_markup=main_menu_kb(uid))

@bot.message_handler(commands=["gen"])
def handle_gen_command(message):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    args = message.text.split()
    if len(args) != 3 or args[1].upper() not in REGIONS:
        bot.reply_to(message, "❌ Usage: <code>/gen BD 50</code> or <code>/gen IND 100</code>")
        return
    try:
        count = int(args[2])
        if not (1 <= count <= MAX_LIMIT):
            raise ValueError()
    except ValueError:
        bot.reply_to(message, f"❌ Limit: <code>1 - {MAX_LIMIT}</code>")
        return
    start_batch_process(message.chat.id, args[1].upper(), count, uid)

@bot.callback_query_handler(func=lambda c: c.data.startswith(("rot:", "stop:")))
def handle_job_callbacks(call):
    uid = call.from_user.id
    if not is_admin(uid):
        bot.answer_callback_query(call.id, "Access denied", show_alert=True)
        return
    action, job_id = call.data.split(":", 1)
    with STATE_LOCK:
        if ACTIVE_JOB["job_id"] != job_id or not ACTIVE_JOB["running"]:
            bot.answer_callback_query(call.id, "Job already finished")
            return
        if action == "stop":
            ACTIVE_JOB["stop_event"].set()
            bot.answer_callback_query(call.id, "Stopping batch...")
            return

    ok = rotate_tor_ip(force=True)
    bot.answer_callback_query(call.id, "IP rotated" if ok else "Rotate failed")

@bot.message_handler(func=lambda m: True)
def handle_menu_buttons(message):
    global ADMIN_IDS
    uid = message.from_user.id
    if not is_admin(uid):
        bot.reply_to(message, "⛔ <b>Access Denied!</b>")
        return

    text = message.text.strip()

    if text in ("⬅️ Back", "❌ Cancel"):
        bot.send_message(message.chat.id, "🔙 <b>Main Menu</b>", reply_markup=main_menu_kb(uid))
    elif text in ("🇧🇩 Gen BD", "🇮🇳 Gen IND"):
        with STATE_LOCK:
            busy = ACTIVE_JOB["running"]
        if busy:
            bot.reply_to(message, "⚠️ <b>A batch is already running!</b>")
            return
        region = "BD" if "BD" in text else "IND"
        msg = bot.send_message(
            message.chat.id,
            f"🌍 <b>{region} Server</b> — preset nao ba <code>1-{MAX_LIMIT}</code> likho:",
            reply_markup=amount_kb(),
        )
        bot.register_next_step_handler(msg, step_select_amount, region)
    elif text == "📊 Status":
        with STATE_LOCK:
            busy = ACTIVE_JOB["running"]
            cur_job = dict(ACTIVE_JOB)
        ip = get_current_tor_ip()
        status = (
            "📊 <b>SYSTEM STATUS</b>\n"
            f"⚙️ <b>Engine:</b> {'🔴 Busy' if busy else '🟢 Ready'}\n"
            f"📦 <b>Active Job:</b> <code>{cur_job['done']}/{cur_job['target']}</code> ({cur_job['region'] or '-'})\n"
            f"🌐 <b>Exit IP:</b> <code>{ip}</code>\n"
            f"👥 <b>Admins:</b> <code>{len(ADMIN_IDS)}</code>"
        )
        bot.send_message(message.chat.id, status, reply_markup=main_menu_kb(uid))
    elif text == "🔄 Rotate IP":
        m = bot.send_message(message.chat.id, "🔄 <b>Rotating Tor Circuit...</b>")
        ok = rotate_tor_ip(force=True)
        ip = get_current_tor_ip()
        tag = "✅" if ok else "⚠️"
        bot.edit_message_text(f"{tag} <b>IP:</b> <code>{ip}</code>", message.chat.id, m.message_id)
    elif text == "👥 Admins":
        lines = [f"👥 <b>ADMINS ({len(ADMIN_IDS)})</b>"]
        for i, aid in enumerate(ADMIN_IDS, 1):
            role = "👑 Super Owner" if aid in OWNER_IDS else "🛡️ Admin"
            lines.append(f"{i}. <code>{aid}</code> — {role}")
        bot.send_message(message.chat.id, "\n".join(lines), reply_markup=main_menu_kb(uid))
    elif text == "➕ Add Admin":
        if not is_owner(uid):
            bot.reply_to(message, "⛔ <b>Only Super Owners can add admins.</b>")
            return
        msg = bot.send_message(message.chat.id, "➕ User ID pathao:", reply_markup=back_cancel_kb())
        bot.register_next_step_handler(msg, step_add_admin)
    elif text == "➖ Remove Admin":
        if not is_owner(uid):
            bot.reply_to(message, "⛔ <b>Only Super Owners can remove admins.</b>")
            return
        removable = [x for x in ADMIN_IDS if x not in OWNER_IDS]
        if not removable:
            bot.send_message(message.chat.id, "ℹ️ No removable admins.", reply_markup=main_menu_kb(uid))
            return
        msg = bot.send_message(
            message.chat.id,
            "➖ Remove korar User ID pathao:\n" + "\n".join(f"• <code>{x}</code>" for x in removable),
            reply_markup=back_cancel_kb(),
        )
        bot.register_next_step_handler(msg, step_remove_admin)
    elif text == "ℹ️ Help":
        bot.send_message(
            message.chat.id,
            "1. <b>Gen BD / Gen IND</b> chapo\n2. Count nao (1-1000)\n3. <code>/gen IND 50</code> o use korte paro",
            reply_markup=main_menu_kb(uid),
        )

def step_select_amount(message, region):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    raw = message.text.strip()
    if raw in ("⬅️ Back", "❌ Cancel"):
        bot.send_message(message.chat.id, "🔙 <b>Main Menu</b>", reply_markup=main_menu_kb(uid))
        return
    num_str = raw.replace("IDs", "").replace("ID", "").strip()
    try:
        count = int(num_str)
        if not (1 <= count <= MAX_LIMIT):
            raise ValueError()
    except ValueError:
        bot.send_message(message.chat.id, "❌ Invalid amount.", reply_markup=main_menu_kb(uid))
        return
    start_batch_process(message.chat.id, region, count, uid)

def step_add_admin(message):
    global ADMIN_IDS
    uid = message.from_user.id
    if not is_owner(uid):
        return
    raw = message.text.strip()
    if raw in ("⬅️ Back", "❌ Cancel"):
        bot.send_message(message.chat.id, "🔙 <b>Main Menu</b>", reply_markup=main_menu_kb(uid))
        return
    if not raw.isdigit():
        bot.send_message(message.chat.id, "❌ Numbers only.", reply_markup=main_menu_kb(uid))
        return
    new_id = int(raw)
    if new_id not in ADMIN_IDS:
        ADMIN_IDS = save_admins(ADMIN_IDS + [new_id])
    bot.send_message(message.chat.id, f"✅ Admin added: <code>{new_id}</code>", reply_markup=main_menu_kb(uid))

def step_remove_admin(message):
    global ADMIN_IDS
    uid = message.from_user.id
    if not is_owner(uid):
        return
    raw = message.text.strip()
    if raw in ("⬅️ Back", "❌ Cancel"):
        bot.send_message(message.chat.id, "🔙 <b>Main Menu</b>", reply_markup=main_menu_kb(uid))
        return
    if not raw.isdigit():
        bot.send_message(message.chat.id, "❌ Numbers only.", reply_markup=main_menu_kb(uid))
        return
    rem_id = int(raw)
    if rem_id in OWNER_IDS:
        bot.send_message(message.chat.id, "⛔ Cannot remove Super Owner.", reply_markup=main_menu_kb(uid))
        return
    ADMIN_IDS = save_admins([x for x in ADMIN_IDS if x != rem_id])
    bot.send_message(message.chat.id, f"🗑️ Admin removed: <code>{rem_id}</code>", reply_markup=main_menu_kb(uid))

# ═══════════════ BATCH EXECUTION ENGINE ═══════════════
def start_batch_process(chat_id, region, count, user_id):
    job_id = uuid.uuid4().hex[:8]
    with STATE_LOCK:
        if ACTIVE_JOB["running"]:
            bot.send_message(chat_id, "⚠️ <b>Already running.</b>", reply_markup=main_menu_kb(user_id))
            return
        ACTIVE_JOB.update({
            "running": True,
            "job_id": job_id,
            "chat_id": chat_id,
            "region": region,
            "target": count,
            "done": 0,
            "stop_event": threading.Event(),
        })
        stop_event = ACTIVE_JOB["stop_event"]

    status_msg = bot.send_message(
        chat_id,
        f"🚀 <b>OB56 Batch Started</b>\nServer: <b>{region}</b> | Progress: <code>0/{count}</code>",
        reply_markup=job_inline_kb(job_id),
    )
    threading.Thread(
        target=run_generation_task,
        args=(chat_id, user_id, status_msg.message_id, job_id, region, count, stop_event),
        daemon=True,
    ).start()

def run_generation_task(chat_id, user_id, msg_id, job_id, region, target_count, stop_event):
    results = []
    start_time = time.time()
    step = 1 if target_count <= 10 else (5 if target_count <= 100 else 25)
    workers = 4 if USE_TOR else 12

    try:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            while len(results) < target_count and not stop_event.is_set():
                batch = min(target_count - len(results), 50)
                futs = [ex.submit(create_and_activate_ob56, region, NICK_PREFIX) for _ in range(batch)]
                for fut in as_completed(futs):
                    if len(results) >= target_count or stop_event.is_set():
                        break
                    try:
                        rec = fut.result()
                    except Exception:
                        rec = None
                    if not rec:
                        continue
                    results.append(rec)
                    with STATE_LOCK:
                        ACTIVE_JOB["done"] = len(results)
                    cur = len(results)
                    if cur % step == 0 or cur == target_count:
                        pct = int(cur * 100 / target_count)
                        try:
                            bot.edit_message_text(
                                f"⚡ <b>OB56 GEN ({region})</b>\n"
                                f"Progress: <code>{cur}/{target_count}</code> (<b>{pct}%</b>)\n"
                                f"Latest ID: <code>{rec['account_id']}</code> | Elapsed: <code>{int(time.time()-start_time)}s</code>",
                                chat_id=chat_id,
                                message_id=msg_id,
                                reply_markup=job_inline_kb(job_id),
                            )
                        except Exception:
                            pass

        ts = int(time.time())
        json_file = f"FF_{region}_{len(results)}IDs_{ts}.json"
        txt_file = f"FF_{region}_{len(results)}IDs_{ts}.txt"

        with open(json_file, "w", encoding="utf-8") as jf:
            json.dump(results, jf, indent=2, ensure_ascii=False)
        with open(txt_file, "w", encoding="utf-8") as tf:
            for acc in results:
                tf.write(
                    f"GAME_UID: {acc['account_id']} | GARENA_UID: {acc['uid']} | "
                    f"PASS: {acc['password']} | NAME: {acc['name']} | REGION: {acc['region']}\n"
                )

        if results:
            with open(txt_file, "rb") as tf:
                bot.send_document(chat_id, tf, caption=f"📄 {region} ({len(results)} IDs) — TXT")
            with open(json_file, "rb") as jf:
                bot.send_document(chat_id, jf, caption=f"🗂 {region} ({len(results)} IDs) — JSON")

        for path in (txt_file, json_file):
            if os.path.exists(path):
                os.remove(path)

        state_label = "STOPPED" if stop_event.is_set() else "DONE"
        bot.edit_message_text(
            f"✅ <b>{state_label}</b> — {region}: <code>{len(results)}/{target_count}</code> in <code>{round(time.time()-start_time,1)}s</code>",
            chat_id=chat_id,
            message_id=msg_id,
        )
        bot.send_message(chat_id, "🔙 Ready", reply_markup=main_menu_kb(user_id))
    except Exception as e:
        bot.send_message(chat_id, f"❌ <b>Error:</b> <code>{e}</code>", reply_markup=main_menu_kb(user_id))
    finally:
        with STATE_LOCK:
            ACTIVE_JOB["running"] = False
            ACTIVE_JOB["job_id"] = None

if __name__ == "__main__":
    threading.Thread(target=_auto_tor_rotator, args=(TOR_ROTATE_INTERVAL,), daemon=True).start()
    print("🤖 OB56 Guest Gen Bot running...")
    bot.infinity_polling(skip_pending=True)
