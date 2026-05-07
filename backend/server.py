from fastapi import FastAPI, APIRouter, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse, Response
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import uuid
import io
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import List, Optional
from pathlib import Path
from pydantic import BaseModel, Field

from reconciliation import run_reconciliation, compute_summary, compute_monthly_breakdown
from excel_utils import parse_excel, export_to_excel

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")

# Thread pool for heavy reconciliation CPU work
_executor = ThreadPoolExecutor(max_workers=4)

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')


# --------------------------------------------------------------------------- #
# Pydantic models
# --------------------------------------------------------------------------- #
class ClientCreate(BaseModel):
    name: str
    gstin: Optional[str] = None
    description: Optional[str] = None


class ClientUpdate(BaseModel):
    name: Optional[str] = None
    gstin: Optional[str] = None
    description: Optional[str] = None


# --------------------------------------------------------------------------- #
# Utility helpers
# --------------------------------------------------------------------------- #
def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_mongo_id(doc: dict) -> dict:
    doc.pop('_id', None)
    return doc


# --------------------------------------------------------------------------- #
# Client routes
# --------------------------------------------------------------------------- #
@api_router.get("/clients")
async def list_clients():
    docs = await db.clients.find({}, {"_id": 0}).to_list(500)
    return docs


@api_router.post("/clients", status_code=201)
async def create_client(body: ClientCreate):
    doc = {
        "id": str(uuid.uuid4()),
        "name": body.name.strip(),
        "gstin": (body.gstin or "").strip().upper() or None,
        "description": (body.description or "").strip() or None,
        "created_at": _now_iso(),
    }
    await db.clients.insert_one(doc)
    return _strip_mongo_id(doc)


@api_router.put("/clients/{client_id}")
async def update_client(client_id: str, body: ClientUpdate):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(400, "No fields to update")
    await db.clients.update_one({"id": client_id}, {"$set": updates})
    doc = await db.clients.find_one({"id": client_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Client not found")
    return doc


@api_router.delete("/clients/{client_id}", status_code=204)
async def delete_client(client_id: str):
    await db.clients.delete_one({"id": client_id})
    # Also delete all sessions for this client
    await db.sessions.delete_many({"client_id": client_id})
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# Upload + Reconcile (async background — avoids proxy timeout on large files)
# --------------------------------------------------------------------------- #
def _run_reconcile_sync(pr_records, gs_records):
    """CPU-bound work — runs in thread pool executor."""
    results = run_reconciliation(pr_records, gs_records)
    summary = compute_summary(pr_records, gs_records, results)
    monthly = compute_monthly_breakdown(pr_records, gs_records)
    return results, summary, monthly


async def _do_reconcile_background(session_id: str, pr_records, gs_records):
    """Background task: reconcile then update DB session."""
    try:
        loop = asyncio.get_event_loop()
        results, summary, monthly = await loop.run_in_executor(
            _executor, _run_reconcile_sync, pr_records, gs_records
        )
        await db.sessions.update_one(
            {"id": session_id},
            {"$set": {
                "status": "completed",
                "results": results,
                "summary": summary,
                "monthly_breakdown": monthly,
                "completed_at": _now_iso(),
            }},
        )
        logger.info(f"Reconciliation completed session={session_id} rows={len(results)}")
    except Exception as exc:
        logger.error(f"Reconciliation failed session={session_id}: {exc}")
        await db.sessions.update_one(
            {"id": session_id},
            {"$set": {"status": "failed", "error": str(exc)}},
        )


@api_router.post("/reconcile/{client_id}")
async def upload_and_reconcile(
    background_tasks: BackgroundTasks,
    client_id: str,
    pr_file: UploadFile = File(...),
    gstr2b_file: UploadFile = File(...),
    label: Optional[str] = Form(None),
):
    cli = await db.clients.find_one({"id": client_id}, {"_id": 0})
    if not cli:
        raise HTTPException(404, "Client not found")

    pr_bytes = await pr_file.read()
    gs_bytes = await gstr2b_file.read()

    pr_records, pr_warnings = parse_excel(pr_bytes, pr_file.filename or "pr.xlsx")
    gs_records, gs_warnings = parse_excel(gs_bytes, gstr2b_file.filename or "gstr2b.xlsx")

    if not pr_records:
        raise HTTPException(400, f"PR file has no valid records. {'; '.join(pr_warnings)}")
    if not gs_records:
        raise HTTPException(400, f"GSTR-2B file has no valid records. {'; '.join(gs_warnings)}")

    session_id = str(uuid.uuid4())
    session_doc = {
        "id": session_id,
        "client_id": client_id,
        "client_name": cli.get("name"),
        "label": (label or "").strip() or f"Session {datetime.now(timezone.utc).strftime('%d %b %Y %H:%M')}",
        "uploaded_at": _now_iso(),
        "pr_count": len(pr_records),
        "gstr2b_count": len(gs_records),
        "status": "processing",
        "results": [],
        "gstr2b_records": gs_records,
        "summary": {},
        "monthly_breakdown": [],
        "warnings": pr_warnings + gs_warnings,
    }

    await db.sessions.insert_one(session_doc)

    # Fire reconciliation in background — returns immediately (no proxy timeout)
    background_tasks.add_task(_do_reconcile_background, session_id, pr_records, gs_records)

    return {k: v for k, v in session_doc.items() if k not in ('_id', 'gstr2b_records', 'results')}


# --------------------------------------------------------------------------- #
# Session routes
# --------------------------------------------------------------------------- #
@api_router.get("/sessions/{client_id}")
async def list_sessions(client_id: str):
    docs = await db.sessions.find(
        {"client_id": client_id},
        {"_id": 0, "results": 0, "gstr2b_records": 0}
    ).sort("uploaded_at", -1).to_list(200)
    return docs


@api_router.get("/sessions/detail/{session_id}")
async def get_session(session_id: str):
    doc = await db.sessions.find_one({"id": session_id}, {"_id": 0, "gstr2b_records": 0})
    if not doc:
        raise HTTPException(404, "Session not found")
    return doc


@api_router.get("/sessions/status/{session_id}")
async def get_session_status(session_id: str):
    """Lightweight status check — for polling during processing."""
    doc = await db.sessions.find_one(
        {"id": session_id},
        {"_id": 0, "id": 1, "status": 1, "pr_count": 1, "gstr2b_count": 1,
         "label": 1, "error": 1, "completed_at": 1}
    )
    if not doc:
        raise HTTPException(404, "Session not found")
    return doc



async def delete_session(session_id: str):
    await db.sessions.delete_one({"id": session_id})
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #
@api_router.get("/dashboard/{client_id}")
async def get_dashboard(client_id: str):
    cli = await db.clients.find_one({"id": client_id}, {"_id": 0})
    if not cli:
        raise HTTPException(404, "Client not found")

    sessions = await db.sessions.find(
        {"client_id": client_id},
        {"_id": 0, "results": 0, "gstr2b_records": 0}
    ).sort("uploaded_at", -1).to_list(200)

    # Aggregate KPIs across all sessions
    agg = {
        'total_pr_itc': 0.0, 'total_2b_itc': 0.0,
        'eligible_itc': 0.0, 'blocked_itc': 0.0,
        'mismatch_amount': 0.0, 'not_in_2b_amount': 0.0,
        'matched_count': 0, 'mismatch_count': 0, 'not_in_2b_count': 0,
        'total_pr_records': 0, 'total_2b_records': 0,
    }
    for s in sessions:
        sm = s.get('summary', {})
        for k in agg:
            agg[k] += sm.get(k, 0)

    # Aggregate monthly breakdown across all sessions
    monthly_map = {}
    for s in sessions:
        for m in s.get('monthly_breakdown', []):
            key = m['month']
            if key not in monthly_map:
                monthly_map[key] = dict(m)
            else:
                for fld in ['pr_taxable', 'pr_cgst', 'pr_sgst', 'pr_igst', 'pr_total_itc',
                            'b2_taxable', 'b2_cgst', 'b2_sgst', 'b2_igst', 'b2_total_itc',
                            'diff_taxable', 'diff_total_itc']:
                    monthly_map[key][fld] = round(monthly_map[key].get(fld, 0) + m.get(fld, 0), 2)

    monthly_breakdown = sorted(monthly_map.values(),
                               key=lambda x: x.get('month', ''))

    return {
        'client': cli,
        'summary': {k: round(v, 2) for k, v in agg.items()},
        'recent_sessions': sessions[:5],
        'monthly_breakdown': monthly_breakdown,
        'total_sessions': len(sessions),
    }


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #
@api_router.get("/export/{session_id}")
async def export_session(session_id: str):
    doc = await db.sessions.find_one({"id": session_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Session not found")
    xlsx_bytes = export_to_excel(doc)
    label = doc.get('label', session_id).replace(' ', '_').replace('/', '-')
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=recon_{label}.xlsx"},
    )


# --------------------------------------------------------------------------- #
# App wiring
# --------------------------------------------------------------------------- #
app.include_router(api_router)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
