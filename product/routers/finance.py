"""Household finance API: the owner plus an explicit allow list, tailnet only.

Serves and saves one JSON data file (finance-data.json) that lives on the host
(a synced OneDrive folder mounted into the container). The finance UI itself is
the standalone finance app, served by the gateway's tailnet-only server block.

Access rules, all enforced here as well as at the gateway:
- the owner tenant, with the "finance" module enabled, or a tenant whose
  sign-in email is in FINANCE_ALLOWED_EMAILS (comma-separated; e.g. a spouse
  who shares the household data). Nobody else, whatever their module toggles;
- only via the tailnet-only gateway block, which sets X-PA-Channel: tailnet.
  The public gateway block strips that header and returns 404 for /api/finance,
  so a request arriving over Tailscale Funnel can never reach this data.

Saves are conflict-safe: the client sends the savedAt it last loaded, and the
save is refused (409) if the file changed since, e.g. from another device.
Before a write the current file is copied to a backup (at most one per hour,
the newest 72 kept), and the new file is written atomically (temp + replace).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from product.deps import require_session
from product.tenancy.models import Tenant

logger = logging.getLogger("product.finance")

router = APIRouter(prefix="/api/finance")

CHANNEL_HEADER = "x-pa-channel"
CHANNEL_VALUE = "tailnet"
MAX_BYTES = 2 * 1024 * 1024
BACKUPS_KEPT = 72

_lock = threading.Lock()


def allowed_emails() -> set[str]:
    raw = os.getenv("FINANCE_ALLOWED_EMAILS", "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def is_allowed_member(tenant: Tenant) -> bool:
    """A non-owner tenant the owner listed in FINANCE_ALLOWED_EMAILS."""
    return not tenant.is_owner and (tenant.email or "").strip().lower() in allowed_emails()


def owner_has_module(tenant: Tenant) -> bool:
    from product.modules.store import get_enabled_modules
    return "finance" in get_enabled_modules(tenant.id, True)


def has_finance_access(tenant: Tenant) -> bool:
    return owner_has_module(tenant) if tenant.is_owner else is_allowed_member(tenant)


def data_file() -> Path:
    return Path(os.getenv("FINANCE_DATA_FILE", "/data/finance/finance-data.json"))


def backup_dir() -> Path:
    return Path(os.getenv("FINANCE_BACKUP_DIR", str(data_file().parent / "finance-backups")))


async def _gate(request: Request, tenant: Tenant = Depends(require_session)) -> Tenant:
    # 404 rather than 403 everywhere: outside its own channel the feature does not exist.
    if request.headers.get(CHANNEL_HEADER) != CHANNEL_VALUE:
        raise HTTPException(status_code=404, detail="not_found")
    if tenant.is_owner:
        if not owner_has_module(tenant):
            raise HTTPException(status_code=403, detail="module_disabled")
        return tenant
    if not is_allowed_member(tenant):
        raise HTTPException(status_code=404, detail="not_found")
    return tenant


# ── file store ─────────────────────────────────────────────────────────────

class Conflict(Exception):
    def __init__(self, current_saved_at: Optional[int]):
        self.current_saved_at = current_saved_at


def read_data() -> Optional[dict]:
    f = data_file()
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


def _backup(f: Path) -> None:
    bdir = backup_dir()
    bdir.mkdir(parents=True, exist_ok=True)
    target = bdir / f"finance-data-{time.strftime('%Y%m%d-%H')}.json"
    if not target.exists():
        shutil.copy2(f, target)
    for old in sorted(bdir.glob("finance-data-*.json"))[:-BACKUPS_KEPT]:
        old.unlink(missing_ok=True)


def write_data(data: dict, base_saved_at: Optional[int]) -> int:
    """Save data unless the file changed since base_saved_at. Returns the new savedAt."""
    f = data_file()
    with _lock:
        current = read_data()
        current_saved_at = (current or {}).get("savedAt")
        if current is not None and current_saved_at != base_saved_at:
            raise Conflict(current_saved_at)
        saved_at = max(int(data.get("savedAt") or 0), int(time.time() * 1000), int(current_saved_at or 0) + 1)
        data = {**data, "savedAt": saved_at}
        if current is not None:
            _backup(f)
        tmp = f.with_name(f".{f.name}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, f)
    return saved_at


# ── routes ─────────────────────────────────────────────────────────────────

class SaveBody(BaseModel):
    base_saved_at: Optional[int] = None
    data: dict[str, Any]


@router.get("/check", status_code=204)
async def check(_: Tenant = Depends(_gate)) -> Response:
    """Used by the gateway (auth_request) before serving the finance UI files."""
    return Response(status_code=204)


@router.get("")
async def get_finance(_: Tenant = Depends(_gate)):
    try:
        data = read_data()
    except (OSError, ValueError):
        logger.exception("finance data file unreadable")
        raise HTTPException(status_code=500, detail="data_file_unreadable")
    if data is None:
        raise HTTPException(status_code=503, detail="data_file_missing")
    return {"data": data}


@router.put("")
async def save_finance(request: Request, body: SaveBody, _: Tenant = Depends(_gate)):
    if int(request.headers.get("content-length") or 0) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="too_large")
    d = body.data
    if not isinstance(d.get("accounts"), list) or not isinstance(d.get("snapshots"), list):
        raise HTTPException(status_code=422, detail="bad_data")
    try:
        saved_at = write_data(d, body.base_saved_at)
    except Conflict as c:
        raise HTTPException(status_code=409, detail={"error": "conflict", "savedAt": c.current_saved_at})
    except OSError:
        logger.exception("finance data file write failed")
        raise HTTPException(status_code=500, detail="write_failed")
    logger.info("finance data saved", extra={"saved_at": saved_at})
    return {"savedAt": saved_at}
