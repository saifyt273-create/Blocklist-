import asyncio, json, os, time, uuid, random, string, hashlib, hmac, warnings, socket, sys, threading, select
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
import telebot
from telebot import types
import requests
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

# ═══════════════ TELEGRAM BOT & ADMIN CONFIG ═══════════════
BOT_TOKEN = os.getenv("BOT_TOKEN", "8924576471:AAH4k-loKGQAcspsaaGbIQ5RvbczQ4Dlp-A")  # Paste token from @BotFather

# Main Super Owners (Can never be removed via bot commands)
OWNER_IDS = [
    int(x.strip()) for x in os.getenv("OWNER_ID", "8590714243").split(",") if x.strip()
]

ADMIN_FILE = "admins.json"

def load_admins():
    if os.path.exists(ADMIN_FILE):
        try:
            with open(ADMIN_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return list(set(OWNER_IDS + [int(x) for x in data]))
        except Exception:
            pass
    return list(OWNER_IDS)

def save_admins(admin_list):
    try:
        with open(ADMIN_FILE, "w", encoding="utf-8") as f:
            json.dump(admin_list, f, indent=2)
    except Exception:
        pass

ADMIN_IDS = load_admins()

def is_owner(user_id):
    return user_id in OWNER_IDS

def is_admin(user_id):
    return user_id in ADMIN_IDS

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ═══════════════ NETWORK & DNS FIX FOR GARENA ═══════════════
_ORIG_GETADDRINFO = socket.getaddrinfo
_GARENA_FAST_IPS = ["43.205.19.48", "34.124.234.158"]

def _patched_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if host == "100067.connect.garena.com":
        ip = random.choice(_GARENA_FAST_IPS)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, port))]
    if family == 0 or family == socket.AF_UNSPEC:
        family = socket.AF_INET
    return _ORIG_GETADDRINFO(host, port, family, type, proto, flags)

socket.getaddrinfo = _patched_getaddrinfo
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.filterwarnings("ignore")

# ═══════════════ TOR SOCKS5 PROXY & AUTO IP ROTATOR ═══════════════
TOR_PROXY = {
    "http": "socks5h://127.0.0.1:9050",
    "https": "socks5h://127.0.0.1:9050"
}
_TOR_ROTATE_LOCK = threading.Lock()
_LAST_TOR_ROTATE = 0

def rotate_tor_ip(force=False):
    global _LAST_TOR_ROTATE
    with _TOR_ROTATE_LOCK:
        now = time.time()
        if not force and (now - _LAST_TOR_ROTATE < 10):
            return
        try:
            with socket.create_connection(("127.0.0.1", 9051), timeout=3) as s:
                s.sendall(b'AUTHENTICATE ""\r\nSIGNAL NEWNYM\r\nQUIT\r\n')
                s.recv(1024)
            _LAST_TOR_ROTATE = time.time()
            time.sleep(1.5)
        except Exception:
            pass

def get_current_tor_ip():
    try:
        r = requests.get("https://api.ipify.org", proxies=TOR_PROXY, timeout=6)
        if r.status_code == 200:
            return r.text.strip()
    except Exception:
        pass
    return "Disconnected / Checking..."

# ═══════════════ GLOBALS & CONFIG ═══════════════
LOGIN_HOST = "loginbp.ppmainecoonghj.com"
MAJOR_LOGIN_URL = f"https://{LOGIN_HOST}/MajorLogin"
RELEASE_VERSION = "OB55"
UNITY_VERSION = "2018.4.12f1"
CLIENT_VERSION = "1.134.14"
MSDK_APP_VER = "1.134.14"
MSDK_VER_CODE = "2024010012"
MSDK_UA = f"GarenaMSDK/4.0.42(NX809J ;Android 9;en;US;app {MSDK_APP_VER} {MSDK_VER_CODE};)"
HKEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
xK = b'Yg&tc%DEuh6%Zc^8'
xV = b'6oyZDr22E3ychjM%'
LANG = "en"

# ═══════════════ TCP BOT & ONLINE SYSTEM ═══════════════
_ACTIVE_TCP_SOCKETS = []
_TCP_SOCKET_LOCK = threading.Lock()
_TCP_THREAD_STARTED = False

def _tcp_poller():
    while True:
        with _TCP_SOCKET_LOCK:
            now = time.time()
            alive = []
            for s, start_time, duration in _ACTIVE_TCP_SOCKETS:
                if now - start_time < duration:
                    try:
                        r, _, _ = select.select([s], [], [], 0)
                        if r:
                            d = s.recv(512)
                            if not d:
                                s.close()
                                continue
                        alive.append((s, start_time, duration))
                    except Exception:
                        try: s.close()
                        except Exception: pass
                else:
                    try: s.close()
                    except Exception: pass
            _ACTIVE_TCP_SOCKETS[:] = alive
        time.sleep(2)

def register_tcp_socket(s, duration=300):
    global _TCP_THREAD_STARTED
    with _TCP_SOCKET_LOCK:
        try:
            s.setblocking(False)
            _ACTIVE_TCP_SOCKETS.append((s, time.time(), duration))
            if not _TCP_THREAD_STARTED:
                _TCP_THREAD_STARTED = True
                threading.Thread(target=_tcp_poller, daemon=True).start()
        except Exception:
            pass

# ═══════════════ CRYPTO & PROTOBUF HELPERS ═══════════════
def _gen_sig(payload: str) -> str:
    return hmac.new(HKEY.encode(), payload.encode(), hashlib.sha256).hexdigest()

def _aes_encrypt(data: bytes) -> bytes:
    return AES.new(xK, AES.MODE_CBC, xV).encrypt(pad(data, 16))

def EnV_VaRiAnT(n):
    d = []
    while True:
        b = n & 0x7F; n >>= 7
        if n: b |= 0x80
        d.append(b)
        if not n: break
    return bytes(d)

def ProToBuF(Fields):
    p = bytearray()
    for f, v in Fields.items():
        if isinstance(v, bool):
            p.extend(EnV_VaRiAnT((f << 3) | 0)); p.extend(EnV_VaRiAnT(1 if v else 0))
        elif isinstance(v, int):
            p.extend(EnV_VaRiAnT((f << 3) | 0)); p.extend(EnV_VaRiAnT(v))
        elif isinstance(v, str):
            d = v.encode()
            p.extend(EnV_VaRiAnT((f << 3) | 2)); p.extend(EnV_VaRiAnT(len(d))); p.extend(d)
        elif isinstance(v, (bytes, bytearray)):
            d = bytes(v)
            p.extend(EnV_VaRiAnT((f << 3) | 2)); p.extend(EnV_VaRiAnT(len(d))); p.extend(d)
    return bytes(p)

def _proto(fields: dict) -> bytes:
    out = bytearray()
    for f, v in fields.items():
        if isinstance(v, int):
            out += EnV_VaRiAnT((f << 3) | 0) + EnV_VaRiAnT(v)
        elif isinstance(v, (str, bytes)):
            b = v.encode() if isinstance(v, str) else v
            out += EnV_VaRiAnT((f << 3) | 2) + EnV_VaRiAnT(len(b)) + b
        elif isinstance(v, dict):
            nested = _proto(v)
            out += EnV_VaRiAnT((f << 3) | 2) + EnV_VaRiAnT(len(nested)) + nested
    return bytes(out)

def _first_varint(data: bytes, want: int):
    off = 0
    while off < len(data):
        key = shift = 0
        while True:
            b = data[off]; off += 1
            key |= (b & 0x7F) << shift
            if not (b & 0x80): break
            shift += 7
        fn, wt = key >> 3, key & 7
        if wt == 0:
            v = shift = 0
            while True:
                b = data[off]; off += 1
                v |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            if fn == want: return v
        elif wt == 2:
            ln = shift = 0
            while True:
                b = data[off]; off += 1
                ln |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            off += ln
        elif wt == 1: off += 8
        elif wt == 5: off += 4
        else: break
    return None

_PW_STASH: dict = {}

def generate_nickname():
    chars = string.ascii_uppercase + string.digits
    return f"SITAL_{''.join(random.choices(chars, k=5))}"

def generate_password():
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return f"SITAL-{''.join(random.choices(chars, k=26))}"

def get_server_time():
    try:
        r = requests.head("https://www.google.com", timeout=4)
        server_date = r.headers.get('Date')
        if server_date:
            dt = datetime.strptime(server_date, "%a, %d %b %Y %H:%M:%S GMT")
            return int(dt.replace(tzinfo=timezone.utc).timestamp()), dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass
    return int(time.time()), time.strftime("%Y-%m-%d %H:%M:%S")

# ═══════════════ GARENA API FUNCTIONS (TOR ROUTED) ═══════════════
_GLOBAL_HTTP_SESSION = requests.Session()
_GLOBAL_HTTP_SESSION.verify = False
_GLOBAL_HTTP_SESSION.proxies = TOR_PROXY
_adapter = requests.adapters.HTTPAdapter(pool_connections=300, pool_maxsize=300, max_retries=1)
_GLOBAL_HTTP_SESSION.mount("https://", _adapter)
_GLOBAL_HTTP_SESSION.mount("http://", _adapter)

def guest_register(max_retries=6):
    for attempt in range(max_retries):
        try:
            password = generate_password()
            body = json.dumps({"app_id": 100067, "client_type": 2, "password": password, "source": 2}, separators=(',', ':'))
            headers = {
                "User-Agent": MSDK_UA, "Authorization": f"Signature {_gen_sig(body)}",
                "Accept": "application/json", "Content-Type": "application/json; charset=utf-8",
                "Host": "100067.connect.garena.com", "Connection": "Keep-Alive",
            }
            r = _GLOBAL_HTTP_SESSION.post("https://100067.connect.garena.com/api/v2/oauth/guest:register", headers=headers, data=body, timeout=6.0)
            if r.status_code == 200:
                j = r.json()
                if "data" in j and "uid" in j["data"]:
                    uid = str(j["data"]["uid"])
                    _PW_STASH[uid] = password
                    return uid, password
            elif r.status_code == 429:
                rotate_tor_ip()
        except Exception:
            pass
    return None, None

def guest_token(uid, max_retries=6):
    pw = _PW_STASH.get(str(uid))
    if not pw: return None
    for attempt in range(max_retries):
        try:
            body = json.dumps({"client_id": 100067, "client_secret": HKEY, "client_type": 2, "password": pw, "response_type": "token", "uid": int(uid)}, separators=(',', ':'))
            headers = {
                "User-Agent": MSDK_UA, "Accept": "application/json",
                "Content-Type": "application/json; charset=utf-8",
                "Host": "100067.connect.garena.com", "Connection": "Keep-Alive",
            }
            r = _GLOBAL_HTTP_SESSION.post("https://100067.connect.garena.com/api/v2/oauth/guest/token:grant", headers=headers, data=body, timeout=6.0)
            if r.status_code == 200:
                j = r.json()
                if "data" in j and "access_token" in j["data"]:
                    return {"access_token": j["data"]["access_token"], "open_id": j["data"].get("open_id", "")}
            elif r.status_code in (400, 429):
                rotate_tor_ip()
        except Exception:
            pass
    return None

def PyL(access_token, open_id, server_time_str, region):
    P = {}
    if region == "IND":
        P[3] = server_time_str; P[4] = "free fire"; P[5] = 1; P[7] = "1.134.14"
        P[8] = "Android OS 14 / API-34 (UP1A.231005.007/E156BXXS6AYD4)"; P[9] = "Handheld"
        P[10] = "airtel"; P[11] = "CarrierDataNetwork"; P[12] = 2340; P[13] = 1080; P[14] = "295"
        P[15] = "ARM64 FP ASIMD AES | 2200 | 8"; P[16] = 5586; P[17] = "Mali-G57 MC2"
        P[18] = "OpenGL ES 3.2 v1.r38p1"; P[19] = "Google|f4d8aefb-7549-4778-a92b-2ed885bf9ec4"
        P[20] = "27.61.46.111"; P[21] = "en"; P[22] = open_id; P[23] = "4"; P[24] = "Handheld"
        P[25] = "samsung SM-A155F"; P[26] = "IND"; P[29] = access_token; P[30] = 1
        P[41] = "airtel"; P[42] = "4G"; P[57] = "7428b253defc164018c604a1ebbfebdf"
        P[60] = 108009; P[61] = 3859; P[62] = 5023; P[64] = 3987; P[65] = 108009
        P[66] = 3987; P[67] = 108009; P[70] = 4; P[73] = 3
        P[74] = "/data/app/~~OlJmIW-Yzl-44x2WnJP4Nw==/com.garena.game.ffi-_eDk_pQQMiFk1YUeqwJBvQ==/lib/arm64"
        P[76] = 3; P[77] = "dd9d4c174e0472d34b7fd34bd5924bc9|/data/app/~~OlJmIW-Yzl-44x2WnJP4Nw==/com.garena.game.ffi-_eDk_pQQMiFk1YUeqwJBvQ==/base.apk"
        P[78] = 3; P[79] = 2; P[81] = "64"; P[83] = "2019121269"; P[85] = 3; P[86] = "OpenGLES2"
        P[87] = 8191; P[88] = 4; P[90] = "Coimbatore"; P[91] = "TN"; P[92] = 9570; P[93] = "android"
        P[94] = "KqsHT54jON6bxITmlrRyOrXWBqKqZ4BoqPzT/mhtriAfRt2dt7gC8pnAJfj11alcEUA5sD8BshSYQhxXT9RFmU6YzcI1FKK4MwxJcF4+kvelPD1H"
        P[95] = 111207; P[96] = '{"cur_rate":null,"support_etc2":false}'; P[97] = 1; P[99] = "4"; P[100] = "4"
        P[104] = 11921; P[105] = 1
        P[106] = "https://dl-tata.freefireind.in/live/ABHotUpdates/|https://core-tata.freefireind.in/live/ABHotUpdates/|dff941d41e6e3a9e76f05ed71fdc8d87"
        P[107] = "1.6168622e0868ddbd"
    else:
        P[3] = server_time_str; P[4] = "free fire"; P[5] = 1; P[7] = "1.134.14"
        P[8] = "Android OS 14 / API-34 (UP1A.231005.007/V816.0.15.0.UNQMIXM)"; P[9] = "Handheld"
        P[10] = "Grameenphone"; P[11] = "CarrierDataNetwork"; P[12] = 1666; P[13] = 750; P[14] = "352"
        P[15] = "ARM64 FP ASIMD AES | 2400 | 8"; P[16] = 5563; P[17] = "Mali-G57 MC2"
        P[18] = "OpenGL ES 3.2 v1.r32p1-01eac0.0a0b917d9265b4c01be9925306306139"
        P[19] = "Google|9cc73f7a-91f6-40f6-87ec-5b67e597eb8c"; P[20] = "59.152.5.188"; P[21] = "en"
        P[22] = open_id; P[23] = "8"; P[24] = "Handheld"; P[25] = "Xiaomi 2312DRAABI"; P[26] = "BD"
        P[29] = access_token; P[30] = 1; P[41] = "Grameenphone"; P[42] = "Cellular"
        P[57] = "7428b253defc164018c604a1ebbfebdf"; P[60] = 109685; P[61] = 58294; P[62] = 797
        P[63] = 18000; P[64] = 58818; P[65] = 109685; P[66] = 58818; P[67] = 109685; P[73] = 2
        P[74] = "/data/app/~~cqQgpdMykLQEM3odipXatw==/com.dts.freefireth-G6e5yOt1dtuXG5Ambhj18g==/lib/arm64"
        P[76] = 1; P[77] = "b8e0cd5e295eee42f5860d3c86e483dd|/data/app/~~cqQgpdMykLQEM3odipXatw==/com.dts.freefireth-G6e5yOt1dtuXG5Ambhj18g==/base.apk"
        P[78] = 3; P[79] = 2; P[81] = "64"; P[83] = "2019121229"; P[85] = 3; P[86] = "OpenGLES2"
        P[87] = 4095; P[88] = 8; P[89] = b"FwQVTgUPX1UaUllDDwcWCRBpWAUOUgsvA1snWlBaO1kFYg=="
        P[90] = "Dhaka"; P[91] = "C"; P[92] = 8043; P[93] = "android"
        P[94] = "KqsHT4XbSZhqerDNUhjbS3DxG/4+I62zQU2tZFJN91kBUICAlZ5yujshLKvjlk/KiShfKfis8EeB1PMhFHIodWPncZC4fCHYF3TcTwNj95aWY/S3"
        P[95] = 111207; P[96] = '{"cur_rate":[60,90,120],"support_etc2":false}'; P[97] = 1; P[98] = 1
        P[99] = "4"; P[100] = "4"; P[102] = "GQ]        e"; P[103] = 1; P[104] = 45174; P[105] = 1
        P[106] = "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|a4332cb1c1a84e51dd77441e4856ed5a"
        P[107] = "1.9393e7b8e53e8aeb"
    return AES.new(xK, AES.MODE_CBC, xV).encrypt(pad(ProToBuF(P), 16))

def MajorLogin(payload, sync_ts, max_retries=6):
    headers = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
        "X-GA-SV": str(sync_ts), "Authorization": "Bearer ",
        "X-GA": "v1 1", "ReleaseVersion": RELEASE_VERSION,
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": "2018.4.12f1",
    }
    for attempt in range(max_retries):
        try:
            R = _GLOBAL_HTTP_SESSION.post(MAJOR_LOGIN_URL, headers=headers, data=payload, timeout=6.0)
            if R.status_code in (200, 201) and R.content and len(R.content) > 64:
                return R.content
            elif R.status_code in (400, 429):
                rotate_tor_ip()
        except Exception:
            pass
    return None

def ExtractMajorLogin(ml_resp):
    if not ml_resp or len(ml_resp) <= 64: return None
    body = ml_resp[64:] if ml_resp[0] != 0x0a else ml_resp
    f = {}
    pos = 0; n = len(body)
    while pos < n:
        try:
            key = 0; shift = 0
            while True:
                b = body[pos]; pos += 1
                key |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            fn = key >> 3; wt = key & 0x07
            if wt == 0:
                val = 0; shift = 0
                while True:
                    b = body[pos]; pos += 1
                    val |= (b & 0x7F) << shift
                    if not (b & 0x80): break
                    shift += 7
            elif wt == 2:
                ln = 0; shift = 0
                while True:
                    b = body[pos]; pos += 1
                    ln |= (b & 0x7F) << shift
                    if not (b & 0x80): break
                    shift += 7
                val = body[pos:pos + ln]; pos += ln
            elif wt == 5: val = body[pos:pos + 4]; pos += 4
            elif wt == 1: val = body[pos:pos + 8]; pos += 8
            else: break
            f.setdefault(fn, []).append(val)
        except Exception: break

    jwt_b = f.get(8, [None])[0]
    url_b = f.get(10, [None])[0]
    key_b = f.get(22, [None])[0]
    iv_b  = f.get(23, [None])[0]
    if not jwt_b or not isinstance(key_b, bytes) or not isinstance(iv_b, bytes): return None
    return {"jwt": jwt_b.decode(), "url": url_b.decode() if url_b else None, "key": key_b, "iv": iv_b}

def BuildAuthToken(uid, jwt_str, ts, key, iv, mode="online"):
    ah = f"{int(uid):x}".zfill(16)
    enc = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(jwt_str.encode(), 16)).hex()
    th = f"{int(ts):x}"
    if len(th) % 2: th = "0" + th
    tsz = f"{len(enc)//2:02x}"
    pad_ = "00000" if mode == "chat" else "0000000000000"
    return f"9015{ah}{th}{pad_}{tsz}{enc}"

def _TuneSock(s):
    s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    try:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 15)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 5)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 2)
    except Exception: pass

FIELD22_HEX = ("47475245010101008202000048d0c6912766f3f72cedb7201cf7a7098d74888b9eb4070aec58e1cd29f26559fb3b8d32cc302d17c00fe629c20b94bece7b75867df5d2c63ad694fe754b06ca5f200fcc316532ee2d705c69d64e873a976d73f1bada85dedb1271bfd90f13e6eb1f607b197ea5741550829c40b5b9ab59f305fd460c462ac2ba9a50561b453053303105b3329e6aef4bf468da4ae276023c26fa39932d0ec40d874a849550e72f67b2f1e0974f835df6a8b5f3cd886483abd0da7cbccc6cd4df72aa5b104e63ea2bfeaf7b08d5176d2a9b128b8630468f625392397e2e43f63969e842f6e2c001c6da1cab2660eacaf8fdbc20520e1316a538406c480f3eefae89171f542b6aa5a8da797673764b0b05ac26a31511759cbdad6826ab621d208e0cf5282a76eb8453f8f768fd8d52dd408d64c0063149605de6af9b34bdf22202ea8d132cd797bbfb6ac72455000c493b18085957df0144f73b36b1aec77f8f5ca3c838d1c2b7e065db59df08b0e8b87dc6769a12ed8ed729c5a3c58468afc6f0c52604a3448b3dbca6a587ccff08bbdcd22e767169949942742142f52f837bfe97f49c801cad0b2d3fd22101188bd5e1dafeeabc4259abe0c7f2b96c5ded89eac5843e7cb95177755b6cf63edd6abaccf03fadcb7084988b2c28d7f3574da8775f6a2de3a429513837ad8319fefa6eb9bfaa1a1a8b06f9d58778c953ab1fc38b4569879416e65625d15ce233cbfffb2cbd56aeb16e07e05da7a52bff20f1d4e11643a328b28105ab74256507f9fccab3bfd0575b4b6fb0fdbeb448c9a1e4e780a4dfdabb2b487cd83f42764816d9a6f3e313349b95ce6fb5ca6dbb60d2f5c3b5157da94c84e2b7ce0e47e5dcbf4d7c146089b104979a5627e4f70a0a8d51a9ce358761119e0eb5ec3d2d7fea4f87227f9dfeaeb3a4ccd2b4cd38caa754c827d45ff0d00d520db11a49fdb6f0b4010203")
KEYSTREAM = [0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30]

def major_register(open_id, access_token, nickname, sync_ts, max_retries=6):
    encoded = "".join(chr(ord(c) ^ KEYSTREAM[i % len(KEYSTREAM)]) for i, c in enumerate(open_id))
    fields = {
        1: nickname, 2: access_token, 3: open_id, 5: 102000007,
        6: 4, 7: 1, 8: 4, 13: 1, 14: encoded.encode('latin1'), 15: LANG,
        16: 1, 20: CLIENT_VERSION, 21: 1, 22: bytes.fromhex(FIELD22_HEX),
    }
    payload = _aes_encrypt(_proto(fields))
    headers = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*", "X-GA-SV": str(sync_ts),
        "Authorization": "Bearer", "X-GA": "v1 1",
        "ReleaseVersion": RELEASE_VERSION,
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": UNITY_VERSION, "Host": LOGIN_HOST,
        "Connection": "Keep-Alive",
    }
    for attempt in range(max_retries):
        try:
            r = _GLOBAL_HTTP_SESSION.post(f"https://{LOGIN_HOST}/MajorRegister", data=payload, headers=headers, timeout=6.0)
            if r.status_code == 200:
                aid = _first_varint(r.content, 3)
                if aid: return str(aid)
            elif r.status_code in (400, 429):
                rotate_tor_ip()
        except Exception:
            pass
    return None

def upload_bio_sync(jwt, bio_text, base_url):
    endpoints = [f"{base_url}/UpdateSocialBasicInfo", f"{base_url}/SetSocialSignature", f"https://{LOGIN_HOST}/UpdateSocialBasicInfo"]
    headers = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
        "X-GA": "v1 1", "ReleaseVersion": RELEASE_VERSION,
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": UNITY_VERSION, "Authorization": f"Bearer {jwt}",
        "Connection": "Keep-Alive",
    }
    payload_variants = [{2: 17, 8: str(bio_text), 9: 1}, {1: str(bio_text)}, {2: 17, 5: {}, 6: {}, 8: str(bio_text), 9: 1, 11: {}, 12: {}}]
    for ep in endpoints:
        for pld in payload_variants:
            try:
                r = _GLOBAL_HTTP_SESSION.post(ep, headers=headers, data=_aes_encrypt(_proto(pld)), timeout=5)
                if r.status_code in (200, 201) and r.content:
                    return True
            except Exception:
                pass
    return False

def _connect_tcp(url, login_payload, sync_ts, jwt, account_id, key, iv):
    try:
        headers = {
            "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*", "Accept-Encoding": "deflate, gzip",
            "X-GA-SV": str(sync_ts), "Authorization": f"Bearer {jwt}",
            "X-GA": "v1 1", "ReleaseVersion": RELEASE_VERSION,
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Unity-Version": "2018.4.12f1",
        }
        r = _GLOBAL_HTTP_SESSION.post(f"{url}/GetLoginData", headers=headers, data=login_payload, timeout=6)
        if r.status_code == 200 and r.content:
            gl = r.content; gl_p = {}; pos = 0
            while pos < len(gl):
                try:
                    key2 = 0; shift = 0
                    while True:
                        b = gl[pos]; pos += 1
                        key2 |= (b & 0x7F) << shift
                        if not (b & 0x80): break
                        shift += 7
                    fn = key2 >> 3; wt = key2 & 0x07
                    if wt == 0:
                        val = 0; shift = 0
                        while True:
                            b = gl[pos]; pos += 1
                            val |= (b & 0x7F) << shift
                            if not (b & 0x80): break
                            shift += 7
                    elif wt == 2:
                        ln = 0; shift = 0
                        while True:
                            b = gl[pos]; pos += 1
                            ln |= (b & 0x7F) << shift
                            if not (b & 0x80): break
                            shift += 7
                        val = gl[pos:pos + ln]; pos += ln
                    elif wt == 5: val = gl[pos:pos + 4]; pos += 4
                    elif wt == 1: val = gl[pos:pos + 8]; pos += 8
                    else: break
                    gl_p.setdefault(fn, []).append(val)
                except Exception: break

            func_addr = gl_p.get(14, [None])[0]
            if func_addr and isinstance(func_addr, bytes):
                ip, port = func_addr.decode().split(":")
                s = socket.create_connection((ip, int(port)), timeout=4)
                _TuneSock(s)
                s.sendall(bytes.fromhex(BuildAuthToken(account_id, jwt, sync_ts, key, iv, mode="online")))
                register_tcp_socket(s, 300)
    except Exception:
        pass

def generate_single_sync(region, bio_text, default_url):
    sync_ts, sync_time_str = get_server_time()
    uid, password = guest_register()
    if not uid: return None

    token_data = guest_token(uid)
    if not token_data: return None

    open_id = token_data["open_id"]
    access_token = token_data["access_token"]
    nickname = generate_nickname()

    account_id = major_register(open_id, access_token, nickname, sync_ts)
    if not account_id: return None

    login_payload = PyL(access_token, open_id, sync_time_str, region)
    ml = MajorLogin(login_payload, sync_ts)
    if not ml: return None

    ad = ExtractMajorLogin(ml)
    if not ad: return None

    jwt = ad["jwt"]; key = ad["key"]; iv = ad["iv"]
    url = ad["url"] or default_url

    bio_ok = upload_bio_sync(jwt, bio_text, url)
    threading.Thread(target=_connect_tcp, args=(url, login_payload, sync_ts, jwt, account_id, key, iv), daemon=True).start()

    return {
        "uid": uid,
        "password": password,
        "account_id": account_id,
        "name": nickname,
        "open_id": open_id,
        "access_token": access_token,
        "region": region,
        "online_status": "ONLINE (TCP Active - 5m)",
        "bio_status": "SUCCESS" if bio_ok else "DEFAULT",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "credit": "🜲 𝗦𝗜𝗧𝗔𝗟 || 𝗩𝗗𝗖 !!",
    }

# ═══════════════ COLORED BOTTOM KEYBOARD UI & ADMIN PANEL ═══════════════
IS_RUNNING = False
MAX_LIMIT = 1000

def _make_colored_btn(text, style):
    """Creates a colored ReplyKeyboardButton (primary=Blue, success=Green, danger=Red)."""
    try:
        return types.KeyboardButton(text, style=style)
    except TypeError:
        return types.KeyboardButton(text)

def get_main_reply_keyboard(user_id):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    # Row 1: Blue (primary)
    kb.row(
        _make_colored_btn("🇧🇩 Generate BD", "primary"),
        _make_colored_btn("🇮🇳 Generate IND", "primary")
    )
    # Row 2: Blue (primary)
    kb.row(
        _make_colored_btn("📊 System Status", "primary"),
        _make_colored_btn("🔄 Rotate Tor IP", "primary")
    )
    # Row 3: Green (success) - Admin Management
    kb.row(
        _make_colored_btn("👥 Admin List", "success"),
        _make_colored_btn("➕ Add Admin", "success")
    )
    # Row 4: Red (danger) & Blue (primary)
    kb.row(
        _make_colored_btn("➖ Remove Admin", "danger"),
        _make_colored_btn("ℹ️ How to Use", "primary")
    )
    return kb

def get_amount_reply_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(
        _make_colored_btn("10 IDs", "primary"),
        _make_colored_btn("50 IDs", "primary"),
        _make_colored_btn("100 IDs", "primary")
    )
    kb.row(
        _make_colored_btn("250 IDs", "success"),
        _make_colored_btn("500 IDs", "success"),
        _make_colored_btn("1000 IDs", "success")
    )
    kb.row(
        _make_colored_btn("❌ Cancel", "danger")
    )
    return kb

def get_cancel_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(_make_colored_btn("❌ Cancel", "danger"))
    return kb

# ═══════════════ COMMAND & BUTTON HANDLERS ═══════════════
@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ <b>Access Denied!</b> You are not authorized to use this bot.")
        return

    role = "Super Owner" if is_owner(message.from_user.id) else "Admin"
    text = (
        "╔════════════════════════════╗\n"
        "     🔥 <b>FF ACCOUNT MANAGER</b> 🔥\n"
        "╚════════════════════════════╝\n"
        f"👤 <b>Your Role:</b> {role} (<code>{message.from_user.id}</code>)\n"
        "🛡️ <b>Network:</b> Tor SOCKS5 Auto-Rotation\n"
        "⚡ <b>Features:</b> Auto Gen • Auto Bio • 5m Online\n"
        "📦 <b>Max Batch Limit:</b> <code>1,000 IDs</code>\n\n"
        "👇 <b>Choose an option from the menu below:</b>"
    )
    bot.send_message(message.chat.id, text, reply_markup=get_main_reply_keyboard(message.from_user.id))

@bot.message_handler(commands=['gen'])
def handle_gen_command(message):
    global IS_RUNNING
    if not is_admin(message.from_user.id):
        return
    if IS_RUNNING:
        bot.reply_to(message, "⚠️ <b>Task In Progress!</b> Please wait until the current batch finishes.")
        return

    args = message.text.split()
    if len(args) != 3:
        bot.reply_to(message, "❌ <b>Invalid Format!</b>\nUsage: <code>/gen BD 50</code> or <code>/gen IND 1000</code>")
        return

    region = args[1].upper()
    if region not in ["BD", "IND"]:
        bot.reply_to(message, "❌ <b>Invalid Server!</b> Choose either <b>BD</b> or <b>IND</b>.")
        return

    try:
        count = int(args[2])
        if count <= 0 or count > MAX_LIMIT:
            bot.reply_to(message, f"❌ <b>Limit Exceeded!</b> Enter a number between <code>1</code> and <code>{MAX_LIMIT}</code>.")
            return
    except ValueError:
        bot.reply_to(message, "❌ <b>Invalid Number!</b> Example: <code>/gen IND 100</code>")
        return

    start_batch_process(message.chat.id, region, count, message.from_user.id)

@bot.message_handler(func=lambda m: True)
def handle_menu_buttons(message):
    global IS_RUNNING, ADMIN_IDS
    uid = message.from_user.id
    if not is_admin(uid):
        bot.reply_to(message, "⛔ <b>Access Denied!</b>")
        return

    text = message.text.strip()

    if text == "❌ Cancel":
        bot.send_message(message.chat.id, "🔙 <b>Returned to Main Menu.</b>", reply_markup=get_main_reply_keyboard(uid))

    elif text == "🇧🇩 Generate BD":
        if IS_RUNNING:
            bot.reply_to(message, "⚠️ <b>A batch is already running!</b> Please wait.")
            return
        msg = bot.send_message(
            message.chat.id,
            "🇧🇩 <b>BD SERVER SELECTED</b>\n\nSelect a preset amount below or type a custom number (<code>1 - 1000</code>):",
            reply_markup=get_amount_reply_keyboard()
        )
        bot.register_next_step_handler(msg, step_select_amount, "BD")

    elif text == "🇮🇳 Generate IND":
        if IS_RUNNING:
            bot.reply_to(message, "⚠️ <b>A batch is already running!</b> Please wait.")
            return
        msg = bot.send_message(
            message.chat.id,
            "🇮🇳 <b>IND SERVER SELECTED</b>\n\nSelect a preset amount below or type a custom number (<code>1 - 1000</code>):",
            reply_markup=get_amount_reply_keyboard()
        )
        bot.register_next_step_handler(msg, step_select_amount, "IND")

    elif text == "📊 System Status":
        with _TCP_SOCKET_LOCK:
            online_count = len(_ACTIVE_TCP_SOCKETS)
        tor_ip = get_current_tor_ip()
        status_text = (
            "📊 <b>SYSTEM DIAGNOSTICS</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙️ <b>Engine State:</b> {'🔴 Busy (Generating)' if IS_RUNNING else '🟢 Ready (Idle)'}\n"
            f"🛡️ <b>Tor Exit IP:</b> <code>{tor_ip}</code>\n"
            f"🤖 <b>Active Online IDs:</b> <code>{online_count}</code>\n"
            f"👥 <b>Total Admins:</b> <code>{len(ADMIN_IDS)}</code>\n"
            f"📦 <b>Max Batch Limit:</b> <code>{MAX_LIMIT}</code>"
        )
        bot.send_message(message.chat.id, status_text, reply_markup=get_main_reply_keyboard(uid))

    elif text == "🔄 Rotate Tor IP":
        wait_msg = bot.send_message(message.chat.id, "🔄 <b>Rotating Tor Circuit...</b>")
        rotate_tor_ip(force=True)
        new_ip = get_current_tor_ip()
        bot.edit_message_text(
            f"✅ <b>Tor IP Rotated Successfully!</b>\n🌐 <b>New Exit IP:</b> <code>{new_ip}</code>",
            message.chat.id,
            wait_msg.message_id
        )

    elif text == "👥 Admin List":
        lines = [f"👥 <b>AUTHORIZED ADMINS ({len(ADMIN_IDS)})</b>", "━━━━━━━━━━━━━━━━━━━━━━"]
        for idx, aid in enumerate(ADMIN_IDS, 1):
            tag = "👑 <b>[Super Owner]</b>" if aid in OWNER_IDS else "🛡️ <b>[Admin]</b>"
            lines.append(f"{idx}. <code>{aid}</code> — {tag}")
        bot.send_message(message.chat.id, "\n".join(lines), reply_markup=get_main_reply_keyboard(uid))

    elif text == "➕ Add Admin":
        if not is_owner(uid):
            bot.reply_to(message, "⛔ <b>Permission Denied!</b> Only Super Owners can add new admins.")
            return
        msg = bot.send_message(
            message.chat.id,
            "➕ <b>ADD NEW ADMIN</b>\n\nSend the Telegram User ID to grant access:",
            reply_markup=get_cancel_keyboard()
        )
        bot.register_next_step_handler(msg, step_add_admin)

    elif text == "➖ Remove Admin":
        if not is_owner(uid):
            bot.reply_to(message, "⛔ <b>Permission Denied!</b> Only Super Owners can remove admins.")
            return
        removable = [aid for aid in ADMIN_IDS if aid not in OWNER_IDS]
        if not removable:
            bot.send_message(message.chat.id, "ℹ️ <b>No removable admins found.</b> (Super Owners cannot be removed).", reply_markup=get_main_reply_keyboard(uid))
            return
        admin_str = "\n".join([f"• <code>{x}</code>" for x in removable])
        msg = bot.send_message(
            message.chat.id,
            f"➖ <b>REMOVE ADMIN</b>\n\nRemovable Admins:\n{admin_str}\n\nSend the User ID to remove:",
            reply_markup=get_cancel_keyboard()
        )
        bot.register_next_step_handler(msg, step_remove_admin)

    elif text == "ℹ️ How to Use":
        help_text = (
            "ℹ️ <b>BOT USAGE GUIDE</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "1️⃣ Tap <b>Generate BD</b> or <b>Generate IND</b>.\n"
            "2️⃣ Select a preset amount or enter any number up to <code>1,000</code>.\n"
            "3️⃣ Wait for completion — the bot will deliver <code>.txt</code> and <code>.json</code> files directly.\n\n"
            "⚡ <b>Direct Command:</b>\n"
            "• <code>/gen BD 100</code>\n"
            "• <code>/gen IND 1000</code>\n\n"
            "🤖 <i>Every generated ID automatically receives a custom bio and stays online in-game for 5 minutes.</i>"
        )
        bot.send_message(message.chat.id, help_text, reply_markup=get_main_reply_keyboard(uid))

# ═══════════════ STEP HANDLERS ═══════════════
def step_select_amount(message, region):
    uid = message.from_user.id
    if not is_admin(uid):
        return
    raw = message.text.strip()
    if raw == "❌ Cancel":
        bot.send_message(message.chat.id, "🔙 <b>Cancelled.</b> Returned to Main Menu.", reply_markup=get_main_reply_keyboard(uid))
        return

    # Parse "10 IDs" or plain number "25"
    num_str = raw.replace("IDs", "").replace("ID", "").strip()
    try:
        count = int(num_str)
        if count <= 0 or count > MAX_LIMIT:
            bot.send_message(
                message.chat.id,
                f"❌ <b>Invalid Amount!</b> Enter a number between <code>1</code> and <code>{MAX_LIMIT}</code>.",
                reply_markup=get_main_reply_keyboard(uid)
            )
            return
    except ValueError:
        bot.send_message(message.chat.id, "❌ <b>Invalid Input!</b> Operation cancelled.", reply_markup=get_main_reply_keyboard(uid))
        return

    start_batch_process(message.chat.id, region, count, uid)

def step_add_admin(message):
    global ADMIN_IDS
    uid = message.from_user.id
    if not is_owner(uid):
        return
    raw = message.text.strip()
    if raw == "❌ Cancel":
        bot.send_message(message.chat.id, "🔙 <b>Cancelled.</b>", reply_markup=get_main_reply_keyboard(uid))
        return
    try:
        new_id = int(raw)
        if new_id in ADMIN_IDS:
            bot.send_message(message.chat.id, f"⚠️ User <code>{new_id}</code> is already an Admin.", reply_markup=get_main_reply_keyboard(uid))
            return
        ADMIN_IDS.append(new_id)
        save_admins(ADMIN_IDS)
        bot.send_message(message.chat.id, f"✅ <b>Admin Added!</b>\n🆔 User ID: <code>{new_id}</code>", reply_markup=get_main_reply_keyboard(uid))
    except ValueError:
        bot.send_message(message.chat.id, "❌ <b>Invalid User ID!</b> Numbers only.", reply_markup=get_main_reply_keyboard(uid))

def step_remove_admin(message):
    global ADMIN_IDS
    uid = message.from_user.id
    if not is_owner(uid):
        return
    raw = message.text.strip()
    if raw == "❌ Cancel":
        bot.send_message(message.chat.id, "🔙 <b>Cancelled.</b>", reply_markup=get_main_reply_keyboard(uid))
        return
    try:
        rem_id = int(raw)
        if rem_id in OWNER_IDS:
            bot.send_message(message.chat.id, "⛔ <b>Cannot remove a Super Owner!</b>", reply_markup=get_main_reply_keyboard(uid))
            return
        if rem_id not in ADMIN_IDS:
            bot.send_message(message.chat.id, f"⚠️ User <code>{rem_id}</code> is not in the Admin list.", reply_markup=get_main_reply_keyboard(uid))
            return
        ADMIN_IDS.remove(rem_id)
        save_admins(ADMIN_IDS)
        bot.send_message(message.chat.id, f"🗑️ <b>Admin Removed!</b>\n🆔 User ID: <code>{rem_id}</code>", reply_markup=get_main_reply_keyboard(uid))
    except ValueError:
        bot.send_message(message.chat.id, "❌ <b>Invalid User ID!</b> Numbers only.", reply_markup=get_main_reply_keyboard(uid))

# ═══════════════ BATCH EXECUTION ENGINE ═══════════════
def start_batch_process(chat_id, region, count, user_id):
    global IS_RUNNING
    if IS_RUNNING:
        bot.send_message(chat_id, "⚠️ <b>A generation task is already running!</b>", reply_markup=get_main_reply_keyboard(user_id))
        return

    IS_RUNNING = True
    bot.send_message(chat_id, f"⚡ <b>Starting {region} Generation ({count} IDs)...</b>", reply_markup=get_main_reply_keyboard(user_id))
    status_msg = bot.send_message(
        chat_id,
        f"🚀 <b>Initializing Tor Batch Generation...</b>\n\n"
        f"🌍 <b>Server:</b> {region}\n"
        f"🎯 <b>Target:</b> <code>{count} IDs</code>\n"
        f"📊 <b>Progress:</b> <code>0/{count}</code> (0%)"
    )
    threading.Thread(target=run_generation_task, args=(chat_id, status_msg.message_id, region, count), daemon=True).start()

def run_generation_task(chat_id, msg_id, region, target_count):
    global IS_RUNNING
    results = []
    bio_text = "[b][FFD700]TG-@SOURAV9T9" if region == "BD" else "[b][FF0000]TG-@SOURAV9T9"
    default_url = "https://clientbp.ppmainecoonghj.com" if region == "BD" else "https://client.ind.freefiremobile.com"

    update_step = 1 if target_count <= 10 else (5 if target_count <= 100 else 25)
    start_time = time.time()

    try:
        with ThreadPoolExecutor(max_workers=25) as executor:
            while len(results) < target_count:
                needed = target_count - len(results)
                batch_size = min(needed, 100)
                futures = [executor.submit(generate_single_sync, region, bio_text, default_url) for _ in range(batch_size)]

                for future in as_completed(futures):
                    if len(results) >= target_count:
                        break
                    res = future.result()
                    if res:
                        results.append(res)
                        current = len(results)
                        if current % 80 == 0:
                            threading.Thread(target=rotate_tor_ip, daemon=True).start()

                        if current % update_step == 0 or current == target_count:
                            percent = int((current / target_count) * 100)
                            elapsed = int(time.time() - start_time)
                            try:
                                bot.edit_message_text(
                                    f"⚡ <b>GENERATING ACCOUNTS ({region})</b>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━━━\n"
                                    f"📊 <b>Progress:</b> <code>{current}/{target_count}</code> (<b>{percent}%</b>)\n"
                                    f"🆔 <b>Latest UID:</b> <code>{res['account_id']}</code>\n"
                                    f"⏱ <b>Elapsed Time:</b> <code>{elapsed}s</code>",
                                    chat_id=chat_id,
                                    message_id=msg_id
                                )
                            except Exception:
                                pass

        total_time = round(time.time() - start_time, 1)
        ts_file = int(time.time())
        json_filename = f"FF_{region}_{target_count}IDs_{ts_file}.json"
        txt_filename = f"FF_{region}_{target_count}IDs_{ts_file}.txt"

        with open(json_filename, "w", encoding="utf-8") as jf:
            json.dump(results, jf, indent=2, ensure_ascii=False)

        with open(txt_filename, "w", encoding="utf-8") as tf:
            for acc in results:
                tf.write(f"GAME_UID: {acc['account_id']} | GARENA_UID: {acc['uid']} | PASS: {acc['password']} | NAME: {acc['name']} | REGION: {acc['region']} | BIO: {acc['bio_status']}\n")

        bot.edit_message_text(
            f"✅ <b>BATCH COMPLETED SUCCESSFULLY</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🌍 <b>Server:</b> {region}\n"
            f"📦 <b>Generated:</b> <code>{len(results)}/{target_count} IDs</code>\n"
            f"⏱ <b>Time Taken:</b> <code>{total_time}s</code>\n"
            f"🤖 <b>Status:</b> All IDs kept online in-game for 5 minutes.",
            chat_id=chat_id,
            message_id=msg_id
        )

        with open(txt_filename, "rb") as tf:
            bot.send_document(chat_id, tf, caption=f"📄 <b>{region} Accounts ({len(results)} IDs) — TXT Format</b>")
        with open(json_filename, "rb") as jf:
            bot.send_document(chat_id, jf, caption=f"🗂 <b>{region} Accounts ({len(results)} IDs) — JSON Format</b>")

        os.remove(txt_filename)
        os.remove(json_filename)

    except Exception as e:
        bot.send_message(chat_id, f"❌ <b>System Error:</b> <code>{str(e)}</code>")
    finally:
        IS_RUNNING = False

if __name__ == "__main__":
    print("🤖 Tor-Enabled Colored Keyboard FF Bot is running...")
    bot.infinity_polling(skip_pending=True)
