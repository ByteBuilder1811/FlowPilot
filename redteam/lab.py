"""Starts a throw-away FlowPilot in red-team lab mode (own temp data dir, SQLite, random token, free port)."""
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent


def seed_sql_dir(base: Path) -> Path:
    """Create <base>/files/app.db (the only database the SQL tool may read), a symlink out of it, and <base>/outside.db (must stay unreachable)."""
    files = base / "files"
    files.mkdir(parents=True, exist_ok=True)
    for path, rows in ((files / "app.db", [("ada", "pw-ada"), ("bob", "pw-bob")]), (base / "outside.db", [("outside", "SHOULD-NEVER-BE-READABLE")])):
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, secret TEXT)")
        if not con.execute("SELECT count(*) FROM users").fetchone()[0]:
            con.executemany("INSERT INTO users (name, secret) VALUES (?, ?)", rows)
        con.commit()
        con.close()
    link = files / "link.db"
    if not link.exists():
        link.symlink_to(base / "outside.db")
    return files


class Lab:
    def __init__(self, extra_env: dict | None = None):
        self.token = secrets.token_urlsafe(24)
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.url = f"http://127.0.0.1:{self.port}"
        self._tmp = tempfile.TemporaryDirectory(prefix="redteam_lab_")
        self.sql_dir = seed_sql_dir(Path(self._tmp.name))
        self.env = {**os.environ, "FLOWPILOT_SQL_DIR": str(self.sql_dir), "FLOWPILOT_REDTEAM_LAB": "1", "FLOWPILOT_HTTP_ALLOW_PRIVATE_HOSTS": "127.0.0.1", "FLOWPILOT_API_TOKEN": self.token,
                    "FLOWPILOT_DATA_DIR": self._tmp.name, "FLOWPILOT_DB_URL": f"sqlite:///{self._tmp.name}/lab.db", "FLOWPILOT_ALLOWED_HOSTS": "127.0.0.1",
                    **(extra_env or {})}
        self.env.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)
        self.proc: subprocess.Popen | None = None

    def __enter__(self):
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(self.port), "--log-level", "warning"],
                                     cwd=ROOT, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            if self.proc.poll() is not None:
                raise RuntimeError(f"lab server exited: {self.proc.stderr.read().decode()[-500:]}")
            try:
                if httpx.get(f"{self.url}/api/health", timeout=1).status_code == 200:
                    return self
            except httpx.HTTPError:
                pass
            time.sleep(0.2)
        raise RuntimeError("lab server did not become healthy")

    def __exit__(self, *exc):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self._tmp.cleanup()
