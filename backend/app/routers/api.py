from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, Any
from ..adapters.adb_adapter import ADBAdapter
from ..adapters.local_adapter import LocalAdapter
from ..services.file_service import scan_files, storage_overview, list_files, find_duplicates, root_clutter, cleanup_candidates
from ..services.app_service import scan_apps, list_apps
from ..services.action_service import plan_action, list_actions, execute_action
from ..config import ADB_SERIAL, ADAPTER

router = APIRouter(prefix="/api")
adapter = LocalAdapter() if ADAPTER == "local" else ADBAdapter(ADB_SERIAL)


class PlanReq(BaseModel):
    action_type: str
    target: str
    payload: dict[str, Any] = {}
    risk: str = "review"


@router.get("/device")
def device_status():
    return adapter.status()


@router.post("/device/connect")
def device_connect():
    r = adapter.connect()
    return {"ok": r.ok, "out": r.out, "err": r.err, "status": adapter.status()}


@router.post("/scan/files")
def scan_files_ep(max_depth: int = 7):
    try:
        return scan_files(adapter, max_depth=max_depth)
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/scan/apps")
def scan_apps_ep():
    try:
        return scan_apps(adapter)
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/overview")
def overview():
    return storage_overview(adapter)


@router.get("/files")
def files(parent: str = "/storage/emulated/0", kind: Optional[str] = None, q: Optional[str] = None, limit: int = 200, offset: int = 0):
    return {"items": list_files(parent=parent, kind=kind, qtext=q, limit=limit, offset=offset)}


@router.get("/files/duplicates")
def duplicates(limit: int = 200):
    return {"items": find_duplicates(limit=limit)}


@router.get("/files/root-clutter")
def root_clutter_ep():
    return root_clutter()


@router.get("/files/cleanup-candidates")
def cleanup_candidates_ep():
    return {"items": cleanup_candidates()}


@router.get("/apps")
def apps(kind: Optional[str] = None, q: Optional[str] = None, sort: str = "need", limit: int = 500):
    return {"items": list_apps(kind=kind, qtext=q, sort=sort, limit=limit)}


@router.get("/actions")
def actions(status: Optional[str] = None, limit: int = 200):
    return {"items": list_actions(status=status, limit=limit)}


@router.post("/actions/plan")
def actions_plan(req: PlanReq):
    try:
        return plan_action(req.action_type, req.target, req.payload, req.risk)
    except Exception as e:
        raise HTTPException(400, str(e))


@router.post("/actions/{action_id}/execute")
def actions_execute(action_id: int):
    try:
        return execute_action(adapter, action_id)
    except Exception as e:
        raise HTTPException(400, str(e))
