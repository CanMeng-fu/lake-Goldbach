#!/usr/bin/env python3
"""Portable local-only Agent coordination with SQLite checkpoints."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import secrets
import sqlite3
import time
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".agent-local"
DB = PRIVATE / "coordination.sqlite3"
TTL = 30 * 60
LEVELS = ("UNVERIFIED", "MATHEMATICAL_ONLY", "LOCAL_COMPILE", "OFFICIAL_ACCEPTED", "PUBLISHED")
BLOCKED_PARTS = {
    ".git", ".lake", ".agent-local", "__pycache__", ".venv",
    "node_modules", ".ssh", ".secrets",
}
BLOCKED_SUFFIXES = {
    ".olean", ".ilean", ".pyc", ".ltar", ".exe", ".dll", ".so",
    ".pem", ".key", ".p12", ".pfx",
}


def fail(message: str) -> None:
    raise ValueError(message)


def connect() -> sqlite3.Connection:
    PRIVATE.mkdir(parents=True, exist_ok=True)
    (PRIVATE / "workspaces").mkdir(exist_ok=True)
    (PRIVATE / "results").mkdir(exist_ok=True)
    try:
        PRIVATE.chmod(0o700)
    except OSError:
        pass
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=30000")
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=FULL")
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            scopes TEXT NOT NULL,
            question TEXT NOT NULL,
            qnorm TEXT NOT NULL,
            goal TEXT NOT NULL,
            prior TEXT NOT NULL,
            owner TEXT NOT NULL,
            token_hash TEXT NOT NULL,
            generation INTEGER NOT NULL,
            workspace TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('ACTIVE','PAUSED','DONE')),
            created REAL NOT NULL,
            updated REAL NOT NULL,
            result TEXT
        );
        CREATE TABLE IF NOT EXISTS blobs (
            hash TEXT PRIMARY KEY,
            data BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS checkpoints (
            task TEXT NOT NULL REFERENCES tasks(id),
            seq INTEGER NOT NULL,
            generation INTEGER NOT NULL,
            ts REAL NOT NULL,
            step TEXT NOT NULL,
            finding TEXT NOT NULL,
            next TEXT NOT NULL,
            level TEXT NOT NULL,
            evidence TEXT NOT NULL,
            manifest TEXT NOT NULL,
            PRIMARY KEY(task, seq)
        );
        CREATE TABLE IF NOT EXISTS events (
            task TEXT NOT NULL REFERENCES tasks(id),
            ts REAL NOT NULL,
            generation INTEGER NOT NULL,
            action TEXT NOT NULL,
            detail TEXT NOT NULL
        );
    """)
    return c


def scope_set(values: list[str]) -> list[str]:
    result = sorted(set(x.strip().lower() for x in values if x.strip()))
    if not result:
        fail("At least one --scope is required")
    for x in result:
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)*", x):
            fail("Invalid scope slug: " + x)
    return result


def overlaps(a: list[str], b: list[str]) -> bool:
    return any(x == y or x.startswith(y + "/") or y.startswith(x + "/") for x in a for y in b)


def normalize_question(q: str) -> str:
    return re.sub(r"[\W_]+", "", q.casefold())


def new_workspace(task_id: str, generation: int) -> Path:
    p = PRIVATE / "workspaces" / f"{task_id}-g{generation}"
    p.mkdir(parents=True, exist_ok=False)
    return p


def safe_rel(name: str) -> Path:
    p = PurePosixPath(name.replace("\\", "/"))
    if str(p) == "RESULT.json":
        fail("RESULT.json is reserved for the private result manifest")
    if p.is_absolute() or not p.parts or ".." in p.parts:
        fail("Snapshot paths must be relative and may not contain '..': " + name)
    if any(part in BLOCKED_PARTS for part in p.parts):
        fail("Generated or private path is not allowed in a checkpoint: " + name)
    if any(part in {".env", "credentials.json", "token.json"} or part.startswith(".env.") for part in p.parts):
        fail("Credential-like path is not allowed in a checkpoint: " + name)
    if p.suffix.lower() in BLOCKED_SUFFIXES:
        fail("Generated or secret file type is not allowed in a checkpoint: " + name)
    return Path(*p.parts)


def task_row(c: sqlite3.Connection, task_id: str) -> sqlite3.Row:
    r = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not r:
        fail("Unknown task: " + task_id)
    return r


def last_checkpoint(c: sqlite3.Connection, task_id: str):
    return c.execute(
        "SELECT * FROM checkpoints WHERE task=? ORDER BY seq DESC LIMIT 1",
        (task_id,),
    ).fetchone()


def manifest_for(c: sqlite3.Connection, task_id: str) -> dict[str, str]:
    cp = last_checkpoint(c, task_id)
    return json.loads(cp["manifest"]) if cp else {}


def restore(c: sqlite3.Connection, files: dict[str, str], destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for name, digest in files.items():
        rel = safe_rel(name)
        blob = c.execute("SELECT data FROM blobs WHERE hash=?", (digest,)).fetchone()
        if not blob:
            fail("Missing checkpoint blob: " + digest)
        data = bytes(blob["data"])
        if hashlib.sha256(data).hexdigest() != digest:
            fail("Checkpoint hash mismatch: " + name)
        target = destination / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def own(c: sqlite3.Connection, task_id: str, token: str) -> sqlite3.Row:
    r = task_row(c, task_id)
    if r["status"] != "ACTIVE":
        fail("Task is not ACTIVE; inspect it before writing")
    if not secrets.compare_digest(r["token_hash"], token_digest(token)):
        fail("Invalid or fenced token")
    return r


def event(c: sqlite3.Connection, r: sqlite3.Row, action: str, detail: str) -> None:
    c.execute(
        "INSERT INTO events VALUES(?,?,?,?,?)",
        (r["id"], time.time(), r["generation"], action, detail),
    )


def view(r: sqlite3.Row) -> dict:
    return {
        "id": r["id"],
        "scopes": json.loads(r["scopes"]),
        "question": r["question"],
        "goal": r["goal"],
        "prior": r["prior"],
        "owner": r["owner"],
        "generation": r["generation"],
        "status": r["status"],
        "updated_utc": dt.datetime.fromtimestamp(r["updated"], dt.timezone.utc).isoformat(),
        "stale": r["status"] == "ACTIVE" and time.time() - r["updated"] >= TTL,
        "result": r["result"],
    }


def cmd_board(_args) -> None:
    c = connect()
    try:
        rows = []
        for r in c.execute("SELECT * FROM tasks ORDER BY created"):
            item = view(r)
            cp = last_checkpoint(c, r["id"])
            item["last_checkpoint"] = cp["seq"] if cp else None
            item["level"] = cp["level"] if cp else None
            rows.append(item)
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    finally:
        c.close()


def cmd_claim(a) -> None:
    scopes = scope_set(a.scope)
    norm = normalize_question(a.question)
    if not norm:
        fail("Question must not be empty")
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        for r in c.execute("SELECT id,qnorm,status,scopes FROM tasks"):
            old_scopes = json.loads(r["scopes"])
            if r["qnorm"] == norm and r["id"] not in a.after:
                fail("Same question already exists: " + r["id"])
            if r["status"] in ("ACTIVE", "PAUSED") and overlaps(scopes, old_scopes):
                fail("Scope overlaps reserved task: " + r["id"])
            if r["status"] == "DONE" and overlaps(scopes, old_scopes) and r["id"] not in a.after:
                fail("Completed work overlaps; inspect it and pass --after " + r["id"] + " for a distinct extension")
        task_id = "T-" + secrets.token_hex(5)
        token = secrets.token_urlsafe(24)
        workspace = new_workspace(task_id, 1)
        now = time.time()
        c.execute(
            "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                task_id, json.dumps(scopes), a.question, norm, a.goal, a.prior,
                a.agent, token_digest(token), 1, str(workspace), "ACTIVE",
                now, now, None,
            ),
        )
        r = task_row(c, task_id)
        event(c, r, "CLAIM", "Initial local scope reservation")
        c.commit()
        print(json.dumps({
            "task": task_id,
            "token": token,
            "generation": 1,
            "workspace": str(workspace),
            "status": "ACTIVE",
            "note": "Keep the token private; this claim is local to this database only.",
        }, ensure_ascii=False, indent=2))
    except Exception:
        if c.in_transaction:
            c.rollback()
        raise
    finally:
        c.close()


def cmd_checkpoint(a) -> None:
    if a.level not in LEVELS:
        fail("Unknown verification level")
    if a.level in ("LOCAL_COMPILE", "OFFICIAL_ACCEPTED", "PUBLISHED") and not a.evidence.strip():
        fail("This verification level requires --evidence")
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        r = own(c, a.task, a.token)
        workspace = Path(r["workspace"]).resolve()
        files = manifest_for(c, a.task)
        for name in a.drop:
            files.pop(str(safe_rel(name)).replace("\\", "/"), None)
        total = 0
        for name in a.file:
            rel = safe_rel(name)
            source = workspace / rel
            resolved = source.resolve()
            try:
                resolved.relative_to(workspace)
            except ValueError:
                fail("File escapes assigned workspace: " + name)
            if source.is_symlink() or not resolved.is_file():
                fail("Checkpoint file must be a regular file inside the workspace: " + name)
            size = resolved.stat().st_size
            if size > 8 * 1024 * 1024:
                fail("Single checkpoint file exceeds 8 MiB: " + name)
            total += size
            if total > 32 * 1024 * 1024:
                fail("Checkpoint batch exceeds 32 MiB")
            data = resolved.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            c.execute("INSERT OR IGNORE INTO blobs VALUES(?,?)", (digest, data))
            files[str(rel).replace("\\", "/")] = digest
        prev = last_checkpoint(c, a.task)
        seq = 1 if prev is None else prev["seq"] + 1
        c.execute(
            "INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                a.task, seq, r["generation"], time.time(), a.step, a.finding,
                a.next, a.level, a.evidence, json.dumps(files, sort_keys=True),
            ),
        )
        c.execute("UPDATE tasks SET updated=? WHERE id=?", (time.time(), a.task))
        c.commit()
        print(json.dumps({"task": a.task, "checkpoint": seq, "level": a.level, "files": sorted(files)}, ensure_ascii=False))
    except Exception:
        if c.in_transaction:
            c.rollback()
        raise
    finally:
        c.close()


def cmd_heartbeat(a) -> None:
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        own(c, a.task, a.token)
        c.execute("UPDATE tasks SET updated=? WHERE id=?", (time.time(), a.task))
        c.commit()
        print(json.dumps({"task": a.task, "heartbeat": "OK"}))
    except Exception:
        if c.in_transaction:
            c.rollback()
        raise
    finally:
        c.close()


def cmd_pause(a) -> None:
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        r = own(c, a.task, a.token)
        if not last_checkpoint(c, a.task):
            fail("Save a checkpoint before pausing")
        c.execute("UPDATE tasks SET status='PAUSED',updated=? WHERE id=?", (time.time(), a.task))
        event(c, r, "PAUSE", a.reason)
        c.commit()
        print(json.dumps({"task": a.task, "status": "PAUSED"}))
    except Exception:
        if c.in_transaction:
            c.rollback()
        raise
    finally:
        c.close()


def cmd_resume(a) -> None:
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        r = task_row(c, a.task)
        if r["status"] == "DONE":
            fail("Completed local task; use --after for a distinct follow-up")
        if r["status"] == "ACTIVE" and not a.confirmed_stopped and time.time() - r["updated"] < TTL:
            fail("Previous owner is still fresh; wait for staleness or use --confirmed-stopped only after confirming it stopped")
        cp = last_checkpoint(c, a.task)
        if not cp:
            fail("No checkpoint exists to resume")
        generation = r["generation"] + 1
        workspace = new_workspace(a.task, generation)
        restore(c, json.loads(cp["manifest"]), workspace)
        token = secrets.token_urlsafe(24)
        c.execute(
            "UPDATE tasks SET owner=?,token_hash=?,generation=?,workspace=?,status='ACTIVE',updated=? WHERE id=?",
            (a.agent, token_digest(token), generation, str(workspace), time.time(), a.task),
        )
        r = task_row(c, a.task)
        event(c, r, "RESUME", "Previous token fenced; checkpoint restored into a new generation")
        c.commit()
        print(json.dumps({
            "task": a.task, "token": token, "generation": generation,
            "workspace": str(workspace), "status": "ACTIVE",
            "restored_checkpoint": cp["seq"],
        }, ensure_ascii=False, indent=2))
    except Exception:
        if c.in_transaction:
            c.rollback()
        raise
    finally:
        c.close()


def cmd_show(a) -> None:
    c = connect()
    try:
        r = task_row(c, a.task)
        cp = last_checkpoint(c, a.task)
        item = view(r)
        item["last_checkpoint"] = None if cp is None else {
            "seq": cp["seq"], "step": cp["step"], "finding": cp["finding"],
            "next": cp["next"], "level": cp["level"], "evidence": cp["evidence"],
            "files": sorted(json.loads(cp["manifest"])),
        }
        print(json.dumps(item, ensure_ascii=False, indent=2))
    finally:
        c.close()


def cmd_history(a) -> None:
    c = connect()
    try:
        task_row(c, a.task)
        rows = []
        for cp in c.execute("SELECT * FROM checkpoints WHERE task=? ORDER BY seq", (a.task,)):
            rows.append({
                "seq": cp["seq"], "generation": cp["generation"],
                "timestamp_utc": dt.datetime.fromtimestamp(cp["ts"], dt.timezone.utc).isoformat(),
                "step": cp["step"], "finding": cp["finding"], "next": cp["next"],
                "level": cp["level"], "evidence": cp["evidence"],
                "files": sorted(json.loads(cp["manifest"])),
            })
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    finally:
        c.close()


def cmd_recover(a) -> None:
    c = connect()
    try:
        task_row(c, a.task)
        cp = last_checkpoint(c, a.task) if a.seq is None else c.execute(
            "SELECT * FROM checkpoints WHERE task=? AND seq=?", (a.task, a.seq)
        ).fetchone()
        if not cp:
            fail("Checkpoint not found")
        parent = PRIVATE / "recovered"
        parent.mkdir(exist_ok=True)
        destination = parent / f"{a.task}-cp{cp['seq']}"
        if destination.exists():
            fail("Recovery destination already exists: " + str(destination))
        restore(c, json.loads(cp["manifest"]), destination)
        print(json.dumps({
            "task": a.task, "checkpoint": cp["seq"],
            "inspection_workspace": str(destination),
            "note": "Inspection copy; ownership was not changed.",
        }, ensure_ascii=False, indent=2))
    finally:
        c.close()


def cmd_finish(a) -> None:
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        r = own(c, a.task, a.token)
        cp = last_checkpoint(c, a.task)
        if not cp:
            fail("Save a checkpoint before finishing")
        parent = PRIVATE / "results"
        destination = parent / a.task
        if destination.exists():
            fail("Private result destination already exists; no overwrite")
        stage = parent / ("." + a.task + "-stage-" + secrets.token_hex(4))
        stage.mkdir()
        files = json.loads(cp["manifest"])
        restore(c, files, stage)
        record = {
            "task": a.task, "question": r["question"], "goal": r["goal"],
            "scopes": json.loads(r["scopes"]), "checkpoint": cp["seq"],
            "finding": cp["finding"], "next": cp["next"],
            "level": cp["level"], "evidence": cp["evidence"],
            "files": files,
            "note": "Private local archive only. This is not official acceptance or public publication.",
        }
        (stage / "RESULT.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        stage.rename(destination)
        relative = str(destination.relative_to(ROOT))
        c.execute("UPDATE tasks SET status='DONE',updated=?,result=? WHERE id=?", (time.time(), relative, a.task))
        event(c, r, "FINISH", "Private local result snapshot saved; no public progress was changed")
        c.commit()
        print(json.dumps({"task": a.task, "status": "DONE", "private_result": relative}, ensure_ascii=False, indent=2))
    except Exception:
        if c.in_transaction:
            c.rollback()
        raise
    finally:
        c.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("board")

    q = sub.add_parser("claim")
    q.add_argument("--agent", required=True)
    q.add_argument("--scope", action="append", required=True)
    q.add_argument("--question", required=True)
    q.add_argument("--goal", required=True)
    q.add_argument("--prior", required=True)
    q.add_argument("--after", action="append", default=[])

    q = sub.add_parser("checkpoint")
    q.add_argument("task")
    q.add_argument("--token", required=True)
    q.add_argument("--step", required=True)
    q.add_argument("--finding", required=True)
    q.add_argument("--next", required=True)
    q.add_argument("--level", choices=LEVELS, default="UNVERIFIED")
    q.add_argument("--evidence", default="")
    q.add_argument("--file", action="append", default=[])
    q.add_argument("--drop", action="append", default=[])

    for name in ("heartbeat", "pause", "finish"):
        q = sub.add_parser(name)
        q.add_argument("task")
        q.add_argument("--token", required=True)
        if name == "pause":
            q.add_argument("--reason", required=True)

    q = sub.add_parser("resume")
    q.add_argument("task")
    q.add_argument("--agent", required=True)
    q.add_argument("--confirmed-stopped", action="store_true")

    for name in ("show", "history", "recover"):
        q = sub.add_parser(name)
        q.add_argument("task")
        if name == "recover":
            q.add_argument("--seq", type=int)
    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    handlers = {
        "board": cmd_board, "claim": cmd_claim, "checkpoint": cmd_checkpoint,
        "heartbeat": cmd_heartbeat, "pause": cmd_pause, "resume": cmd_resume,
        "show": cmd_show, "history": cmd_history, "recover": cmd_recover,
        "finish": cmd_finish,
    }
    try:
        handlers[args.cmd](args)
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.exit(2, "ERROR: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
