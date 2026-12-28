#!/usr/bin/env python3
"""Users Analyzer — app tracking snippet generator + analytics server CLI.

Usage:
    python analyzer.py new "My App" --server http://YOUR_VPS_IP:5000
    python analyzer.py serve --host 0.0.0.0 --port 5000
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SNIPPET_TEMPLATE = """<!-- Users Analyzer | App: __APP_NAME__ -->
<script>
(function () {
  "use strict";
  var UA_SERVER = "__SERVER__";
  var UA_APP = "__APP_ID__";
  var UA_NAME = __APP_NAME_JSON__;
  var KEY = "ua_uid";

  function readCookie(name) {
    var m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return m ? decodeURIComponent(m[1]) : null;
  }
  function writeCookie(name, value) {
    document.cookie = name + "=" + encodeURIComponent(value) +
      "; max-age=63072000; path=/; SameSite=Lax";
  }
  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
      var r = (Math.random() * 16) | 0;
      return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
    });
  }

  var uid = readCookie(KEY);
  if (!uid) {
    // Migrate from old app-specific cookie if present
    uid = readCookie("ua_uid_" + UA_APP);
    if (!uid) { try { uid = localStorage.getItem("ua_uid_" + UA_APP); } catch (e) {} }
    if (!uid) { try { uid = localStorage.getItem(KEY); } catch (e) {} }
  }
  if (!uid) uid = uuid();
  writeCookie(KEY, uid);
  try { localStorage.setItem(KEY, uid); } catch (e) {}

  var sid = uuid();
  var pending = 0;
  var last = Date.now();
  var lastActivity = Date.now();

  ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "click"].forEach(function (ev) {
    document.addEventListener(ev, function () { lastActivity = Date.now(); }, { passive: true });
  });

  setInterval(function () {
    var now = Date.now();
    var dt = (now - last) / 1000;
    last = now;
    if (!document.hidden && now - lastActivity < 60000) pending += dt;
  }, 1000);

  function send(mode) {
    if (mode === "beat" && pending <= 0) return;
    var payload = JSON.stringify({
      app: UA_APP, name: UA_NAME, uid: uid, sid: sid,
      seconds: Math.round(pending * 100) / 100,
      page: location.href, ref: document.referrer
    });
    pending = 0;
    var url = UA_SERVER + "/api/track";
    if (mode === "final" && navigator.sendBeacon) {
      navigator.sendBeacon(url, new Blob([payload], { type: "text/plain" }));
    } else {
      fetch(url, { method: "POST", body: payload, keepalive: true }).catch(function () {});
    }
  }

  document.addEventListener("visibilitychange", function () {
    last = Date.now();
    if (document.hidden) send("beat");
  });
  window.addEventListener("pagehide", function () { send("final"); });
  setInterval(function () { send("beat"); }, 15000);
  send("init");
})();
</script>
<!-- /Users Analyzer -->
"""


def slugify(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not slug:
        slug = "app-" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return slug


CF_CONSOLE_NAMES = ("cf console.txt", "cf-analyzer.log")

# Prefer a Cloudflare quick-tunnel URL when present; otherwise take the last
# generic URL in the file (a dedicated "cf console.txt" holds just the live URL).
TRYFLARE_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
URL_RE = re.compile(r"https?://[^\s\"'`<>\\)\];,]+")


def find_cf_console_url():
    env = os.environ.get("CF_CONSOLE_FILE")
    candidates = [Path(env)] if env else []
    for base in (BASE_DIR, Path.home()):
        for name in CF_CONSOLE_NAMES:
            candidates.append(base / name)
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        flare = TRYFLARE_RE.findall(text)
        if flare:
            return flare[-1]
        urls = [u.rstrip(".,;:") for u in URL_RE.findall(text)]
        urls = [u for u in urls if u]
        if urls:
            return urls[-1]
    return None


def build_snippet(name, server):
    app_id = slugify(name)
    snippet = (
        SNIPPET_TEMPLATE
        .replace("__SERVER__", server.rstrip("/"))
        .replace("__APP_ID__", app_id)
        .replace("__APP_NAME_JSON__", json.dumps(name, ensure_ascii=False))
        .replace("__APP_NAME__", name)
    )
    return app_id, snippet


def cmd_new(args):
    name = (args.name or "").strip() or input("App பெயர் என்ன? : ").strip()
    if not name:
        print("App பெயர் தேவை.")
        sys.exit(1)
    server = (args.server or "").strip()
    if not server:
        server = find_cf_console_url() or ""
        if server:
            print(f"cf console.txt-லிருந்து server URL: {server}")
    if not server:
        server = input("Server URL [http://localhost:5000]: ").strip() or "http://localhost:5000"
    server = server.rstrip("/")
    app_id, snippet = build_snippet(name, server)
    out_dir = BASE_DIR / "snippets"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / (app_id + ".html")
    out_file.write_text(snippet, encoding="utf-8")
    print(snippet)
    print("=" * 60)
    print(f"Snippet saved : {out_file}")
    print(f"App ID        : {app_id}")
    print(f"Server        : {server}")
    print("இந்த HTML code-ஐ உங்கள் app-ின் </body> tag-க்கு முன் ஒட்டவும்.")
    print("Server இயங்க: python analyzer.py serve --host 0.0.0.0 --port 5000")


def cmd_serve(args):
    from server import app as flask_app

    print(f"Users Analyzer server : http://{args.host}:{args.port}")
    print(f"Dashboard             : http://localhost:{args.port}/")
    flask_app.run(host=args.host, port=args.port, threaded=True)


def main():
    parser = argparse.ArgumentParser(
        prog="analyzer",
        description="Users Analyzer — app tracking snippet generator + analytics server",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_new = sub.add_parser("new", help="புதிய app-க்கு HTML tracking code உருவாக்க")
    p_new.add_argument("name", nargs="?", help="App பெயர்")
    p_new.add_argument("--server", help="VPS server URL (எ.கா. http://1.2.3.4:5000)")
    p_new.set_defaults(func=cmd_new)

    p_serve = sub.add_parser("serve", help="Analytics server + dashboard இயக்க")
    p_serve.add_argument("--host", default="0.0.0.0")
    p_serve.add_argument("--port", type=int, default=5000)
    p_serve.set_defaults(func=cmd_serve)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
