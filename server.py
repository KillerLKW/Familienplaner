"""Gemeinsamer Tagesplan für das Heimnetz. Start: python3 server.py"""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from uuid import UUID
from bring_sync import BringService, BringError, load_config


ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/storage.js": ("storage.js", "text/javascript"),
    "/planning.js": ("planning.js", "text/javascript"),
    "/shopping.js": ("shopping.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
    "/favicon.ico": ("favicon.ico", "image/x-icon"),
    "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS member (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS task (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    owner INTEGER REFERENCES member(id),
    created TEXT NOT NULL,
    finished TEXT,
    revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS routine (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    first_due TEXT NOT NULL,
    owners TEXT NOT NULL
);
"""


def initialize(db):
    """Add scheduling fields without changing existing tasks or profiles."""
    db.executescript(SCHEMA)
    columns = {row[1] for row in db.execute("PRAGMA table_info(task)")}
    for column in ("due", "routine_id"):
        if column not in columns:
            db.execute(f"ALTER TABLE task ADD COLUMN {column} TEXT")
    db.commit()


def iso_day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("Ungültiges Datum")
    return date.fromisoformat(value)


def sync_routines(db, today, through):
    for routine in db.execute("SELECT id,title,first_due,owners FROM routine").fetchall():
        routine_id, title, first_due, owners_json = routine
        owners = json.loads(owners_json)
        due = iso_day(first_due)
        end = max(due, through)
        index = 0
        while due <= end:
            day = due.isoformat()
            owner = owners[index % len(owners)] if owners else None
            db.execute(
                "INSERT OR IGNORE INTO task(id,title,owner,created,due,routine_id) VALUES (?,?,?,?,?,?)",
                (routine_id + "@" + day, title, owner, today.isoformat(), day, routine_id),
            )
            due += timedelta(days=7)
            index += 1


def label(value, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError(f"Bitte zwischen 1 und {limit} Zeichen eingeben.")
    return value.strip()


class Planner(BaseHTTPRequestHandler):
    def reply(self, status, payload, mime="application/json"):
        if mime == "application/json":
            payload = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        text_mime = mime.startswith("text/") or mime in ("application/json", "application/manifest+json", "image/svg+xml")
        self.send_header("Content-Type", mime + ("; charset=utf-8" if text_mime else ""))
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def connect(self):
        db = sqlite3.connect(self.server.database)
        db.execute("PRAGMA foreign_keys = ON")
        db.row_factory = sqlite3.Row
        return db

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, mime = ASSETS[path]
            return self.reply(200, (ROOT / "web" / name).read_bytes(), mime)
        if path == "/api/shopping":
            force = parse_qs(urlsplit(self.path).query).get("refresh") == ["1"]
            return self.reply(200, self.server.shopping.snapshot(force=force))
        if path != "/api/day":
            return self.reply(404, {"error": "Seite nicht gefunden."})
        today = date.today()
        try:
            week = parse_qs(urlsplit(self.path).query).get("week", [None])[0]
            start = iso_day(week) if week else today - timedelta(days=today.weekday())
            with closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                sync_routines(db, today, max(today + timedelta(days=7), start + timedelta(days=6)))
                members = db.execute("SELECT id, name FROM member ORDER BY name").fetchall()
                tasks = db.execute("SELECT * FROM task ORDER BY rowid").fetchall()
                routines = [dict(row) for row in db.execute("SELECT * FROM routine")]
                for routine in routines:
                    routine["owners"] = json.loads(routine["owners"])
        except (ValueError, OverflowError):
            return self.reply(400, {"error": "Bitte ein gültiges Datum auswählen."})
        except sqlite3.OperationalError:
            return self.reply(503, {"error": "Der Plan konnte gerade nicht geladen werden."})
        self.reply(200, {"date": today.isoformat(), "members": list(map(dict, members)),
                         "tasks": list(map(dict, tasks)), "routines": routines})

    def do_POST(self):
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "JSON erforderlich."})
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            return self.reply(403, {"error": "Ungültiger Ursprung."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("Ungültige Anfragegröße.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Ungültige Anfrage.")
            if self.path == "/api/shopping/change":
                status, result = self.server.shopping.change(body)
                return self.reply(status, result)
            with closing(self.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                status, result = self.change(db, body)
        except (ValueError, KeyError, TypeError, OverflowError):
            return self.reply(400, {"error": "Bitte die Eingaben prüfen."})
        except sqlite3.IntegrityError:
            return self.reply(400, {"error": "Bitte eine vorhandene Person auswählen."})
        except sqlite3.OperationalError:
            return self.reply(503, {"error": "Speichern gerade nicht möglich. Bitte erneut versuchen."})
        self.reply(status, result)

    def change(self, db, body):
        if self.path == "/api/members":
            name = label(body["name"], 40)
            db.execute("INSERT OR IGNORE INTO member(name) VALUES (?)", (name,))
            member = db.execute("SELECT id FROM member WHERE name = ?", (name,)).fetchone()
            return 200, dict(member)
        if self.path not in ("/api/tasks", "/api/tasks/change"):
            return 404, {"error": "Unbekannte Aktion."}
        task_id = body["id"]
        if not isinstance(task_id, str) or len(task_id) > 80:
            raise ValueError("Ungültige Aufgabe")
        today = date.today().isoformat()
        if self.path == "/api/tasks":
            task_id = str(UUID(task_id))
            title = label(body["title"], 140)
            owner = body.get("owner")
            if owner is not None and (type(owner) is not int or not db.execute("SELECT 1 FROM member WHERE id=?", (owner,)).fetchone()):
                raise ValueError("Ungültige Person")
            due = body.get("due") or None
            if due is not None:
                iso_day(due)
            if body.get("repeat", "none") not in ("none", "weekly"):
                raise ValueError("Ungültige Wiederholung")
            if body.get("repeat") == "weekly":
                if due is None:
                    raise ValueError("Fälligkeit fehlt")
                owners = body.get("owners", [] if owner is None else [owner])
                member_ids = {row[0] for row in db.execute("SELECT id FROM member")}
                if (not isinstance(owners, list) or not all(type(item) is int for item in owners)
                        or len(set(owners)) != len(owners) or not set(owners) <= member_ids
                        or (owners[0] if owners else None) != owner):
                    raise ValueError("Ungültige Rotation")
                db.execute("INSERT OR IGNORE INTO routine(id,title,first_due,owners) VALUES (?,?,?,?)",
                           (task_id, title, due, json.dumps(owners)))
                sync_routines(db, date.today(), date.today() + timedelta(days=7))
            else:
                db.execute(
                    "INSERT INTO task(id,title,owner,created,due) VALUES (?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                    (task_id, title, owner, today, due),
                )
            return 200, {"id": task_id}
        action = body["action"]
        if action == "claim":
            if type(body.get("owner")) is not int:
                raise ValueError("Person fehlt")
            update = "UPDATE task SET owner=?, revision=revision+1 WHERE id=? AND revision=? AND owner IS NULL AND finished IS NULL"
            value = body["owner"]
        elif action in ("complete", "reopen"):
            update = "UPDATE task SET finished=?, revision=revision+1 WHERE id=? AND revision=?"
            value = today if action == "complete" else None
        else:
            raise ValueError("Unbekannte Aktion")
        if db.execute(update, (value, task_id, body["revision"])).rowcount == 0:
            return HTTPStatus.CONFLICT, {"error": "Die Aufgabe wurde inzwischen geändert. Der Plan wird aktualisiert."}
        task = db.execute("SELECT due,routine_id FROM task WHERE id=?", (task_id,)).fetchone()
        if task["routine_id"]:
            sync_routines(db, date.today(), max(date.today() + timedelta(days=7), iso_day(task["due"]) + timedelta(days=7)))
        return 200, {"id": task_id}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8796)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "plan.sqlite3")
    parser.add_argument("--bring-config", type=Path, help="Geschützte Bring!-Konfiguration (nur auf dem Server)")
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db)) as db:
        initialize(db)
    config_path = args.bring_config
    credential_directory = None
    if config_path is None and os.environ.get("CREDENTIALS_DIRECTORY"):
        credential_directory = os.environ["CREDENTIALS_DIRECTORY"]
        config_path = Path(credential_directory) / "bring.json"
    config, setup_error = None, None
    try:
        config = load_config(config_path, credential_directory=credential_directory)
    except BringError as error:
        setup_error = str(error)
    shopping = BringService(args.db, config, setup_error=setup_error)
    try:
        with ThreadingHTTPServer((args.host, args.port), Planner) as server:
            server.database = args.db
            server.shopping = shopping
            print(f"Familienplaner auf http://{args.host}:{server.server_port}", flush=True)
            server.serve_forever()
    finally:
        shopping.close()


if __name__ == "__main__":
    main()
