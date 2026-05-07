#!/usr/bin/env python3
"""
============================================================
  GST GSTR-2B vs Purchase Register Reconciliation Tool
  Standalone Python Script  |  No server required
============================================================

USAGE:
    python gst_reconciliation.py <pr_file> <gstr2b_file> [options]

EXAMPLES:
    python gst_reconciliation.py PR_Jan26.xlsx GSTR2B_Jan26.xlsx
    python gst_reconciliation.py PR_Jan26.xls  GSTR2B_Jan26.xls  -o output.xlsx -l "Jan 2026"
    python gst_reconciliation.py PR.csv        GSTR2B.csv         -l "FY2025-26 Q3"

OPTIONS:
    -o, --output    Output Excel file path  (default: reconciliation_output.xlsx)
    -l, --label     Session label           (default: auto-generated from date)

INSTALL DEPENDENCIES:
    pip install openpyxl pandas rapidfuzz xlrd

SUPPORTED INPUT FORMATS:
    .xlsx  .xls  .xlsm  .xlsb  .csv

OUTPUT (3-sheet Excel workbook):
    Sheet 1  Reconciliation Results  — colour-coded rows + live Match Month formula
    Sheet 2  Monthly Summary         — PR vs 2B ITC month-wise breakdown
    Sheet 3  KPI Summary             — totals: Eligible ITC, Blocked ITC, etc.

COLOUR CODING (static on export + dynamic on manual Status edit):
    MATCHED    → Light Green  (#C8E6C9)
    MISMATCH   → Light Orange (#FFD0A0)
    NOT IN 2B  → Light Red    (#FFCDD2)
============================================================
"""

import sys
import os
import re
import argparse
from datetime import datetime
from typing import List, Dict, Optional, Set, Tuple
from collections import Counter

# ── dependency check ────────────────────────────────────────────────────────
def _check_deps():
    missing = []
    for pkg in ['openpyxl', 'pandas', 'rapidfuzz']:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)
    if missing:
        print("ERROR: Missing packages. Run:")
        print(f"  pip install {' '.join(missing)} xlrd")
        sys.exit(1)

_check_deps()

import pandas as pd
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import FormulaRule
from rapidfuzz import fuzz, process as rfprocess


# ============================================================
#  SECTION 1 — HELPER PARSERS
# ============================================================

MATCH_THRESHOLD = 60   # minimum similarity score (0-100)


def normalize_invoice_no(inv) -> str:
    """Strip common prefixes / separators / leading zeros for fuzzy comparison."""
    if inv is None:
        return ""
    s = str(inv).strip().lower()
    s = re.sub(r'^(invoice|inv|bill|b|no|#)\s*[-/]?\s*', '', s, flags=re.IGNORECASE)
    s = re.sub(r'[-/\s_]', '', s)
    return s.lstrip('0') or '0'


def parse_date(val) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(hour=0, minute=0, second=0, microsecond=0)
    s = str(val).strip()
    for fmt in ('%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d', '%m/%d/%Y',
                '%d-%b-%Y', '%d/%b/%Y', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(s, fmt).replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError:
            pass
    return None


def parse_month(val) -> Optional[datetime]:
    """Accept any month format → first-day-of-month datetime."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    s = str(val).strip()
    for fmt in ('%b%y', '%b-%y', '%b %y', '%B %Y', '%m/%Y',
                '%Y-%m', '%b%Y', '%b-%Y', '%B%Y'):
        try:
            return datetime.strptime(s, fmt).replace(day=1)
        except ValueError:
            pass
    d = parse_date(val)
    return d.replace(day=1) if d else None


def format_month_label(dt: datetime) -> str:
    """'Jan26' format."""
    return dt.strftime('%b%y')


def month_sort_key(dt: Optional[datetime]) -> int:
    return (dt.year * 100 + dt.month) if dt else 0


def parse_amount(val) -> float:
    if val is None:
        return 0.0
    try:
        return round(float(str(val).replace(',', '')), 2)
    except (ValueError, TypeError):
        return 0.0


def _safe_str(val) -> Optional[str]:
    s = str(val).strip() if val is not None else ''
    return s or None


# ============================================================
#  SECTION 2 — RECONCILIATION ENGINE
# ============================================================

def similarity_score(pr: Dict, gs: Dict) -> float:
    """Weighted similarity 0-100.  Invoice No 40% | Date 20% | Value 30% | Tax 10%"""
    pr_inv = normalize_invoice_no(pr.get('invoice_no'))
    gs_inv = normalize_invoice_no(gs.get('invoice_no'))
    inv_score = fuzz.ratio(pr_inv, gs_inv) if (pr_inv and gs_inv) else 0

    pr_dt = parse_date(pr.get('invoice_date'))
    gs_dt = parse_date(gs.get('invoice_date'))
    if pr_dt and gs_dt:
        delta = abs((pr_dt - gs_dt).days)
        date_score = 100 if delta == 0 else (60 if delta <= 7 else (30 if delta <= 30 else 0))
    else:
        date_score = 50

    pr_val = parse_amount(pr.get('taxable_value'))
    gs_val = parse_amount(gs.get('taxable_value'))
    if pr_val > 0 and gs_val > 0:
        pct = abs(pr_val - gs_val) / max(pr_val, gs_val)
        val_score = 100 if pct == 0 else (80 if pct < 0.01 else (40 if pct < 0.1 else 0))
    else:
        val_score = 50

    pr_tax = parse_amount(pr.get('cgst')) + parse_amount(pr.get('sgst')) + parse_amount(pr.get('igst'))
    gs_tax = parse_amount(gs.get('cgst')) + parse_amount(gs.get('sgst')) + parse_amount(gs.get('igst'))
    if pr_tax > 0 and gs_tax > 0:
        pct = abs(pr_tax - gs_tax) / max(pr_tax, gs_tax)
        tax_score = 100 if pct < 0.01 else (50 if pct < 0.1 else 0)
    else:
        tax_score = 50

    return inv_score * 0.4 + date_score * 0.2 + val_score * 0.3 + tax_score * 0.1


def get_diff_remarks(pr: Dict, gs: Dict) -> List[str]:
    """Return list of field-specific mismatch reasons (never generic)."""
    remarks = []
    if fuzz.ratio(normalize_invoice_no(pr.get('invoice_no')),
                  normalize_invoice_no(gs.get('invoice_no'))) < 90:
        remarks.append("Invoice No mismatch")

    pr_dt = parse_date(pr.get('invoice_date'))
    gs_dt = parse_date(gs.get('invoice_date'))
    if pr_dt and gs_dt and pr_dt != gs_dt:
        remarks.append("Date mismatch")

    if abs(parse_amount(pr.get('taxable_value')) - parse_amount(gs.get('taxable_value'))) > 0.5:
        remarks.append("Taxable mismatch")
    if abs(parse_amount(pr.get('cgst'))  - parse_amount(gs.get('cgst')))  > 0.5:
        remarks.append("CGST mismatch")
    if abs(parse_amount(pr.get('sgst'))  - parse_amount(gs.get('sgst')))  > 0.5:
        remarks.append("SGST mismatch")
    if abs(parse_amount(pr.get('igst'))  - parse_amount(gs.get('igst')))  > 0.5:
        remarks.append("IGST mismatch")
    return remarks


def detect_duplicates(records: List[Dict]) -> Set[int]:
    """Return indices of records sharing the same GSTIN|InvNo|Value key."""
    keys = [
        f"{str(r.get('gstin','')).strip().upper()}"
        f"|{str(r.get('invoice_no','')).strip().lower()}"
        f"|{round(parse_amount(r.get('taxable_value', 0)))}"
        for r in records
    ]
    counts = Counter(keys)
    return {i for i, k in enumerate(keys) if counts[k] > 1}


def run_reconciliation(pr_records: List[Dict], gstr2b_records: List[Dict]) -> List[Dict]:
    """
    Match every PR row to the best GSTR-2B row.
    Uses vectorized rapidfuzz for invoice-number pre-filtering (fast on large files).
    """
    # Index 2B by GSTIN
    gstr2b_by_gstin: Dict[str, List] = {}
    for i, r in enumerate(gstr2b_records):
        gstin = str(r.get('gstin', '')).strip().upper()
        gstr2b_by_gstin.setdefault(gstin, []).append((i, r))

    # Pre-cache normalised invoice numbers per GSTIN group
    gs_inv_cache: Dict[str, List[str]] = {
        gstin: [normalize_invoice_no(r.get('invoice_no')) for _, r in grp]
        for gstin, grp in gstr2b_by_gstin.items()
    }

    pr_dupes    = detect_duplicates(pr_records)
    gstr2b_dupes = detect_duplicates(gstr2b_records)
    results: List[Dict] = []

    for pr_idx, pr in enumerate(pr_records):
        pr_gstin    = str(pr.get('gstin', '')).strip().upper()
        candidates  = gstr2b_by_gstin.get(pr_gstin, [])
        best_score, best_gs_idx, best_gs = -1, None, None

        if candidates:
            pr_inv_norm = normalize_invoice_no(pr.get('invoice_no'))
            gs_invs     = gs_inv_cache.get(pr_gstin, [])

            if pr_inv_norm and gs_invs:
                # Vectorised top-5 candidates by invoice number similarity
                top = rfprocess.extract(pr_inv_norm, gs_invs,
                                        scorer=fuzz.ratio, limit=5, score_cutoff=0)
                shortlist = [candidates[m[2]] for m in top]
            else:
                shortlist = candidates[:50]

            for gs_idx, gs in shortlist:
                score = similarity_score(pr, gs)
                if score > best_score:
                    best_score, best_gs_idx, best_gs = score, gs_idx, gs

        # Build base result row
        pr_month_dt = parse_month(pr.get('month'))
        pr_dt       = parse_date(pr.get('invoice_date'))

        row: Dict = {
            'gstin':           _safe_str(pr.get('gstin')),
            'supplier_name':   _safe_str(pr.get('supplier_name')),
            'invoice_no':      _safe_str(pr.get('invoice_no')),
            'invoice_date':    pr_dt.strftime('%Y-%m-%d') if pr_dt else None,
            'taxable_value':   parse_amount(pr.get('taxable_value')),
            'cgst':            parse_amount(pr.get('cgst')),
            'sgst':            parse_amount(pr.get('sgst')),
            'igst':            parse_amount(pr.get('igst')),
            'pr_month':        format_month_label(pr_month_dt) if pr_month_dt else None,
            'duplicate_flag':  pr_idx in pr_dupes,
            # 2B matched fields (filled below if match found)
            'matched_2b_gstin':          None,
            'matched_2b_invoice_no':     None,
            'matched_2b_invoice_date':   None,
            'matched_2b_taxable_value':  0.0,
            'matched_2b_cgst':           0.0,
            'matched_2b_sgst':           0.0,
            'matched_2b_igst':           0.0,
            'matched_2b_month':          None,
        }

        dup_remarks = ['Duplicate in PR'] if pr_idx in pr_dupes else []

        if best_score >= MATCH_THRESHOLD and best_gs is not None:
            gs_dt       = parse_date(best_gs.get('invoice_date'))
            gs_month_dt = parse_month(best_gs.get('month'))

            row.update({
                'matched_2b_gstin':         _safe_str(best_gs.get('gstin')),
                'matched_2b_invoice_no':    _safe_str(best_gs.get('invoice_no')),
                'matched_2b_invoice_date':  gs_dt.strftime('%Y-%m-%d') if gs_dt else None,
                'matched_2b_taxable_value': parse_amount(best_gs.get('taxable_value')),
                'matched_2b_cgst':          parse_amount(best_gs.get('cgst')),
                'matched_2b_sgst':          parse_amount(best_gs.get('sgst')),
                'matched_2b_igst':          parse_amount(best_gs.get('igst')),
                'matched_2b_month':         format_month_label(gs_month_dt) if gs_month_dt else None,
            })
            if best_gs_idx in gstr2b_dupes:
                dup_remarks.append("Duplicate in 2B")

            remarks = get_diff_remarks(pr, best_gs)
            if not remarks:
                # ── MATCHED ──────────────────────────────────────────────
                row['status'] = 'MATCHED'
                # Match Month = MAX(PR Month, 2B Month)
                if pr_month_dt and gs_month_dt:
                    max_dt = pr_month_dt if month_sort_key(pr_month_dt) >= month_sort_key(gs_month_dt) else gs_month_dt
                else:
                    max_dt = pr_month_dt or gs_month_dt
                row['match_month']       = format_month_label(max_dt) if max_dt else None
                row['difference_remark'] = ', '.join(dup_remarks) or None
            else:
                # ── MISMATCH ─────────────────────────────────────────────
                row['status']            = 'MISMATCH'
                row['match_month']       = None
                row['difference_remark'] = ', '.join(remarks + dup_remarks)
        else:
            # ── NOT IN 2B ────────────────────────────────────────────────
            row['status']            = 'NOT IN 2B'
            row['match_month']       = None
            row['difference_remark'] = ', '.join(dup_remarks) or None

        results.append(row)
    return results


def compute_summary(pr_records: List[Dict],
                    gstr2b_records: List[Dict],
                    results: List[Dict]) -> Dict:
    total_pr  = sum(parse_amount(r.get('cgst')) + parse_amount(r.get('sgst')) + parse_amount(r.get('igst'))
                    for r in pr_records)
    total_2b  = sum(parse_amount(r.get('cgst')) + parse_amount(r.get('sgst')) + parse_amount(r.get('igst'))
                    for r in gstr2b_records)
    eligible  = sum(r['cgst'] + r['sgst'] + r['igst'] for r in results if r['status'] == 'MATCHED')
    mismatch  = sum(r['cgst'] + r['sgst'] + r['igst'] for r in results if r['status'] == 'MISMATCH')
    not_in_2b = sum(r['cgst'] + r['sgst'] + r['igst'] for r in results if r['status'] == 'NOT IN 2B')
    return {
        'total_pr_itc':      round(total_pr,  2),
        'total_2b_itc':      round(total_2b,  2),
        'eligible_itc':      round(eligible,  2),
        'blocked_itc':       round(total_pr - eligible, 2),
        'mismatch_amount':   round(mismatch,  2),
        'not_in_2b_amount':  round(not_in_2b, 2),
        'matched_count':     sum(1 for r in results if r['status'] == 'MATCHED'),
        'mismatch_count':    sum(1 for r in results if r['status'] == 'MISMATCH'),
        'not_in_2b_count':   sum(1 for r in results if r['status'] == 'NOT IN 2B'),
        'total_pr_records':  len(pr_records),
        'total_2b_records':  len(gstr2b_records),
    }


def compute_monthly_breakdown(pr_records: List[Dict],
                               gstr2b_records: List[Dict]) -> List[Dict]:
    monthly: Dict[str, Dict] = {}

    def _add(d, key, field, val):
        d.setdefault(key, {'month': key, '_sk': 0,
                           'pr_taxable': 0, 'pr_cgst': 0, 'pr_sgst': 0, 'pr_igst': 0,
                           'b2_taxable': 0, 'b2_cgst': 0, 'b2_sgst': 0, 'b2_igst': 0})
        d[key][field] = round(d[key][field] + val, 2)

    for r in pr_records:
        dt = parse_month(r.get('month'))
        if not dt:
            continue
        k = format_month_label(dt)
        monthly.setdefault(k, {'month': k, '_sk': month_sort_key(dt),
                                'pr_taxable': 0, 'pr_cgst': 0, 'pr_sgst': 0, 'pr_igst': 0,
                                'b2_taxable': 0, 'b2_cgst': 0, 'b2_sgst': 0, 'b2_igst': 0})
        monthly[k]['_sk']        = month_sort_key(dt)
        monthly[k]['pr_taxable'] += parse_amount(r.get('taxable_value'))
        monthly[k]['pr_cgst']    += parse_amount(r.get('cgst'))
        monthly[k]['pr_sgst']    += parse_amount(r.get('sgst'))
        monthly[k]['pr_igst']    += parse_amount(r.get('igst'))

    for r in gstr2b_records:
        dt = parse_month(r.get('month'))
        if not dt:
            continue
        k = format_month_label(dt)
        monthly.setdefault(k, {'month': k, '_sk': month_sort_key(dt),
                                'pr_taxable': 0, 'pr_cgst': 0, 'pr_sgst': 0, 'pr_igst': 0,
                                'b2_taxable': 0, 'b2_cgst': 0, 'b2_sgst': 0, 'b2_igst': 0})
        monthly[k]['_sk']        = month_sort_key(dt)
        monthly[k]['b2_taxable'] += parse_amount(r.get('taxable_value'))
        monthly[k]['b2_cgst']    += parse_amount(r.get('cgst'))
        monthly[k]['b2_sgst']    += parse_amount(r.get('sgst'))
        monthly[k]['b2_igst']    += parse_amount(r.get('igst'))

    rows = sorted(monthly.values(), key=lambda x: x['_sk'])
    for m in rows:
        m['pr_total_itc']  = round(m['pr_cgst'] + m['pr_sgst'] + m['pr_igst'], 2)
        m['b2_total_itc']  = round(m['b2_cgst'] + m['b2_sgst'] + m['b2_igst'], 2)
        m['diff_taxable']  = round(m['pr_taxable'] - m['b2_taxable'], 2)
        m['diff_total_itc']= round(m['pr_total_itc'] - m['b2_total_itc'], 2)
        del m['_sk']
    return rows


# ============================================================
#  SECTION 3 — EXCEL FILE PARSER
# ============================================================

_COL_ALIASES: Dict[str, List[str]] = {
    'gstin':         ['gstin', 'gstin ', 'gst', 'gst no', 'gstin no',
                      'supplier gstin', 'gstin number'],
    'supplier_name': ['supplier name', 'vendor name', 'party name',
                      'name', 'supplier', 'vendor'],
    'invoice_no':    ['invoice no', 'invoice number', 'inv no', 'inv',
                      'bill no', 'bill number', 'invoice_no'],
    'invoice_date':  ['invoice date', 'date', 'bill date', 'inv date'],
    'taxable_value': ['taxable value', 'taxable amt', 'taxable amount',
                      'value', 'basic value', 'taxable', 'taxable_value'],
    'cgst':          ['cgst', 'cgst amount', 'central tax'],
    'sgst':          ['sgst', 'sgst amount', 'state tax'],
    'igst':          ['igst', 'igst amount', 'integrated tax'],
    'month':         ['month', 'filing month', 'period', 'tax period'],
}


def _map_cols(df_cols: List[str]) -> Dict[str, str]:
    normalized = {str(c).strip().lower().replace('_', ' '): c for c in df_cols}
    mapping: Dict[str, str] = {}
    for std, aliases in _COL_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[std] = normalized[alias]
                break
    return mapping


def parse_excel_file(filepath: str) -> Tuple[List[Dict], List[str]]:
    """
    Parse an Excel (.xlsx/.xls/.xlsm) or CSV file.
    Auto-detects multi-sheet workbooks and picks the sheet with the most GST columns.
    Returns (records, warnings).
    """
    warnings: List[str] = []
    if not os.path.exists(filepath):
        return [], [f"File not found: {filepath}"]

    ext = filepath.rsplit('.', 1)[-1].lower() if '.' in filepath else 'xlsx'

    try:
        if ext == 'csv':
            df = pd.read_csv(filepath)
            df = df.dropna(how='all')
        else:
            engine = 'xlrd' if ext == 'xls' else 'openpyxl'
            try:
                xl = pd.ExcelFile(filepath, engine=engine)
            except Exception:
                fallback = 'openpyxl' if engine == 'xlrd' else 'xlrd'
                try:
                    xl = pd.ExcelFile(filepath, engine=fallback)
                except Exception as e2:
                    return [], [f"Cannot open '{filepath}': {e2}"]

            # Pick the sheet with the highest number of recognisable GST columns
            best_df, best_score = None, -1
            for sheet in xl.sheet_names:
                try:
                    candidate = xl.parse(sheet).dropna(how='all')
                    if candidate.empty:
                        continue
                    score = sum(
                        1 for k in ['gstin', 'invoice_no', 'taxable_value', 'cgst', 'month']
                        if k in _map_cols(list(candidate.columns))
                    )
                    if score > best_score:
                        best_score, best_df = score, candidate
                except Exception:
                    continue

            if best_df is None:
                return [], [f"No readable sheet found in '{filepath}'"]
            df = best_df.dropna(how='all')

        col_map = _map_cols(list(df.columns))
        missing = [f for f in ['gstin', 'invoice_no', 'taxable_value'] if f not in col_map]
        if missing:
            warnings.append(f"Expected columns not found: {', '.join(missing)}")

        records: List[Dict] = []
        for _, row in df.iterrows():
            rec: Dict = {}
            for std, orig in col_map.items():
                val = row.get(orig)
                try:
                    if pd.isna(val):
                        val = None
                except TypeError:
                    pass
                rec[std] = val

            gstin_ok = bool(rec.get('gstin') and str(rec['gstin']).strip())
            inv_ok   = bool(rec.get('invoice_no') and str(rec['invoice_no']).strip())
            if not gstin_ok and not inv_ok:
                continue
            records.append(rec)

        return records, warnings

    except Exception as exc:
        return [], [f"Error parsing '{filepath}': {exc}"]


# ============================================================
#  SECTION 4 — EXCEL EXPORT
# ============================================================

_BORDER = Border(
    left=Side(style='thin',  color='DEE2E6'),
    right=Side(style='thin',  color='DEE2E6'),
    top=Side(style='thin',   color='DEE2E6'),
    bottom=Side(style='thin', color='DEE2E6'),
)
_HEADER_FILL = PatternFill('solid', fgColor='212529')
_HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)
_STATUS_FILLS = {
    'MATCHED':   PatternFill('solid', fgColor='C8E6C9'),   # light green
    'MISMATCH':  PatternFill('solid', fgColor='FFD0A0'),   # light orange
    'NOT IN 2B': PatternFill('solid', fgColor='FFCDD2'),   # light red
}


def _write_header(ws, headers: List[str]) -> None:
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill      = _HEADER_FILL
        cell.font      = _HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border    = _BORDER
    ws.row_dimensions[1].height = 20


def _auto_width(ws) -> None:
    for col in ws.columns:
        max_len = max((len(str(c.value)) if c.value else 0) for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 4, 40)


def _mmmyy_to_date(s) -> Optional[datetime]:
    """'Jan26'  →  datetime(2026, 1, 1)  for Excel date maths."""
    if not s:
        return None
    try:
        return datetime.strptime(str(s).strip(), "%b%y")
    except ValueError:
        return None


def export_to_excel(
    results:           List[Dict],
    gstr2b_records:    List[Dict],
    monthly_breakdown: List[Dict],
    summary:           Dict,
    label:             str,
    output_path:       str,
) -> None:
    """
    Write 3-sheet Excel workbook to output_path.

    Sheet 1  Reconciliation Results
             ├─ Static row fills (shows colour immediately on open)
             ├─ Conditional formatting (row colour updates when Status is edited)
             └─ Match Month = live formula  MAX(PR Month, 2B Month)  when Status=MATCHED

    Sheet 2  Monthly Summary
    Sheet 3  KPI Summary
    """
    wb  = openpyxl.Workbook()

    # ── SHEET 1 : Reconciliation Results ───────────────────────────────────
    ws1 = wb.active
    ws1.title         = "Reconciliation Results"
    ws1.freeze_panes  = "A2"

    # Column layout  A-T  (1-20)
    # A  GSTIN            B  Supplier Name      C  Invoice No       D  Invoice Date
    # E  Taxable Value    F  CGST               G  SGST             H  IGST
    # I  PR Month*        J  Status             K  Match Month*     L  Difference Remark
    # M  Duplicate Flag   N  2B Invoice No      O  2B Invoice Date  P  2B Taxable
    # Q  2B CGST          R  2B SGST            S  2B IGST          T  2B Month*
    # (* date-valued / formula)

    MONTH_FMT  = "Mmm-YY"
    STATUS_COL = "J"     # col 10
    PR_MON_COL = "I"     # col  9
    B2_MON_COL = "T"     # col 20
    NUM_COLS   = 20

    _write_header(ws1, [
        'GSTIN', 'Supplier Name', 'Invoice No', 'Invoice Date',
        'Taxable Value', 'CGST', 'SGST', 'IGST', 'PR Month',
        'Status', 'Match Month', 'Difference Remark', 'Duplicate Flag',
        '2B Invoice No', '2B Invoice Date', '2B Taxable',
        '2B CGST', '2B SGST', '2B IGST', '2B Month',
    ])

    for row_num, r in enumerate(results, 2):
        pr_month_dt  = _mmmyy_to_date(r.get('pr_month'))
        b2_month_dt  = _mmmyy_to_date(r.get('matched_2b_month'))
        static_fill  = _STATUS_FILLS.get(r.get('status', ''))

        plain = [
            (1,  r.get('gstin', ''),                          'left',   None),
            (2,  r.get('supplier_name', ''),                  'left',   None),
            (3,  r.get('invoice_no', ''),                     'left',   None),
            (4,  r.get('invoice_date', ''),                   'left',   None),
            (5,  r.get('taxable_value', 0),                   'right',  None),
            (6,  r.get('cgst', 0),                            'right',  None),
            (7,  r.get('sgst', 0),                            'right',  None),
            (8,  r.get('igst', 0),                            'right',  None),
            (9,  pr_month_dt,                                 'center', MONTH_FMT),
            (10, r.get('status', ''),                         'center', None),
            (12, r.get('difference_remark', ''),              'left',   None),
            (13, 'Yes' if r.get('duplicate_flag') else 'No',  'center', None),
            (14, r.get('matched_2b_invoice_no', ''),          'left',   None),
            (15, r.get('matched_2b_invoice_date', ''),        'left',   None),
            (16, r.get('matched_2b_taxable_value', 0),        'right',  None),
            (17, r.get('matched_2b_cgst', 0),                 'right',  None),
            (18, r.get('matched_2b_sgst', 0),                 'right',  None),
            (19, r.get('matched_2b_igst', 0),                 'right',  None),
            (20, b2_month_dt,                                 'center', MONTH_FMT),
        ]

        for col, val, align, num_fmt in plain:
            cell            = ws1.cell(row=row_num, column=col, value=val)
            cell.border     = _BORDER
            cell.alignment  = Alignment(vertical='center', horizontal=align)
            if num_fmt:
                cell.number_format = num_fmt
            if static_fill:                          # static colour (visible on open)
                cell.fill = static_fill

        # Match Month — live Excel formula
        formula = (
            f'=IF(AND(${STATUS_COL}{row_num}="MATCHED",'
            f'MAX(${PR_MON_COL}{row_num},${B2_MON_COL}{row_num})>0),'
            f'MAX(${PR_MON_COL}{row_num},${B2_MON_COL}{row_num}),"")'
        )
        mc               = ws1.cell(row=row_num, column=11, value=formula)
        mc.number_format = MONTH_FMT
        mc.border        = _BORDER
        mc.alignment     = Alignment(vertical='center', horizontal='center')
        if static_fill:
            mc.fill = static_fill

    # Conditional formatting — entire row recolours when user edits Status cell
    if results:
        last_row  = len(results) + 1
        data_rng  = f"A2:{get_column_letter(NUM_COLS)}{last_row}"

        ws1.conditional_formatting.add(data_rng, FormulaRule(
            formula=[f'${STATUS_COL}2="MATCHED"'],
            fill=PatternFill('solid', fgColor='C8E6C9'),
            font=Font(color='000000')))
        ws1.conditional_formatting.add(data_rng, FormulaRule(
            formula=[f'${STATUS_COL}2="MISMATCH"'],
            fill=PatternFill('solid', fgColor='FFD0A0'),
            font=Font(color='000000')))
        ws1.conditional_formatting.add(data_rng, FormulaRule(
            formula=[f'${STATUS_COL}2="NOT IN 2B"'],
            fill=PatternFill('solid', fgColor='FFCDD2'),
            font=Font(color='000000')))

        # Tooltip on Status header
        try:
            from openpyxl.comments import Comment
            ws1['J1'].comment = Comment(
                "Edit this column to MATCHED / MISMATCH / NOT IN 2B.\n"
                "Row colour and Match Month update automatically.",
                "GST Recon",
            )
        except Exception:
            pass

    _auto_width(ws1)

    # ── SHEET 2 : Monthly Summary ───────────────────────────────────────────
    ws2               = wb.create_sheet("Monthly Summary")
    ws2.freeze_panes  = "A2"
    _write_header(ws2, [
        'Month', 'PR Taxable', 'PR CGST', 'PR SGST', 'PR IGST', 'PR Total ITC',
        '2B Taxable', '2B CGST', '2B SGST', '2B IGST', '2B Total ITC',
        'Diff Taxable', 'Diff Total ITC',
    ])
    for row_num, m in enumerate(monthly_breakdown, 2):
        vals = [
            m.get('month', ''),
            m.get('pr_taxable', 0), m.get('pr_cgst', 0),
            m.get('pr_sgst', 0),   m.get('pr_igst', 0),  m.get('pr_total_itc', 0),
            m.get('b2_taxable', 0), m.get('b2_cgst', 0),
            m.get('b2_sgst', 0),   m.get('b2_igst', 0),  m.get('b2_total_itc', 0),
            m.get('diff_taxable', 0), m.get('diff_total_itc', 0),
        ]
        for col, val in enumerate(vals, 1):
            cell            = ws2.cell(row=row_num, column=col, value=val)
            cell.border     = _BORDER
            cell.alignment  = Alignment(vertical='center',
                                        horizontal='right' if col > 1 else 'left')
    _auto_width(ws2)

    # ── SHEET 3 : KPI Summary ──────────────────────────────────────────────
    ws3 = wb.create_sheet("KPI Summary")
    _write_header(ws3, ['Metric', 'Value'])
    kpis = [
        ('Session Label',             label),
        ('Run Date',                  datetime.now().strftime('%d-%b-%Y %H:%M')),
        ('', ''),
        ('Total PR Records',          summary['total_pr_records']),
        ('Total 2B Records',          summary['total_2b_records']),
        ('', ''),
        ('Matched Count',             summary['matched_count']),
        ('Mismatch Count',            summary['mismatch_count']),
        ('Not in 2B Count',           summary['not_in_2b_count']),
        ('', ''),
        ('Total ITC as per PR (Rs)',  summary['total_pr_itc']),
        ('Total ITC as per 2B (Rs)',  summary['total_2b_itc']),
        ('Eligible ITC (Rs)',         summary['eligible_itc']),
        ('Blocked ITC (Rs)',          summary['blocked_itc']),
        ('Mismatch Amount (Rs)',      summary['mismatch_amount']),
        ('Not in 2B Amount (Rs)',     summary['not_in_2b_amount']),
    ]
    for row_num, (metric, value) in enumerate(kpis, 2):
        c1 = ws3.cell(row=row_num, column=1, value=metric)
        c2 = ws3.cell(row=row_num, column=2, value=value)
        if metric:
            c1.border = _BORDER
            c2.border = _BORDER
            c1.font   = Font(bold=True) if metric in ('Session Label', 'Run Date') else Font()
    _auto_width(ws3)

    wb.save(output_path)


# ============================================================
#  SECTION 5 — MAIN
# ============================================================

def print_summary(summary: Dict, label: str) -> None:
    sep = "-" * 52
    print("=" * 50)
    print(f"  GST RECONCILIATION — {label}")
    print("=" * 60)
    print(f"  PR Records           : {summary['total_pr_records']:>10,}")
    print(f"  2B Records           : {summary['total_2b_records']:>10,}")
    print(sep)
    print(f"  MATCHED              : {summary['matched_count']:>10,}")
    print(f"  MISMATCH             : {summary['mismatch_count']:>10,}")
    print(f"  NOT IN 2B            : {summary['not_in_2b_count']:>10,}")
    print(sep)
    print(f"  Total ITC (PR)  Rs   : {summary['total_pr_itc']:>14,.2f}")
    print(f"  Total ITC (2B)  Rs   : {summary['total_2b_itc']:>14,.2f}")
    print(f"  Eligible ITC    Rs   : {summary['eligible_itc']:>14,.2f}")
    print(f"  Blocked ITC     Rs   : {summary['blocked_itc']:>14,.2f}")
    print(f"  Mismatch Amount Rs   : {summary['mismatch_amount']:>14,.2f}")
    print(sep)


def main():
    parser = argparse.ArgumentParser(
        description="GST GSTR-2B vs Purchase Register Reconciliation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("pr_file",     help="Purchase Register file (.xlsx / .xls / .csv)")
    parser.add_argument("gstr2b_file", help="GSTR-2B file (.xlsx / .xls / .csv)")
    parser.add_argument("-o", "--output", default="reconciliation_output.xlsx",
                        help="Output Excel file (default: reconciliation_output.xlsx)")
    parser.add_argument("-l", "--label",
                        default=f"Reconciliation {datetime.now().strftime('%d-%b-%Y')}",
                        help="Session label written to KPI sheet")
    args = parser.parse_args()

    # ── Parse input files ──────────────────────────────────────────────────
    print(f"\n[1/4] Parsing Purchase Register  : {args.pr_file}")
    pr_records, pr_warns = parse_excel_file(args.pr_file)
    for w in pr_warns:
        print(f"      WARNING: {w}")
    if not pr_records:
        print("ERROR: No valid records found in PR file. Aborting.")
        sys.exit(1)
    print(f"      {len(pr_records):,} records loaded.")

    print(f"[2/4] Parsing GSTR-2B            : {args.gstr2b_file}")
    gs_records, gs_warns = parse_excel_file(args.gstr2b_file)
    for w in gs_warns:
        print(f"      WARNING: {w}")
    if not gs_records:
        print("ERROR: No valid records found in GSTR-2B file. Aborting.")
        sys.exit(1)
    print(f"      {len(gs_records):,} records loaded.")

    # ── Run reconciliation ────────────────────────────────────────────────
    print(f"[3/4] Running reconciliation …")
    import time
    t0      = time.time()
    results = run_reconciliation(pr_records, gs_records)
    elapsed = time.time() - t0
    print(f"      Done in {elapsed:.2f}s.")

    summary  = compute_summary(pr_records, gs_records, results)
    monthly  = compute_monthly_breakdown(pr_records, gs_records)

    print_summary(summary, args.label)

    # ── Export ────────────────────────────────────────────────────────────
    print(f"[4/4] Exporting Excel workbook …")
    export_to_excel(results, gs_records, monthly, summary, args.label, args.output)
    print(f"\n  Output saved to: {os.path.abspath(args.output)}")
    print("  Sheets: 'Reconciliation Results'  |  'Monthly Summary'  |  'KPI Summary'")
    print("  Done.\n")


if __name__ == "__main__":
    main()
