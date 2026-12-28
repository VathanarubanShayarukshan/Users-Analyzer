"""Users Analyzer — analytics server (tracking API + dashboard + dataset export)."""
import csv
import io
import ipaddress
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import requests
from flask import Flask, abort, g, jsonify, redirect, render_template, request, Response

from analyzer import build_snippet, find_cf_console_url

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "analyzer.db"

app = Flask(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS apps (
    app_id     TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    app_id        TEXT NOT NULL,
    cookie_id     TEXT NOT NULL,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    country       TEXT NOT NULL DEFAULT 'Unknown',
    total_seconds REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (app_id, cookie_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    app_id     TEXT NOT NULL,
    sid        TEXT NOT NULL,
    cookie_id  TEXT NOT NULL,
    country    TEXT NOT NULL DEFAULT 'Unknown',
    seconds    REAL NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    last_seen  TEXT NOT NULL,
    page       TEXT NOT NULL DEFAULT '',
    referrer   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (app_id, sid)
);
"""


def init_db():
    DATA_DIR.mkdir(exist_ok=True)
    with sqlite3.connect(DB_PATH) as db:
        db.executescript(SCHEMA)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


_geo_cache = {}


def client_ip():
    ip = request.headers.get("Cf-Connecting-Ip", "").strip()
    if not ip:
        ip = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return ip or request.remote_addr or ""


def get_country(ip):
    try:
        if ipaddress.ip_address(ip).is_private:
            return "Local"
    except ValueError:
        return "Unknown"
    if ip in _geo_cache:
        return _geo_cache[ip]
    country = "Unknown"
    try:
        r = requests.get(
            "http://ip-api.com/json/" + ip,
            params={"fields": "status,country"},
            timeout=3,
        )
        data = r.json()
        if data.get("status") == "success" and data.get("country"):
            country = data["country"]
    except requests.RequestException:
        pass
    _geo_cache[ip] = country
    return country


def fmt_dur(seconds):
    seconds = int(round(seconds or 0))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


app.jinja_env.filters["dur"] = fmt_dur


@app.after_request
def cors(resp):
    if request.path.startswith("/api/"):
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


@app.route("/api/track", methods=["POST", "OPTIONS"])
def track():
    if request.method == "OPTIONS":
        return Response(status=204)
    data = request.get_json(force=True, silent=True) or {}
    app_id = str(data.get("app", "")).strip()[:80]
    uid = str(data.get("uid", "")).strip()[:80]
    sid = str(data.get("sid", "")).strip()[:80]
    if not app_id or not uid or not sid:
        return jsonify(ok=False, error="app, uid, sid required"), 400
    try:
        seconds = max(0.0, min(float(data.get("seconds", 0)), 3600.0))
    except (TypeError, ValueError):
        seconds = 0.0
    name = str(data.get("name", "")).strip()[:120] or app_id
    page = str(data.get("page", ""))[:500]
    ref = str(data.get("ref", ""))[:500]
    country = get_country(client_ip())
    ts = now()
    db = get_db()
    db.execute(
        "INSERT OR IGNORE INTO apps (app_id, name, created_at) VALUES (?, ?, ?)",
        (app_id, name, ts),
    )
    db.execute(
        """INSERT INTO users (app_id, cookie_id, first_seen, last_seen, country, total_seconds)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT (app_id, cookie_id) DO UPDATE SET
             last_seen = excluded.last_seen,
             country = excluded.country,
             total_seconds = users.total_seconds + excluded.total_seconds""",
        (app_id, uid, ts, ts, country, seconds),
    )
    db.execute(
        """INSERT INTO sessions (app_id, sid, cookie_id, country, seconds, started_at, last_seen, page, referrer)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT (app_id, sid) DO UPDATE SET
             seconds = sessions.seconds + excluded.seconds,
             last_seen = excluded.last_seen,
             country = excluded.country""",
        (app_id, sid, uid, country, seconds, ts, ts, page, ref),
    )
    db.commit()
    return jsonify(ok=True)


@app.route("/healthz")
def healthz():
    return jsonify(ok=True, time=now())


def public_server_url():
    return find_cf_console_url() or request.host_url.rstrip("/")


def make_snippet(name):
    server = public_server_url()
    app_id, snippet = build_snippet(name, server)
    out_dir = BASE_DIR / "snippets"
    out_dir.mkdir(exist_ok=True)
    (out_dir / (app_id + ".html")).write_text(snippet, encoding="utf-8")
    db = get_db()
    db.execute(
        "INSERT OR IGNORE INTO apps (app_id, name, created_at) VALUES (?, ?, ?)",
        (app_id, name, now()),
    )
    db.commit()
    return app_id, snippet, server


@app.route("/create", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()[:120]
        if not name:
            return render_template(
                "create.html", server=public_server_url(), error="App name is required."
            ), 400
        app_id, snippet, server = make_snippet(name)
        return render_template(
            "create.html", server=server, name=name, app_id=app_id, snippet=snippet
        )
    return render_template("create.html", server=public_server_url())


@app.route("/app/<app_id>/code")
def app_code(app_id):
    db = get_db()
    a = db.execute("SELECT * FROM apps WHERE app_id = ?", (app_id,)).fetchone()
    if a is None:
        abort(404)
    _, snippet, server = make_snippet(a["name"])
    return render_template("code.html", a=a, snippet=snippet, server=server)


@app.route("/app/<app_id>/delete", methods=["POST"])
def app_delete(app_id):
    db = get_db()
    if db.execute("SELECT 1 FROM apps WHERE app_id = ?", (app_id,)).fetchone() is None:
        abort(404)
    for t in ("sessions", "users", "apps"):
        db.execute(f"DELETE FROM {t} WHERE app_id = ?", (app_id,))
    db.commit()
    return redirect("/")


@app.route("/")
def index():
    db = get_db()
    apps = db.execute(
        """SELECT a.app_id, a.name, a.created_at,
             (SELECT COUNT(*) FROM users u WHERE u.app_id = a.app_id) AS users,
             (SELECT COUNT(*) FROM sessions s WHERE s.app_id = a.app_id) AS sessions,
             (SELECT COALESCE(SUM(seconds), 0) FROM sessions s WHERE s.app_id = a.app_id) AS total_seconds,
             (SELECT MAX(last_seen) FROM sessions s WHERE s.app_id = a.app_id) AS last_active
           FROM apps a ORDER BY a.created_at DESC"""
    ).fetchall()
    total_users = db.execute("SELECT COUNT(DISTINCT cookie_id) AS c FROM users").fetchone()["c"]
    total_apps = db.execute("SELECT COUNT(*) AS c FROM apps").fetchone()["c"]
    return render_template(
        "dashboard.html",
        apps=apps,
        default_server=public_server_url(),
        total_users=total_users,
        total_apps=total_apps,
    )


@app.route("/app/<app_id>")
def app_detail(app_id):
    db = get_db()
    a = db.execute("SELECT * FROM apps WHERE app_id = ?", (app_id,)).fetchone()
    if a is None:
        abort(404)
    stats = db.execute(
        "SELECT COUNT(*) AS sessions, COALESCE(SUM(seconds), 0) AS total FROM sessions WHERE app_id = ?",
        (app_id,),
    ).fetchone()
    users_count = db.execute(
        "SELECT COUNT(*) AS c FROM users WHERE app_id = ?", (app_id,)
    ).fetchone()["c"]
    countries = [
        dict(r)
        for r in db.execute(
            "SELECT country, COUNT(*) AS c FROM users WHERE app_id = ? GROUP BY country ORDER BY c DESC",
            (app_id,),
        )
    ]
    daily = [
        dict(r)
        for r in db.execute(
            "SELECT substr(started_at, 1, 10) AS d, COUNT(*) AS c FROM sessions WHERE app_id = ? GROUP BY d ORDER BY d DESC LIMIT 14",
            (app_id,),
        )
    ][::-1]
    pages = db.execute(
        "SELECT page, COUNT(*) AS c FROM sessions WHERE app_id = ? AND page != '' GROUP BY page ORDER BY c DESC LIMIT 10",
        (app_id,),
    ).fetchall()
    recent_users = db.execute(
        "SELECT * FROM users WHERE app_id = ? ORDER BY last_seen DESC LIMIT 50", (app_id,)
    ).fetchall()
    recent_sessions = db.execute(
        "SELECT * FROM sessions WHERE app_id = ? ORDER BY last_seen DESC LIMIT 100", (app_id,)
    ).fetchall()
    avg = stats["total"] / stats["sessions"] if stats["sessions"] else 0
    return render_template(
        "app.html",
        a=a,
        users_count=users_count,
        sessions_count=stats["sessions"],
        total_seconds=stats["total"],
        avg_seconds=avg,
        countries=countries,
        daily=daily,
        pages=pages,
        recent_users=recent_users,
        recent_sessions=recent_sessions,
    )


@app.route("/export/<app_id>/<kind>.<fmt>")
def export(app_id, kind, fmt):
    if kind not in ("sessions", "users") or fmt not in ("csv", "json"):
        abort(404)
    db = get_db()
    if db.execute("SELECT 1 FROM apps WHERE app_id = ?", (app_id,)).fetchone() is None:
        abort(404)
    order = "started_at DESC" if kind == "sessions" else "first_seen DESC"
    cur = db.execute(f"SELECT * FROM {kind} WHERE app_id = ? ORDER BY {order}", (app_id,))
    cols = [d[0] for d in cur.description]
    rows = [dict(r) for r in cur.fetchall()]
    filename = f"{app_id}-{kind}"
    if fmt == "json":
        body = json.dumps(
            {"app_id": app_id, "kind": kind, "exported_at": now(), "count": len(rows), "rows": rows},
            ensure_ascii=False,
            indent=2,
        )
        return Response(
            body,
            mimetype="application/json",
            headers={"Content-Disposition": f'attachment; filename="{filename}.json"'},
        )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(cols)
    for r in rows:
        writer.writerow(r.values())
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
    )


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
