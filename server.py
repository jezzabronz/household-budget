"""Household budget server. Standard library only.
The budget lives in data/budget.json and the mortgage model in data/mortgage.json."""
import base64, datetime, gzip, hashlib, hmac, html, json, os, re, secrets, sys, threading, time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("BUDGET_DATA") or os.path.join(HERE, "data")
BACKUPS = os.path.join(DATA, "backups")
PASSWORD = os.environ.get("BUDGET_PASSWORD", "")
PORT = int(os.environ.get("BUDGET_PORT") or 8099)
OPEN_OK = os.environ.get("BUDGET_NO_PASSWORD") == "1"
TRUST_PROXY = os.environ.get("BUDGET_TRUST_PROXY") == "1"
KEEP_DAYS = 60
MAX_BYTES = 5_000_000
LOCK = threading.Lock()


def valid_budget(d):
    return (isinstance(d, dict) and isinstance(d.get("items"), list)
            and (isinstance(d.get("pays"), list)
                 # Saved before pays became a list. The page converts it, and it is stored the new way on the next change.
                 or (isinstance(d.get("payM"), dict) and isinstance(d.get("payF"), dict))))


def valid_mortgage(d):
    return isinstance(d, dict) and isinstance(d.get("splits"), list) and isinstance(d.get("lumps"), list)


# Both files are made on first save. Until then the budget page shows its setup form.
STORES = {"budget": valid_budget, "mortgage": valid_mortgage}
NAME = os.environ.get("BUDGET_NAME") or "Budget"
VERSION = re.sub(r"[^\w.+-]", "", os.environ.get("APP_VERSION") or "") or "dev"  # set when the image is built
# Needed to install the app, so these are served without the PIN. None of them hold any budget data.
STATIC = {"/" + n: k for n, k in {"icon-192.png": "image/png", "icon-512.png": "image/png", "icon-maskable.png": "image/png", "icon-apple.png": "image/png",
                                  "sw.js": "text/javascript", "offline.html": "text/html"}.items()}
MANIFEST = {"name": NAME, "short_name": NAME, "start_url": "./", "scope": "./", "display": "standalone", "background_color": "#0a4950", "theme_color": "#0a4950",
            "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
                      {"src": "icon-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
HEAD = """<link rel="manifest" href="manifest.webmanifest"><link rel="icon" type="image/png" href="icon-192.png"><link rel="apple-touch-icon" href="icon-apple.png">
<meta name="theme-color" content="#0a4950"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="%s">
<script>if('serviceWorker' in navigator&&top===self)navigator.serviceWorker.register('sw.js').catch(()=>{})</script>""" % html.escape(NAME, quote=True)
PAGES = {"/": "index.html", "/index.html": "index.html", "/mortgage": "mortgage.html", "/mortgage.html": "mortgage.html"}


def path_of(name):
    return os.path.join(DATA, name + ".json")


def read(name):
    check = STORES[name]
    if not os.path.exists(path_of(name)):
        # Backups without the live file means it was lost, not that this is a new install.
        if os.path.isdir(BACKUPS) and any(n.startswith(name + "-") for n in os.listdir(BACKUPS)):
            raise ValueError("%s.json is missing but has backups" % name)
        return {"rev": 0, "savedAt": "", "data": None}
    with open(path_of(name), encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc.get("rev"), int) or not check(doc.get("data")):
        raise ValueError("%s.json is not a %s file" % (name, name))
    return doc


def page(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read().replace("<!--app-->", HEAD, 1).replace("{{version}}", VERSION, 1).encode("utf-8")


def write(path, doc, mode=0o644):
    """Write beside the target, then swap, so a power cut cannot leave half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        os.chmod(tmp, mode)
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def daily_backup(name, doc):
    """Keep the file as it was before the first change of each day."""
    if doc.get("data") is None:
        return
    os.makedirs(BACKUPS, exist_ok=True)
    path = os.path.join(BACKUPS, "%s-%s.json" % (name, datetime.date.today().isoformat()))
    if not os.path.exists(path):
        write(path, doc)
        old = sorted(n for n in os.listdir(BACKUPS) if n.startswith(name + "-") and n.endswith(".json"))
        for old_name in old[:-KEEP_DAYS]:
            os.remove(os.path.join(BACKUPS, old_name))


def store_of(path):
    """/api/budget, /api/rev (the budget's), /api/mortgage, /api/mortgage/rev -> (name, wants_rev_only)."""
    if path == "/api/rev":
        return "budget", True
    parts = path.split("/")
    if len(parts) in (3, 4) and parts[1] == "api" and parts[2] in STORES:
        if len(parts) == 3:
            return parts[2], False
        if parts[3] == "rev":
            return parts[2], True
    return None, False


class Lock:
    """The PIN, the devices that are unlocked, and the limits on guessing. Kept in data/auth.json:
    the PIN as a salted scrypt hash, and each device's random token as a hash."""
    PATH = os.path.join(DATA, "auth.json")
    FREE_TRIES, FIRST_WAIT, MAX_WAIT, DAY, DAY_TRIES = 5, 30, 900, 86400, 100
    KEEP, SHORT, MAX_DEVICES = 90 * 86400, 12 * 3600, 50

    def __init__(self):
        self.lock, self.wrong, self.all_wrong = threading.RLock(), {}, []
        if os.path.exists(self.PATH):
            with open(self.PATH, encoding="utf-8") as f:
                self.d = json.load(f)
        else:
            self.d = {"id": secrets.token_hex(4), "salt": "", "hash": "", "devices": {}}
            pin = os.environ.get("BUDGET_PIN", "")
            if pin:
                if not self.good(pin):
                    sys.exit("BUDGET_PIN must be 4 to 12 digits.")
                self.set_pin(pin)

    @staticmethod
    def good(pin):
        return isinstance(pin, str) and pin.isascii() and pin.isdigit() and 4 <= len(pin) <= 12

    @staticmethod
    def digest(pin, salt):
        return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()

    @property
    def on(self):
        return bool(self.d["hash"])

    @property
    def cookie(self):
        return "budget_" + self.d["id"]  # cookies are shared between ports, so each budget needs its own name

    def save(self):
        write(self.PATH, self.d, 0o600)

    def set_pin(self, pin):
        """Set the PIN, or turn it off with None. Every device has to unlock again."""
        with self.lock:
            salt = secrets.token_hex(16)
            self.d.update(salt=salt if pin else "", hash=self.digest(pin, salt) if pin else "", devices={})
            self.save()

    def wait(self, who, now):
        self.all_wrong = [t for t in self.all_wrong if now - t < self.DAY]
        if len(self.all_wrong) >= self.DAY_TRIES:
            return int(self.all_wrong[-self.DAY_TRIES] + self.DAY - now) + 1
        n, last = self.wrong.get(who, (0, 0))
        if n < self.FREE_TRIES or now - last > self.DAY:
            return 0
        return max(0, int(last + min(self.MAX_WAIT, self.FIRST_WAIT * 2 ** min(n - self.FREE_TRIES, 9)) - now + 0.999))

    def check(self, pin, who):
        """(right, seconds to wait). One at a time, so many guesses at once cannot slip past the limits."""
        with self.lock:
            now = time.time()
            w = self.wait(who, now)
            if w:
                return False, w
            if self.good(pin) and hmac.compare_digest(self.digest(pin, self.d["salt"]), self.d["hash"]):
                self.wrong.pop(who, None)
                return True, 0
            n, last = self.wrong.get(who, (0, 0))
            if len(self.wrong) > 1000:
                self.wrong = {k: v for k, v in self.wrong.items() if now - v[1] < self.MAX_WAIT}
            self.wrong[who] = ((n if now - last <= self.DAY else 0) + 1, now)
            self.all_wrong.append(now)
            return False, self.wait(who, now)

    def add_device(self, keep):
        with self.lock:
            now, token = time.time(), secrets.token_urlsafe(32)
            live = sorted(((k, t) for k, t in self.d["devices"].items() if t > now), key=lambda x: x[1])
            self.d["devices"] = dict(live[-(self.MAX_DEVICES - 1):])
            self.d["devices"][hashlib.sha256(token.encode()).hexdigest()] = now + (self.KEEP if keep else self.SHORT)
            self.save()
            return token

    def knows(self, token):
        return self.d["devices"].get(hashlib.sha256(token.encode()).hexdigest(), 0) > time.time()

    def forget(self, token):
        with self.lock:
            if self.d["devices"].pop(hashlib.sha256(token.encode()).hexdigest(), None):
                self.save()


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def send(self, code, body, kind="application/json", extra=()):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        small = len(body) > 1000 and not kind.startswith("image/") and "gzip" in self.headers.get("Accept-Encoding", "")
        if small:
            body = gzip.compress(body, 6)
        self.send_response(code)
        if small:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Type", kind if kind.startswith("image/") else kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def token(self):
        try:
            c = SimpleCookie(self.headers.get("Cookie", "")).get(AUTH.cookie)
        except CookieError:
            c = None
        return c.value if c else ""

    def set_cookie(self, token, age):
        safe = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return ("Set-Cookie", "%s=%s; Path=/; HttpOnly; SameSite=Lax%s%s" % (AUTH.cookie, token, safe, "" if age is None else "; Max-Age=%d" % age))

    def who(self):
        """The visitor's address. A proxy's word for it is only taken when BUDGET_TRUST_PROXY=1."""
        return (TRUST_PROXY and self.headers.get("X-Real-IP")) or self.client_address[0]

    def allowed(self):
        if AUTH.on:
            if AUTH.knows(self.token()):
                return True
            if self.command == "GET" and self.path.split("?")[0] in PAGES:
                self.send(401, page("lock.html"), "text/html")
            else:
                self.send(401, {"error": "PIN needed"})
            return False
        if not PASSWORD:
            return True
        given = ""
        head = self.headers.get("Authorization", "")
        if head.startswith("Basic "):
            try:
                given = base64.b64decode(head[6:]).decode("utf-8").partition(":")[2]
            except ValueError:
                pass
        if hmac.compare_digest(given.encode("utf-8"), PASSWORD.encode("utf-8")):
            return True
        if head:
            time.sleep(1)
        self.send(401, {"error": "Password needed"}, extra=[("WWW-Authenticate", 'Basic realm="Household budget", charset="UTF-8"')])
        return False

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            return self.send(200, {"ok": True})
        if path == "/manifest.webmanifest":
            return self.send(200, MANIFEST, "application/manifest+json")
        if path in STATIC:
            try:
                with open(os.path.join(HERE, "static", path[1:]), "rb") as f:
                    return self.send(200, f.read(), STATIC[path])
            except OSError:
                return self.send(404, {"error": "Not found"})
        if not self.allowed():
            return
        if path in PAGES:
            try:
                return self.send(200, page(PAGES[path]), "text/html")
            except OSError:
                return self.send(404, {"error": "Not found"})
        if path == "/api/lock":
            return self.send(200, {"pin": AUTH.on, "canChange": AUTH.on or not PASSWORD, "canTurnOff": OPEN_OK})
        name, rev_only = store_of(path)
        if not name:
            return self.send(404, {"error": "Not found"})
        try:
            with LOCK:
                doc = read(name)
        except (OSError, ValueError) as e:
            print("Cannot read %s.json:" % name, e, file=sys.stderr, flush=True)
            return self.send(500, {"error": "%s.json is missing or damaged. Copies are in data/backups." % name})
        self.send(200, {"rev": doc["rev"]} if rev_only else doc)

    def do_PUT(self):
        self.close_connection = True
        if not self.allowed():
            return
        name, rev_only = store_of(self.path)
        if not name or rev_only:
            return self.send(404, {"error": "Not found"})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.send(415, {"error": "JSON only"})
        try:
            size = int(self.headers.get("Content-Length", ""))
            if not 0 < size <= MAX_BYTES:
                raise ValueError
            new = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(new, dict) or not STORES[name](new.get("data")):
                raise ValueError
        except ValueError:
            return self.send(400, {"error": "Not a %s" % name})
        try:
            with LOCK:
                doc = read(name)
                if new.get("rev") != doc["rev"]:
                    return self.send(409, doc)
                daily_backup(name, doc)
                doc = {"rev": doc["rev"] + 1, "savedAt": datetime.datetime.now().isoformat(timespec="seconds"), "data": new["data"]}
                write(path_of(name), doc)
        except (OSError, ValueError) as e:
            print("Cannot save %s:" % name, e, file=sys.stderr, flush=True)
            return self.send(500, {"error": "The server could not save"})
        self.send(200, {"rev": doc["rev"]})

    def do_POST(self):
        self.close_connection = True
        path = self.path.split("?")[0]
        if path not in ("/api/login", "/api/logout", "/api/pin"):
            return self.send(404, {"error": "Not found"})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.send(415, {"error": "JSON only"})
        try:
            size = int(self.headers.get("Content-Length", ""))
            if not 0 < size <= 1000:
                raise ValueError
            d = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(d, dict):
                raise ValueError
        except ValueError:
            return self.send(400, {"error": "Not understood"})
        if path == "/api/login":
            if not AUTH.on:
                return self.send(200, {"ok": True})
            return self.try_pin(d.get("pin")) and self.unlock(bool(d.get("keep")))
        if not self.allowed():
            return
        if path == "/api/logout":
            AUTH.forget(self.token())
            return self.send(200, {"ok": True}, extra=[self.set_cookie("", 0)])
        new = d.get("new")
        if PASSWORD and not AUTH.on:
            return self.send(403, {"error": "This budget uses a password from its settings file."})
        if new is None and not OPEN_OK:
            return self.send(403, {"error": "This budget has to have a PIN."})
        if new is not None and not AUTH.good(new):
            return self.send(400, {"error": "Use 4 to 12 digits."})
        if AUTH.on and not self.try_pin(d.get("current")):
            return
        AUTH.set_pin(new)
        if new is None:
            return self.send(200, {"ok": True}, extra=[self.set_cookie("", 0)])
        self.unlock(bool(d.get("keep")))

    def try_pin(self, pin):
        right, wait = AUTH.check(pin, self.who())
        if not right:
            self.send(429 if wait else 403, {"error": "That PIN isn't right.", "wait": wait})
        return right

    def unlock(self, keep):
        self.send(200, {"ok": True}, extra=[self.set_cookie(AUTH.add_device(keep), AUTH.KEEP if keep else None)])

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    AUTH = Lock()
    if not AUTH.on and not PASSWORD and not OPEN_OK:
        sys.exit("Set BUDGET_PIN first (or BUDGET_NO_PASSWORD=1 to let anyone on your network in).")
    print("Household budget on port %d, data in %s" % (PORT, DATA), flush=True)
    ThreadingHTTPServer((os.environ.get("BUDGET_HOST", "0.0.0.0"), PORT), Handler).serve_forever()
