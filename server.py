#!/usr/bin/env python3
"""NOMO AUTO server — Powered by Softwo, A Fixmejo Company. Zero dependencies (Python 3.9+).
Stores data (SQLite), proxies official-API calls (no browser CORS limits), receives Meta/WhatsApp webhooks."""
import json, os, sqlite3, time, urllib.request, urllib.error, mimetypes, threading, base64, hmac, hashlib, ipaddress, smtplib, ssl, secrets, socket, re
from html.parser import HTMLParser
from urllib.parse import urljoin
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
ROOT = Path(__file__).parent
DB = os.environ.get("NOMO_DB", str(ROOT / "data" / "nomo.db"))
PORT = int(os.environ.get("PORT", 8080)); HOST = os.environ.get("HOST", "127.0.0.1")
KINDS = {"contacts", "posts", "automations", "integrations", "messages", "logs", "chats", "queue", "history"}
HOSTS = {"graph.facebook.com", "www.googleapis.com", "api.linkedin.com", "api.twitter.com", "api.x.com", "open.tiktokapis.com", "api.pinterest.com",
         "api.telegram.org", "api.openai.com", "generativelanguage.googleapis.com", "api.anthropic.com", "api.groq.com", "api.deepseek.com",
         "api.mistral.ai", "openrouter.ai", "api.x.ai"}
Path(DB).parent.mkdir(parents=True, exist_ok=True); lock = threading.Lock()
def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c
with db() as c:
    c.execute("create table if not exists items(id integer primary key, kind text, data text, ts real)")
    c.execute("create table if not exists settings(k text primary key, v text)")
def rows(kind):
    with db() as c: return [{**json.loads(r["data"]), "id": r["id"], "ts": r["ts"]} for r in c.execute("select * from items where kind=? order by id desc", (kind,))]
def add(kind, d):
    with lock, db() as c: return c.execute("insert into items(kind,data,ts) values(?,?,?)", (kind, json.dumps(d), time.time())).lastrowid
def S(k, d=""):
    with db() as c: r = c.execute("select v from settings where k=?", (k,)).fetchone(); return r["v"] if r else d
def setS(k, v):
    with lock, db() as c: c.execute("insert or replace into settings values(?,?)", (k, str(v)))
if not S("wh_verify"): setS("wh_verify", "nomo_" + secrets.token_hex(6))
def allowed(url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname: return False
    if u.hostname in HOSTS: return u.scheme == "https"
    try:  # local / private network AI (Ollama, LM Studio) only
        ip = ipaddress.ip_address(u.hostname); return ip.is_private or ip.is_loopback
    except ValueError: return u.hostname == "localhost"
def proxy(q):
    if not allowed(q["url"]): return {"status": 400, "body": {"error": {"message": "Host not allowed by NOMO proxy"}}}
    data = q.get("body"); data = json.dumps(data).encode() if isinstance(data, (dict, list)) else (data.encode() if data else None)
    h = {"Content-Type": "application/json", **(q.get("headers") or {})}
    req = urllib.request.Request(q["url"], data=data, method=q.get("method", "GET"), headers=h)
    try:
        with urllib.request.urlopen(req, timeout=40) as r: code, raw = r.status, r.read()
    except urllib.error.HTTPError as e: code, raw = e.code, e.read()
    except Exception as e: return {"status": 0, "body": {"error": {"message": str(e)}}}
    try: return {"status": code, "body": json.loads(raw or b"{}")}
    except Exception: return {"status": code, "body": {"text": raw.decode("utf8", "ignore")[:2000]}}
def have(ext):
    return any(m.get("ext_id") == ext for m in rows("messages"))
def connected(prov):
    return any(x.get("prov") == prov and x.get("status") == "connected" and not x.get("demo") for x in rows("integrations"))
def webhook(obj):
    n = 0
    for e in obj.get("entry", []):
        for ch in e.get("changes", []):
            v = ch.get("value", {})
            for m in v.get("messages", []):
                if have(m["id"]): continue
                nm = (v.get("contacts") or [{}])[0].get("profile", {}).get("name", m["from"])
                add("messages", {"platform": "whatsapp", "type": "dm", "from": nm, "text": (m.get("text") or {}).get("body", "[non-text message]"), "ext_id": m["id"],
                                 "ref": {"to": m["from"], "phone_id": v.get("metadata", {}).get("phone_number_id")}, "read": False, "at": time.time()}); n += 1
            # Instagram comments (real-time)
            if ch.get("field") == "comments" and v.get("id") and obj.get("object") == "instagram":
                frm = v.get("from") or {}
                if have(v["id"]) or str(frm.get("id")) == str(e.get("id")): continue
                add("messages", {"platform": "instagram", "type": "comment", "from": "@" + str(frm.get("username") or frm.get("id") or "user"), "text": v.get("text", ""), "ext_id": v["id"],
                                 "post_id": (v.get("media") or {}).get("id"), "ref": {"comment_id": v["id"]}, "read": False, "at": time.time()}); n += 1
            # Facebook Page comments (real-time)
            if ch.get("field") == "feed" and v.get("item") == "comment" and v.get("verb") == "add" and v.get("comment_id"):
                frm = v.get("from") or {}
                if have(v["comment_id"]) or str(frm.get("id")) == str(e.get("id")): continue
                add("messages", {"platform": "facebook", "type": "comment", "from": frm.get("name") or "Facebook user", "text": v.get("message", ""), "ext_id": v["comment_id"],
                                 "post_id": v.get("post_id"), "ref": {"comment_id": v["comment_id"]}, "read": False, "at": time.time()}); n += 1
        for m in e.get("messaging", []):
            mid = (m.get("message") or {}).get("mid")
            if not mid or have(mid) or (m["message"].get("is_echo")): continue
            if obj.get("object") == "instagram": plat = "instagram"
            else: plat = "messenger" if (connected("messenger") or not connected("facebook")) else "facebook"
            add("messages", {"platform": plat, "type": "dm", "from": m["sender"]["id"],
                             "text": m["message"].get("text", "[attachment]"), "ext_id": mid, "ref": {"to": m["sender"]["id"], "page_id": e.get("id")}, "read": False, "at": time.time()}); n += 1
    return n

# ---------- website reader (for AI replies) ----------
class _Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.out = []; self.skip = 0; self.title = ""; self.in_title = False; self.links = []; self._a = None
    def handle_starttag(self, t, a):
        a = dict(a)
        if t in ("script", "style", "noscript", "svg", "template"): self.skip += 1
        if t == "title": self.in_title = True
        if t == "meta" and (a.get("name") or a.get("property") or "").lower() in ("description", "og:description") and a.get("content"): self.out.append(a["content"])
        if t == "a" and a.get("href"): self._a = [a["href"], ""]
        if t in ("p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section"): self.out.append("\n")
    def handle_endtag(self, t):
        if t in ("script", "style", "noscript", "svg", "template") and self.skip: self.skip -= 1
        if t == "title": self.in_title = False
        if t == "a" and self._a: self.links.append(tuple(self._a)); self._a = None
    def handle_data(self, d):
        if self.in_title: self.title += d; return
        if self.skip: return
        d = d.strip()
        if d:
            self.out.append(d + " ")
            if self._a is not None: self._a[1] += d + " "
def public_host_ok(host):
    try: infos = socket.getaddrinfo(host, None)
    except OSError: return False
    for i in infos:
        ip = ipaddress.ip_address(i[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified: return False
    return True
class _Safe(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlparse(newurl)
        if u.scheme not in ("http", "https") or not u.hostname or not public_host_ok(u.hostname): raise urllib.error.URLError("Redirect to a private address was blocked")
        return super().redirect_request(req, fp, code, msg, headers, newurl)
def read_page(url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname: raise RuntimeError("Enter a full website address, e.g. https://example.com")
    if not public_host_ok(u.hostname): raise RuntimeError("That address is not a public website")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; NOMO-AUTO/1.0)", "Accept": "text/html,*/*;q=0.5"})
    try:
        with urllib.request.build_opener(_Safe()).open(req, timeout=15) as r:
            if "html" not in (r.headers.get("Content-Type") or "text/html").lower(): raise RuntimeError("That address is not a web page")
            raw = r.read(1_500_000); cs = r.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as e: raise RuntimeError(f"The website answered HTTP {e.code}")
    except urllib.error.URLError as e: raise RuntimeError("Could not open the website: " + str(e.reason))
    except (OSError, ValueError) as e: raise RuntimeError("Could not open the website: " + str(e))
    p = _Text(); p.feed(raw.decode(cs, "ignore"))
    text = re.sub(r"[ \t]+", " ", "".join(p.out)); text = re.sub(r"\s*\n\s*", "\n", text).strip()
    return p.title.strip(), text, p.links
def fetch_site(url):
    url = url.strip()
    if "://" not in url: url = "https://" + url
    title, text, links = read_page(url); parts = [text]; seen = {url.rstrip("/")}; base = urlparse(url)
    want = re.compile(r"service|price|pricing|plan|product|about|contact|offer|course|package|faq", re.I)
    for href, label in links:
        if len(seen) >= 4: break
        full = urljoin(url, href.split("#")[0]); q = urlparse(full)
        if q.hostname != base.hostname or full.rstrip("/") in seen or not want.search(q.path + " " + label): continue
        seen.add(full.rstrip("/"))
        try: parts.append("\n[" + (label.strip() or q.path) + "]\n" + read_page(full)[1])
        except Exception: pass
    return {"title": title, "text": "\n".join(parts)[:15000], "pages": len(seen)}

# ---------- media uploads & direct publishing ----------
UP = Path(DB).parent / "uploads"; UP.mkdir(parents=True, exist_ok=True)
MAX_MB = int(os.environ.get("NOMO_MAX_UPLOAD_MB", "500"))
EXT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
       ".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/mp4", ".webm": "video/webm"}
EXT_ATT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif", ".pdf": "application/pdf"}
MEDIA_RE = __import__("re").compile(r"^[0-9a-f]{32}-[A-Za-z0-9._-]{1,80}$")
GRAPH = "https://graph.facebook.com/v21.0"; GRAPHV = "https://graph-video.facebook.com/v21.0"
TG = "https://api.telegram.org"; LI = "https://api.linkedin.com"
def safe_name(n):
    n = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in os.path.basename(n or "file"))
    return (n or "file")[-60:]
class Body:
    """File-like body (optional multipart wrapper) so large videos stream from disk instead of loading into RAM."""
    def __init__(self, path, fields=None, key="source", fname="file", mime="application/octet-stream"):
        self.f = open(path, "rb"); self.size = os.path.getsize(path); self.pos = 0
        if fields is None: self.pre = self.post = b""; self.ctype = mime
        else:
            b = secrets.token_hex(16); self.ctype = "multipart/form-data; boundary=" + b
            self.pre = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items() if v is not None)
            self.pre += f'--{b}\r\nContent-Disposition: form-data; name="{key}"; filename="{fname}"\r\nContent-Type: {mime}\r\n\r\n'.encode()
            self.post = f"\r\n--{b}--\r\n".encode()
        self.total = len(self.pre) + self.size + len(self.post); self.sent = 0
    def read(self, n=-1):
        if n is None or n < 0: n = self.total
        out = b""
        while len(out) < n and self.sent < self.total:
            want = n - len(out)
            if self.sent < len(self.pre): chunk = self.pre[self.sent:self.sent + want]
            elif self.sent < len(self.pre) + self.size: chunk = self.f.read(min(want, 1 << 20))
            else: chunk = self.post[self.sent - len(self.pre) - self.size:][:want]
            if not chunk: break
            out += chunk; self.sent += len(chunk)
        return out
    def close(self): self.f.close()
def call(url, body=None, headers=None, method=None, timeout=900):
    """One official-API call; raises RuntimeError with the platform's own error message."""
    h = dict(headers or {}); data = body
    if isinstance(body, (dict, list)): data = json.dumps(body).encode(); h.setdefault("Content-Type", "application/json")
    elif isinstance(body, Body): h["Content-Type"] = body.ctype if "Content-Type" not in h else h["Content-Type"]
    if data is not None and hasattr(data, "total"): h["Content-Length"] = str(data.total)
    req = urllib.request.Request(url, data=data, headers=h, method=method or ("POST" if data is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: code, raw = r.status, r.read()
    except urllib.error.HTTPError as e: code, raw = e.code, e.read()
    except Exception as e: raise RuntimeError("Network error: " + str(e))
    finally:
        if isinstance(body, Body): body.close()
    try: j = json.loads(raw or b"{}")
    except Exception: j = {"text": raw.decode("utf8", "ignore")[:300]}
    er = j.get("error") if isinstance(j, dict) else None
    if code >= 400 or (isinstance(j, dict) and j.get("ok") is False) or er:
        msg = (er.get("message") if isinstance(er, dict) else er) or (j.get("description") if isinstance(j, dict) else None) or (j.get("message") if isinstance(j, dict) else None) or (j.get("text") if isinstance(j, dict) else None) or f"HTTP {code}"
        raise RuntimeError(str(msg)[:400])
    return j
def public_base(origin):
    """Meta must download Instagram media from a public HTTPS URL. PUBLIC_URL env wins, else the address you opened the app on (if public)."""
    b = os.environ.get("PUBLIC_URL", "").rstrip("/") or (origin or "").rstrip("/")
    u = urlparse(b)
    if u.scheme != "https" or not u.hostname or u.hostname == "localhost": return ""
    try:
        ip = ipaddress.ip_address(u.hostname)
        if ip.is_private or ip.is_loopback: return ""
    except ValueError: pass
    return b
def publish_media(p, c, text, m, origin):
    cr = c.get("creds") or {}; fp = UP / m["file"]
    if not MEDIA_RE.match(m.get("file", "")) or not fp.is_file(): raise RuntimeError("Uploaded file not found on the server. Upload it again.")
    kind, mime, fname = m["kind"], EXT.get(fp.suffix.lower(), "application/octet-stream"), fp.name.split("-", 1)[1]
    tok = cr.get("token")
    if p == "facebook":
        if kind == "image": return call(f"{GRAPH}/{cr['page_id']}/photos", Body(fp, {"caption": text, "access_token": tok}, "source", fname, mime))
        return call(f"{GRAPHV}/{cr['page_id']}/videos", Body(fp, {"description": text, "access_token": tok}, "source", fname, mime))
    if p == "instagram":
        ig = cr["ig_id"]; base = public_base(origin); pub = f"{base}/media/{fp.name}" if base else ""
        if kind == "image":
            if not pub: raise RuntimeError("Instagram photos must be downloaded by Meta from a public HTTPS address. Open NOMO AUTO on your domain (HTTPS) or set PUBLIC_URL=https://your-domain, then publish again.")
            k = call(f"{GRAPH}/{ig}/media?access_token={tok}", {"image_url": pub, "caption": text})
        elif pub: k = call(f"{GRAPH}/{ig}/media?access_token={tok}", {"media_type": "REELS", "video_url": pub, "caption": text})
        else:  # no public address: Meta's resumable upload takes the video straight from this server
            k = call(f"{GRAPH}/{ig}/media?access_token={tok}", {"media_type": "REELS", "upload_type": "resumable", "caption": text})
            b = Body(fp, None, mime="application/octet-stream")
            call(k.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{k['id']}", b, {"Authorization": "OAuth " + tok, "offset": "0", "file_size": str(b.size)})
        for _ in range(90):  # wait until Instagram finished processing the media
            st = call(f"{GRAPH}/{k['id']}?fields=status_code,status&access_token={tok}")
            if st.get("status_code") == "FINISHED": break
            if st.get("status_code") in ("ERROR", "EXPIRED"): raise RuntimeError("Instagram could not process this file: " + str(st.get("status") or st.get("status_code")))
            time.sleep(4)
        else: raise RuntimeError("Instagram is still processing the file. Try again in a few minutes.")
        return call(f"{GRAPH}/{ig}/media_publish?access_token={tok}", {"creation_id": k["id"]})
    if p == "telegram":
        if not cr.get("chat_id"): raise RuntimeError("Add a Channel/Chat ID in the Telegram connection")
        key, meth = ("photo", "sendPhoto") if kind == "image" else ("video", "sendVideo")
        return call(f"{TG}/bot{cr['bot_token']}/{meth}", Body(fp, {"chat_id": cr["chat_id"], "caption": text}, key, fname, mime))
    if p == "linkedin":
        sub = (c.get("extra") or {}).get("sub")
        author = "urn:li:organization:" + cr["org_id"] if cr.get("org_id") else "urn:li:person:" + str(sub or "")
        hd = {"Authorization": "Bearer " + tok, "X-Restli-Protocol-Version": "2.0.0"}
        rec = "urn:li:digitalmediaRecipe:feedshare-" + ("image" if kind == "image" else "video")
        reg = call(f"{LI}/v2/assets?action=registerUpload", {"registerUploadRequest": {"recipes": [rec], "owner": author, "serviceRelationships": [{"relationshipType": "OWNER", "identifier": "urn:li:userGeneratedContent"}]}}, hd)
        v = reg["value"]; url = v["uploadMechanism"]["com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"]["uploadUrl"]
        if not (urlparse(url).hostname or "").endswith("linkedin.com"): raise RuntimeError("Unexpected LinkedIn upload address")
        call(url, Body(fp, None, mime="application/octet-stream"), {"Authorization": "Bearer " + tok}, "PUT")
        cat = "IMAGE" if kind == "image" else "VIDEO"
        return call(f"{LI}/v2/ugcPosts", {"author": author, "lifecycleState": "PUBLISHED", "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
            "specificContent": {"com.linkedin.ugc.ShareContent": {"shareCommentary": {"text": text}, "shareMediaCategory": cat, "media": [{"status": "READY", "media": v["asset"]}]}}}, hd)
    raise RuntimeError(p.capitalize() + " publishing with files is not available")
def pdf_text(data):
    """Best-effort pure-Python PDF text extraction (text PDFs; scanned/image PDFs need OCR)."""
    import zlib
    objs = {}
    for m in re.finditer(rb"(\d+)\s+\d+\s+obj(.*?)endobj", data, re.S): objs[int(m.group(1))] = m.group(2)
    def stream(b):
        m = re.search(rb"stream\r?\n(.*?)\r?\n?endstream", b, re.S)
        if not m: return None
        raw, head = m.group(1), b.split(b"stream", 1)[0]
        if b"ASCII85Decode" in head:
            try:
                r = raw.strip(); r = r[:-2] if r.endswith(b"~>") else r; raw = base64.a85decode(r)
            except Exception: return None
        if b"FlateDecode" in head:
            try: return zlib.decompress(raw)
            except Exception:
                try: return zlib.decompressobj().decompress(raw)
                except Exception: return None
        return raw
    for n, b in list(objs.items()):
        head = b.split(b"stream", 1)[0]
        if b"/ObjStm" in head:
            st = stream(b)
            if not st: continue
            try:
                N = int(re.search(rb"/N\s+(\d+)", head).group(1)); F = int(re.search(rb"/First\s+(\d+)", head).group(1))
                nums = list(map(int, st[:F].split())); pr = [(nums[i], nums[i + 1]) for i in range(0, 2 * N, 2)]
                for k, (on, off) in enumerate(pr): objs[on] = st[F + off:(F + pr[k + 1][1] if k + 1 < len(pr) else len(st))]
            except Exception: pass
    def cmap(st):
        mp = {}
        for blk in re.findall(rb"beginbfchar(.*?)endbfchar", st, re.S):
            for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk): mp[int(a, 16)] = bytes.fromhex(b.decode()).decode("utf-16-be", "ignore")
        for blk in re.findall(rb"beginbfrange(.*?)endbfrange", st, re.S):
            for a, b, c in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
                a, b, c = int(a, 16), int(b, 16), int(c, 16)
                for i in range(a, min(b, a + 70000) + 1): mp[i] = chr(c + i - a)
        return mp
    cm = {}
    for n, b in objs.items():
        m = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", b.split(b"stream", 1)[0])
        if m and int(m.group(1)) in objs:
            st = stream(objs[int(m.group(1))])
            if st: cm[n] = cmap(st)
    fonts = {}
    def addf(t):
        for nm, num in re.findall(rb"/([^\s/<>\[\]()]+)\s+(\d+)\s+0\s+R", t): fonts[nm] = int(num)
    for b in objs.values():
        head = b.split(b"stream", 1)[0]
        for m in re.finditer(rb"/Font\s*<<(.*?)>>", head, re.S): addf(m.group(1))
        for m in re.finditer(rb"/Font\s+(\d+)\s+0\s+R", head): addf(objs.get(int(m.group(1)), b"").split(b"stream", 1)[0])
    order = []
    def kids(n, seen=()):
        b = objs.get(n, b"")
        if n in seen: return
        if re.search(rb"/Type\s*/Page\b", b): order.append(n); return
        m = re.search(rb"/Kids\s*\[(.*?)\]", b, re.S)
        for k in re.findall(rb"(\d+)\s+0\s+R", m.group(1)) if m else []: kids(int(k), seen + (n,))
    for n, b in objs.items():
        if re.search(rb"/Type\s*/Pages\b", b) and not re.search(rb"/Parent", b): kids(n); break
    if not order: order = [n for n, b in sorted(objs.items()) if re.search(rb"/Type\s*/Page\b", b)]
    tok = re.compile(rb"\[(?:\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>|[^\]\(<])*\]|\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>|/[^\s/<>\[\]()]+|-?\d*\.?\d+|[A-Za-z'\"*]+", re.S)
    def dec(s, f):
        if s[:1] == b"<": b = bytes.fromhex(re.sub(rb"[^0-9A-Fa-f]", b"", s[1:-1]).decode() + ("0" if len(re.sub(rb"[^0-9A-Fa-f]", b"", s)) % 2 else ""))
        else:
            b = re.sub(rb"\\(\d{1,3}|.)", lambda m: bytes([int(m.group(1), 8) & 255]) if m.group(1).isdigit() else {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(m.group(1), m.group(1)), s[1:-1], flags=re.S)
        mp = cm.get(f)
        if mp:
            w = 2 if max(mp) > 255 else 1
            return "".join(mp.get(int.from_bytes(b[i:i + w], "big"), "") for i in range(0, len(b), w))
        return b.decode("cp1252", "ignore")
    out = []
    for pn in order:
        body = objs.get(pn, b""); refs = []
        m = re.search(rb"/Contents\s*(\[(.*?)\]|(\d+)\s+0\s+R)", body, re.S)
        if m: refs = [int(x) for x in re.findall(rb"(\d+)\s+0\s+R", m.group(0))]
        cs = b"\n".join(filter(None, (stream(objs[r]) if r in objs else None for r in refs)))
        cur, ops, line, ly = None, [], [], None
        for t in tok.findall(cs):
            if t[:1] in b"(<[/" or re.fullmatch(rb"-?\d*\.?\d+", t): ops.append(t); continue
            if t == b"Tf" and len(ops) >= 2: cur = fonts.get(ops[-2][1:])
            elif t == b"Tj" and ops: line.append(dec(ops[-1], cur))
            elif t in (b"'", b'"') and ops: line.append("\n" + dec(ops[-1], cur))
            elif t == b"TJ" and ops:
                for p in re.findall(rb"\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>|-?\d*\.?\d+", ops[-1][1:-1], re.S):
                    if p[:1] in b"(<": line.append(dec(p, cur))
                    elif float(p) < -180: line.append(" ")
            elif t == b"Tm" and len(ops) >= 6:
                y = float(ops[-1]); line.append("\n" if ly is None or abs(y - ly) > 2 else ""); ly = y
            elif t in (b"TD", b"Td") and len(ops) >= 2: line.append("\n" if abs(float(ops[-1])) > .5 else " ")
            elif t == b"T*": line.append("\n")
            ops = []
        out.append("".join(line))
    txt = "\n\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", txt)).strip()[:80000]

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj, ct="application/json"):
        b = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", len(b)); self.end_headers(); self.wfile.write(b)
    def raw(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))
    def authed(self, path):
        pw = os.environ.get("NOMO_PASSWORD")
        if not pw or path.startswith("/api/webhook") or path.startswith("/api/data-deletion") or path.startswith("/media/"): return True
        a = self.headers.get("Authorization", "")
        return a.startswith("Basic ") and base64.b64decode(a[6:]).decode().split(":", 1)[-1] == pw
    def media(self, name, head=False):
        f = UP / name
        if not MEDIA_RE.match(name) or not f.is_file(): return self.send(404, {"error": "not found"})
        size = f.stat().st_size; a, b = 0, size - 1; code = 200; rg = self.headers.get("Range", "")
        if rg.startswith("bytes="):
            try:
                x, y = rg[6:].split(",")[0].split("-"); a = int(x) if x else max(0, size - int(y)); b = int(y) if x and y else size - 1; b = min(b, size - 1); code = 206
                if a > b: raise ValueError
            except ValueError: self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers(); return
        self.send_response(code); self.send_header("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", b - a + 1); self.send_header("Cache-Control", "public, max-age=86400")
        if code == 206: self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.end_headers()
        if head: return
        with open(f, "rb") as fh:
            fh.seek(a); left = b - a + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk: break
                try: self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError): break
                left -= len(chunk)
    def route(self, m):
        u = urlparse(self.path); p = u.path
        if not self.authed(p):
            self.send_response(401); self.send_header("WWW-Authenticate", 'Basic realm="NOMO AUTO"'); self.end_headers(); return
        try:
            if p == "/api/data-deletion":  # Meta "Data Deletion Request" callback (signed_request verified with your app secret)
                if m == "GET": return self.send(200, ("Deletion request %s: completed." % parse_qs(u.query).get("code", ["?"])[0]).encode(), "text/plain")
                try:
                    sr = parse_qs(self.raw().decode()).get("signed_request", [""])[0]; sig, payload = sr.split(".", 1)
                    sec = S("meta_app_secret")
                    if not sec: return self.send(400, {"error": "Meta app secret not set in NOMO AUTO"})
                    exp = base64.urlsafe_b64encode(hmac.new(sec.encode(), payload.encode(), hashlib.sha256).digest()).decode().rstrip("=")
                    if not hmac.compare_digest(exp, sig): return self.send(403, {"error": "bad signature"})
                    uid = str(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("user_id"))
                    for r in rows("messages"):
                        if uid in (str(r.get("from")), str((r.get("ref") or {}).get("to"))):
                            with lock, db() as c: c.execute("delete from items where id=?", (r["id"],))
                    code = secrets.token_hex(6)
                    return self.send(200, {"url": "https://%s/api/data-deletion?code=%s" % (self.headers.get("Host", "localhost"), code), "confirmation_code": code})
                except Exception as e: return self.send(400, {"error": str(e)})
            if p == "/api/ping": return self.send(200, {"ok": True, "server": True, "webhook_verify": S("wh_verify"), "max_upload_mb": MAX_MB, "public_url": os.environ.get("PUBLIC_URL", "").rstrip("/"), "version": "1"})
            if p.startswith("/media/") and m in ("GET", "HEAD"): return self.media(p[7:], m == "HEAD")
            if p == "/api/upload" and m == "DELETE":
                fn = (parse_qs(u.query).get("file") or [""])[0]
                if MEDIA_RE.match(fn): (UP / fn).unlink(missing_ok=True)
                return self.send(200, {"ok": True})
            if p == "/api/upload" and m == "POST":
                qs = parse_qs(u.query); name = safe_name((qs.get("name") or ["file"])[0]); ext = os.path.splitext(name)[1].lower()
                att = (qs.get("purpose") or [""])[0] == "attach"; allow = EXT_ATT if att else EXT
                if ext not in allow: return self.send(400, {"error": "Unsupported file type. Use JPG, PNG, WEBP, GIF or PDF." if att else "Unsupported file type. Use JPG, PNG, WEBP, GIF, MP4, MOV or WEBM."})
                n = int(self.headers.get("Content-Length", 0))
                if n <= 0: return self.send(400, {"error": "Empty file"})
                lim = min(MAX_MB, 25) if att else MAX_MB
                if n > lim * 1048576: self.close_connection = True; return self.send(413, {"error": f"File too large (limit {lim} MB)"})
                fn = secrets.token_hex(16) + "-" + name; left = n
                with open(UP / fn, "wb") as f:
                    while left > 0:
                        b = self.rfile.read(min(1 << 20, left))
                        if not b: break
                        f.write(b); left -= len(b)
                if left: (UP / fn).unlink(missing_ok=True); return self.send(400, {"error": "Upload interrupted"})
                mime = allow[ext]; return self.send(200, {"file": fn, "url": "/media/" + fn, "name": name, "size": n, "mime": mime, "kind": "image" if mime.startswith("image") else "pdf" if mime == "application/pdf" else "video"})
            if p == "/api/publish" and m == "POST":
                q = json.loads(self.raw()); c = next((x for x in rows("integrations") if x.get("prov") == q.get("platform") and x.get("status") == "connected" and not x.get("demo")), None)
                if not c: return self.send(200, {"ok": False, "error": "Connect " + str(q.get("platform")) + " in Integrations first"})
                try: publish_media(q["platform"], c, q.get("text", ""), q["media"], q.get("origin", "")); return self.send(200, {"ok": True})
                except Exception as e: return self.send(200, {"ok": False, "error": str(e)})
            if p.startswith("/api/webhook"):
                if m == "GET":
                    q = parse_qs(u.query)
                    if q.get("hub.verify_token", [""])[0] == S("wh_verify"): return self.send(200, q.get("hub.challenge", [""])[0].encode(), "text/plain")
                    return self.send(403, {"error": "bad verify token"})
                body = self.raw(); sec = S("meta_app_secret")
                if sec:
                    sig = self.headers.get("X-Hub-Signature-256", "")
                    if not hmac.compare_digest(sig, "sha256=" + hmac.new(sec.encode(), body, hashlib.sha256).hexdigest()): return self.send(403, {"error": "bad signature"})
                return self.send(200, {"stored": webhook(json.loads(body or b"{}"))})
            if p.startswith("/api/"):
                parts = p[5:].strip("/").split("/"); k = parts[0]
                if k == "proxy" and m == "POST": return self.send(200, proxy(json.loads(self.raw())))
                if k == "pdf" and m == "POST":
                    try:
                        t = pdf_text(base64.b64decode(json.loads(self.raw())["data"]))
                        return self.send(200, {"ok": len(t) > 20, "text": t, "error": "" if len(t) > 20 else "No readable text found — this PDF may be scanned (images) or use unsupported fonts. Paste the text instead."})
                    except Exception as e: return self.send(200, {"ok": False, "error": "Could not read this PDF: " + str(e)})
                if k == "site" and m == "POST":
                    try: return self.send(200, {"ok": True, **fetch_site(json.loads(self.raw()).get("url", ""))})
                    except Exception as e: return self.send(200, {"ok": False, "error": str(e)})
                if k == "smtp" and m == "POST":
                    c = json.loads(self.raw())
                    try:
                        s = smtplib.SMTP_SSL(c["host"], int(c["port"]), timeout=20) if int(c["port"]) == 465 else smtplib.SMTP(c["host"], int(c["port"]), timeout=20)
                        if int(c["port"]) != 465: s.starttls(context=ssl.create_default_context())
                        s.login(c["user"], c["pass"]); s.quit(); return self.send(200, {"ok": True})
                    except Exception as e: return self.send(200, {"ok": False, "error": str(e)})
                if k == "settings":
                    if m == "POST":
                        for a, b in json.loads(self.raw()).items(): setS(a, b)
                    with db() as c: return self.send(200, {r["k"]: r["v"] for r in c.execute("select * from settings")})
                if k == "export": return self.send(200, {x: rows(x) for x in KINDS})
                if k in KINDS:
                    if m == "GET": return self.send(200, rows(k))
                    if m == "POST": return self.send(200, {"id": add(k, json.loads(self.raw()))})
                    if m == "DELETE":
                        if k == "posts" and len(parts) > 1:
                            for x in rows("posts"):
                                fn = (x.get("media") or {}).get("file", "")
                                if str(x["id"]) == parts[1] and MEDIA_RE.match(fn): (UP / fn).unlink(missing_ok=True)
                        with lock, db() as c:
                            if len(parts) > 1: c.execute("delete from items where id=? and kind=?", (parts[1], k))
                            else: c.execute("delete from items where kind=?", (k,))
                        return self.send(200, {"ok": True})
                    if m == "PUT":
                        with lock, db() as c:
                            old = json.loads(c.execute("select data from items where id=?", (parts[1],)).fetchone()["data"]); old.update(json.loads(self.raw()))
                            c.execute("update items set data=? where id=?", (json.dumps(old), parts[1]))
                        return self.send(200, {"ok": True})
                return self.send(404, {"error": "not found"})
            f = ROOT / "static" / ("index.html" if p == "/" else p.lstrip("/")); st = (ROOT / "static").resolve()
            if st not in f.resolve().parents and f.resolve() != st: return self.send(403, {})
            if f.is_file(): return self.send(200, f.read_bytes(), mimetypes.guess_type(str(f))[0] or "application/octet-stream")
            self.send(404, {"error": "not found"})
        except Exception as e: self.send(500, {"error": str(e)})
    do_GET = lambda s: s.route("GET"); do_HEAD = lambda s: s.route("HEAD"); do_POST = lambda s: s.route("POST"); do_PUT = lambda s: s.route("PUT"); do_DELETE = lambda s: s.route("DELETE")
if __name__ == "__main__":
    print(f"NOMO AUTO running -> http://{HOST}:{PORT}  |  Powered by Softwo, A Fixmejo Company")
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
