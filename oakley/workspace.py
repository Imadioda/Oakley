"""Local UI state, separate from validated sample plans and run history."""
import json
import time

from fastapi import HTTPException
from pydantic import Field

from . import jobs
from .models import Model


class Change(Model):
    key: str = Field(pattern=r"^(form:[0-9a-f]{32}|(pipeline|result):[a-zA-Z0-9_-]+|library:.+)$", max_length=4096)
    base: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    version: str = Field(pattern=r"^[0-9a-f]{32}$")
    value: dict | None


def load():
    with jobs.db() as conn:
        return {r["key"]: dict(version=r["version"], updated=r["updated"],
                               value=json.loads(r["payload"]))
                for r in conn.execute("SELECT * FROM workspace_state")}


def save(change: Change):
    kind, identifier = change.key.split(":", 1)
    payload = json.dumps(change.value, allow_nan=False, ensure_ascii=False)
    if len(payload.encode()) > 1_048_576:
        raise ValueError("État trop volumineux pour la sauvegarde locale.")
    with jobs.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT version FROM workspace_state WHERE key=?", (change.key,)).fetchone()
        current = row["version"] if row else None
        # A retry after a lost response must be safe, even for a deletion.
        if current == change.version or (not row and change.value is None):
            return {"saved": True}
        if current != change.base:
            raise HTTPException(409, "Une autre fenêtre a modifié ces données. Copiez vos changements avant de rouvrir Oakley.")
        if change.value is None:
            conn.execute("DELETE FROM workspace_state WHERE key=?", (change.key,))
        else:
            if kind == "pipeline" and not conn.execute(
                "SELECT 1 FROM study_versions WHERE study_id=?", (identifier,)
            ).fetchone():
                raise ValueError("Version de l’expérience introuvable ou en lecture seule.")
            if kind == "result" and not conn.execute(
                "SELECT 1 FROM jobs WHERE id=?", (identifier,)
            ).fetchone():
                raise ValueError("Exécution introuvable.")
            conn.execute("""INSERT INTO workspace_state(key, version, updated, payload)
                            VALUES(?,?,?,?) ON CONFLICT(key) DO UPDATE SET
                            version=excluded.version, updated=excluded.updated, payload=excluded.payload""",
                         (change.key, change.version, time.time(), payload))
    return {"saved": True}
