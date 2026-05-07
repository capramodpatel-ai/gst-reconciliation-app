# GST GSTR-2B Reconciliation & ITC Control System — PRD

## Problem Statement
Build an intelligent system for CA firms to match Purchase Register with GSTR-2B, identify mismatches with field-specific reasons, determine correct ITC claim month, and provide actionable dashboards for GST compliance.

## Architecture
- **Frontend**: React 19 + Tailwind CSS + Recharts + Shadcn/UI + Lucide Icons
- **Backend**: FastAPI (Python) + Motor (async MongoDB)
- **Database**: MongoDB
- **Reconciliation Engine**: rapidfuzz fuzzy matching library

## Key Design Decisions
- No authentication — multi-client via client selector in header
- Fuzzy matching threshold: 60/100 score (Invoice No 40%, Date 20%, Value 30%, Tax 10%)
- Match Month = MAX(PR Month, 2B Month) — only for MATCHED records
- Field-specific mismatch reasons (never generic)
- Duplicate detection via GSTIN|InvoiceNo|Value key

## Standalone CLI Script (Feb 2026)
- `/app/gst_reconciliation.py` — Self-contained 819-line Python script that runs entire reconciliation logic locally without server. Produces 3-sheet colour-coded Excel (static fills + conditional formatting + live Match Month formula). Validated end-to-end with mock CSVs (4 MATCHED / 1 MISMATCH / 1 NOT IN 2B).
- Usage: `pip install openpyxl pandas rapidfuzz xlrd` then `python gst_reconciliation.py PR.xlsx 2B.xlsx -o out.xlsx -l "Jan26"`

## What's Been Implemented (as of Feb 2026)

### Backend
- `server.py` — All API routes (clients CRUD, reconcile upload, sessions, dashboard, export)
- `reconciliation.py` — Core matching engine: similarity_score(), run_reconciliation(), compute_summary(), compute_monthly_breakdown()
- `excel_utils.py` — Excel parsing (flexible column detection) + 3-sheet Excel export

### Frontend Pages
- **Dashboard** — KPI cards (Total ITC PR/2B, Eligible, Blocked), Monthly bar chart, Recent sessions
- **Clients** — Create/edit/delete clients with GSTIN
- **Upload & Reconcile** — Drag-and-drop PR + GSTR-2B file upload, session labeling
- **Reconciliation Results** — Filterable table (status/vendor/month), pagination, status badges, export button
- **ITC Summary** — Monthly breakdown table + PR vs 2B bar chart, totals row
- **Vendor Report** — Vendor-wise mismatch analysis with expandable invoice rows

### Reconciliation Status Logic
| Condition | Status |
|-----------|--------|
| All fields match (score ≥ 60) | MATCHED |
| GSTIN same + partial match | MISMATCH |
| No match found | NOT IN 2B |

### API Endpoints
```
GET    /api/clients                      - List clients
POST   /api/clients                      - Create client
PUT    /api/clients/{id}                 - Update client
DELETE /api/clients/{id}                 - Delete client + sessions

POST   /api/reconcile/{client_id}        - Upload PR + GSTR-2B, run reconciliation
GET    /api/sessions/{client_id}         - List sessions for client
GET    /api/sessions/detail/{session_id} - Get session with results
DELETE /api/sessions/{session_id}        - Delete session

GET    /api/dashboard/{client_id}        - Aggregated KPIs + monthly breakdown
GET    /api/export/{session_id}          - Download Excel (3 sheets)
```

## Prioritized Backlog

### P0 (Critical — Next)
- Upload the actual .xlsm sample file and verify formulas compute correctly
- Handle Excel files where CGST/SGST are formula-based (verify openpyxl reads cached values)

### P1 (High Value)
- PDF export support
- Multiple sessions comparison view
- ITC delay tracking (days between invoice date and match month)
- Vendor default report (vendors who consistently mismatch)
- Bulk client data management
- Search/text filter in reconciliation table

### P2 (Future)
- Email/WhatsApp notifications for mismatch alerts
- Year-over-year ITC comparison
- GSTIN validation (Luhn check)
- 2B records not matched by any PR record view
- API to pull GSTR-2B directly from GST portal

## Next Tasks
1. Test with actual .xlsm client files
2. Add PDF export using reportlab or weasyprint
3. Add ITC delay tracking report
4. Consider adding GSTIN-level validation
