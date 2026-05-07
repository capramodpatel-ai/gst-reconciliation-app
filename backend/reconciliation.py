"""Core GST reconciliation engine: fuzzy matching, status classification, ITC computation.
   Optimized for large datasets using vectorized rapidfuzz operations.
"""
from rapidfuzz import fuzz, process as rfprocess
from datetime import datetime
import re
from typing import List, Dict, Optional, Set
from collections import Counter


MATCH_THRESHOLD = 60  # minimum overall score to consider a candidate


def normalize_invoice_no(inv) -> str:
    """Strip prefixes, separators, leading zeros from invoice number."""
    if inv is None:
        return ""
    s = str(inv).strip().lower()
    # Remove common prefixes like INV-, BILL-, NO., etc.
    s = re.sub(r'^(invoice|inv|bill|b|no|#)\s*[-/]?\s*', '', s, flags=re.IGNORECASE)
    # Remove separators
    s = re.sub(r'[-/\s_]', '', s)
    # Strip leading zeros but keep at least one char
    s = s.lstrip('0') or '0'
    return s


def parse_date(val) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(hour=0, minute=0, second=0, microsecond=0)
    s = str(val).strip()
    for fmt in ['%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d', '%m/%d/%Y',
                '%d-%b-%Y', '%d/%b/%Y', '%Y-%m-%dT%H:%M:%S']:
        try:
            return datetime.strptime(s, fmt).replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError:
            pass
    return None


def parse_month(val) -> Optional[datetime]:
    """Parse any month representation to first-day-of-month datetime."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    s = str(val).strip()
    for fmt in ['%b%y', '%b-%y', '%b %y', '%B %Y', '%m/%Y', '%Y-%m',
                '%b%Y', '%b-%Y', '%B%Y']:
        try:
            return datetime.strptime(s, fmt).replace(day=1)
        except ValueError:
            pass
    # Try full date and extract month
    d = parse_date(val)
    if d:
        return d.replace(day=1)
    return None


def format_month_label(dt: datetime) -> str:
    """Format datetime as mmmyy, e.g., Feb26."""
    return dt.strftime('%b%y')


def month_sort_key(dt: Optional[datetime]) -> int:
    if dt is None:
        return 0
    return dt.year * 100 + dt.month


def parse_amount(val) -> float:
    if val is None:
        return 0.0
    try:
        return round(float(str(val).replace(',', '')), 2)
    except (ValueError, TypeError):
        return 0.0


def similarity_score(pr: Dict, gs: Dict) -> float:
    """Compute weighted similarity score 0–100 between a PR and GSTR-2B record."""
    # Invoice number score (40%)
    pr_inv = normalize_invoice_no(pr.get('invoice_no'))
    gs_inv = normalize_invoice_no(gs.get('invoice_no'))
    inv_score = fuzz.ratio(pr_inv, gs_inv) if (pr_inv and gs_inv) else 0

    # Invoice date score (20%)
    pr_dt = parse_date(pr.get('invoice_date'))
    gs_dt = parse_date(gs.get('invoice_date'))
    if pr_dt and gs_dt:
        delta = abs((pr_dt - gs_dt).days)
        date_score = 100 if delta == 0 else (60 if delta <= 7 else (30 if delta <= 30 else 0))
    else:
        date_score = 50

    # Taxable value score (30%)
    pr_val = parse_amount(pr.get('taxable_value'))
    gs_val = parse_amount(gs.get('taxable_value'))
    if pr_val > 0 and gs_val > 0:
        pct = abs(pr_val - gs_val) / max(pr_val, gs_val)
        val_score = 100 if pct == 0 else (80 if pct < 0.01 else (40 if pct < 0.1 else 0))
    else:
        val_score = 50

    # Tax amounts score (10%)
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
    pr_inv = normalize_invoice_no(pr.get('invoice_no'))
    gs_inv = normalize_invoice_no(gs.get('invoice_no'))
    if fuzz.ratio(pr_inv, gs_inv) < 90:
        remarks.append("Invoice No mismatch")

    pr_dt = parse_date(pr.get('invoice_date'))
    gs_dt = parse_date(gs.get('invoice_date'))
    if pr_dt and gs_dt and pr_dt != gs_dt:
        remarks.append("Date mismatch")

    if abs(parse_amount(pr.get('taxable_value')) - parse_amount(gs.get('taxable_value'))) > 0.5:
        remarks.append("Taxable mismatch")
    if abs(parse_amount(pr.get('cgst')) - parse_amount(gs.get('cgst'))) > 0.5:
        remarks.append("CGST mismatch")
    if abs(parse_amount(pr.get('sgst')) - parse_amount(gs.get('sgst'))) > 0.5:
        remarks.append("SGST mismatch")
    if abs(parse_amount(pr.get('igst')) - parse_amount(gs.get('igst'))) > 0.5:
        remarks.append("IGST mismatch")
    return remarks


def detect_duplicates(records: List[Dict]) -> Set[int]:
    """Return set of record indices that share the same key (GSTIN|InvNo|Value)."""
    keys = []
    for r in records:
        gstin = str(r.get('gstin', '')).strip().upper()
        inv = str(r.get('invoice_no', '')).strip().lower()
        val = str(round(parse_amount(r.get('taxable_value', 0))))
        keys.append(f"{gstin}|{inv}|{val}")
    counts = Counter(keys)
    return {i for i, k in enumerate(keys) if counts[k] > 1}


def _safe_str(val) -> Optional[str]:
    return str(val).strip() if val is not None and str(val).strip() else None


def run_reconciliation(pr_records: List[Dict], gstr2b_records: List[Dict]) -> List[Dict]:
    """Main reconciliation: match PR to GSTR-2B, classify, compute remarks.
    
    Optimized for large datasets:
    - Groups by GSTIN first (reduces search space dramatically)
    - Uses vectorized rapidfuzz.process.extractOne for invoice number pre-filtering
    - Full scoring only on top invoice number candidates (up to 5)
    """
    # Index GSTR-2B by GSTIN
    gstr2b_by_gstin: Dict[str, List] = {}
    for i, r in enumerate(gstr2b_records):
        gstin = str(r.get('gstin', '')).strip().upper()
        gstr2b_by_gstin.setdefault(gstin, []).append((i, r))

    # Pre-compute normalized invoice numbers per GSTIN group (for vectorized matching)
    gstr2b_inv_cache: Dict[str, List] = {}
    for gstin, group in gstr2b_by_gstin.items():
        gstr2b_inv_cache[gstin] = [normalize_invoice_no(r.get('invoice_no')) for _, r in group]

    pr_dupes = detect_duplicates(pr_records)
    gstr2b_dupes = detect_duplicates(gstr2b_records)

    results = []

    for pr_idx, pr in enumerate(pr_records):
        pr_gstin = str(pr.get('gstin', '')).strip().upper()
        candidates = gstr2b_by_gstin.get(pr_gstin, [])

        best_score, best_gs_idx, best_gs = -1, None, None

        if candidates:
            pr_inv_norm = normalize_invoice_no(pr.get('invoice_no'))
            gs_invs_norm = gstr2b_inv_cache.get(pr_gstin, [])

            # Fast pre-filter: use vectorized rapidfuzz to find top candidates by invoice number
            if pr_inv_norm and gs_invs_norm:
                # Get top-5 invoice number matches (vectorized C extension, very fast)
                top_matches = rfprocess.extract(
                    pr_inv_norm, gs_invs_norm,
                    scorer=fuzz.ratio, limit=5, score_cutoff=0
                )
                # top_matches = [(string, score, index_in_gs_invs_norm), ...]
                shortlist = [candidates[m[2]] for m in top_matches]
            else:
                # No invoice number to compare — use all candidates
                shortlist = candidates[:50]  # cap at 50 to avoid extreme slowness

            for gs_idx, gs in shortlist:
                score = similarity_score(pr, gs)
                if score > best_score:
                    best_score, best_gs_idx, best_gs = score, gs_idx, gs

        pr_month_dt = parse_month(pr.get('month'))
        pr_month_str = format_month_label(pr_month_dt) if pr_month_dt else None
        pr_dt = parse_date(pr.get('invoice_date'))

        row: Dict = {
            'row_idx': pr_idx,
            'gstin': _safe_str(pr.get('gstin')),
            'supplier_name': _safe_str(pr.get('supplier_name')),
            'invoice_no': _safe_str(pr.get('invoice_no')),
            'invoice_date': pr_dt.strftime('%Y-%m-%d') if pr_dt else None,
            'taxable_value': parse_amount(pr.get('taxable_value')),
            'cgst': parse_amount(pr.get('cgst')),
            'sgst': parse_amount(pr.get('sgst')),
            'igst': parse_amount(pr.get('igst')),
            'pr_month': pr_month_str,
            'duplicate_flag': pr_idx in pr_dupes,
            'matched_2b_gstin': None,
            'matched_2b_invoice_no': None,
            'matched_2b_invoice_date': None,
            'matched_2b_taxable_value': 0.0,
            'matched_2b_cgst': 0.0,
            'matched_2b_sgst': 0.0,
            'matched_2b_igst': 0.0,
            'matched_2b_month': None,
        }

        dup_remarks = []
        if pr_idx in pr_dupes:
            dup_remarks.append("Duplicate in PR")

        if best_score >= MATCH_THRESHOLD and best_gs is not None:
            gs_dt = parse_date(best_gs.get('invoice_date'))
            gs_month_dt = parse_month(best_gs.get('month'))

            row.update({
                'matched_2b_gstin': _safe_str(best_gs.get('gstin')),
                'matched_2b_invoice_no': _safe_str(best_gs.get('invoice_no')),
                'matched_2b_invoice_date': gs_dt.strftime('%Y-%m-%d') if gs_dt else None,
                'matched_2b_taxable_value': parse_amount(best_gs.get('taxable_value')),
                'matched_2b_cgst': parse_amount(best_gs.get('cgst')),
                'matched_2b_sgst': parse_amount(best_gs.get('sgst')),
                'matched_2b_igst': parse_amount(best_gs.get('igst')),
                'matched_2b_month': format_month_label(gs_month_dt) if gs_month_dt else None,
            })

            if best_gs_idx in gstr2b_dupes:
                dup_remarks.append("Duplicate in 2B")

            remarks = get_diff_remarks(pr, best_gs)
            if not remarks:
                row['status'] = 'MATCHED'
                # Match Month = MAX(PR Month, 2B Month)
                if pr_month_dt and gs_month_dt:
                    max_dt = pr_month_dt if month_sort_key(pr_month_dt) >= month_sort_key(gs_month_dt) else gs_month_dt
                elif pr_month_dt:
                    max_dt = pr_month_dt
                elif gs_month_dt:
                    max_dt = gs_month_dt
                else:
                    max_dt = None
                row['match_month'] = format_month_label(max_dt) if max_dt else None
                row['difference_remark'] = ', '.join(dup_remarks) if dup_remarks else None
            else:
                row['status'] = 'MISMATCH'
                row['match_month'] = None
                row['difference_remark'] = ', '.join(remarks + dup_remarks)
        else:
            row['status'] = 'NOT IN 2B'
            row['match_month'] = None
            row['difference_remark'] = ', '.join(dup_remarks) if dup_remarks else None

        results.append(row)

    return results


def compute_summary(pr_records: List[Dict], gstr2b_records: List[Dict], results: List[Dict]) -> Dict:
    """Compute KPI summary from reconciliation results."""
    total_pr_itc = sum(parse_amount(r.get('cgst')) + parse_amount(r.get('sgst')) + parse_amount(r.get('igst'))
                       for r in pr_records)
    total_2b_itc = sum(parse_amount(r.get('cgst')) + parse_amount(r.get('sgst')) + parse_amount(r.get('igst'))
                       for r in gstr2b_records)

    eligible_itc = sum(r['cgst'] + r['sgst'] + r['igst']
                       for r in results if r['status'] == 'MATCHED')
    mismatch_itc = sum(r['cgst'] + r['sgst'] + r['igst']
                       for r in results if r['status'] == 'MISMATCH')
    not_in_2b_itc = sum(r['cgst'] + r['sgst'] + r['igst']
                        for r in results if r['status'] == 'NOT IN 2B')

    return {
        'total_pr_itc': round(total_pr_itc, 2),
        'total_2b_itc': round(total_2b_itc, 2),
        'eligible_itc': round(eligible_itc, 2),
        'blocked_itc': round(total_pr_itc - eligible_itc, 2),
        'mismatch_amount': round(mismatch_itc, 2),
        'not_in_2b_amount': round(not_in_2b_itc, 2),
        'matched_count': sum(1 for r in results if r['status'] == 'MATCHED'),
        'mismatch_count': sum(1 for r in results if r['status'] == 'MISMATCH'),
        'not_in_2b_count': sum(1 for r in results if r['status'] == 'NOT IN 2B'),
        'total_pr_records': len(pr_records),
        'total_2b_records': len(gstr2b_records),
    }


def compute_monthly_breakdown(pr_records: List[Dict], gstr2b_records: List[Dict]) -> List[Dict]:
    """Compute month-wise PR vs GSTR-2B ITC breakdown."""
    monthly: Dict[str, Dict] = {}

    for r in pr_records:
        dt = parse_month(r.get('month'))
        if not dt:
            continue
        key = format_month_label(dt)
        monthly.setdefault(key, {
            'month': key, 'sort_key': month_sort_key(dt),
            'pr_taxable': 0, 'pr_cgst': 0, 'pr_sgst': 0, 'pr_igst': 0,
            'b2_taxable': 0, 'b2_cgst': 0, 'b2_sgst': 0, 'b2_igst': 0,
        })
        monthly[key]['pr_taxable'] += parse_amount(r.get('taxable_value'))
        monthly[key]['pr_cgst'] += parse_amount(r.get('cgst'))
        monthly[key]['pr_sgst'] += parse_amount(r.get('sgst'))
        monthly[key]['pr_igst'] += parse_amount(r.get('igst'))

    for r in gstr2b_records:
        dt = parse_month(r.get('month'))
        if not dt:
            continue
        key = format_month_label(dt)
        monthly.setdefault(key, {
            'month': key, 'sort_key': month_sort_key(dt),
            'pr_taxable': 0, 'pr_cgst': 0, 'pr_sgst': 0, 'pr_igst': 0,
            'b2_taxable': 0, 'b2_cgst': 0, 'b2_sgst': 0, 'b2_igst': 0,
        })
        monthly[key]['b2_taxable'] += parse_amount(r.get('taxable_value'))
        monthly[key]['b2_cgst'] += parse_amount(r.get('cgst'))
        monthly[key]['b2_sgst'] += parse_amount(r.get('sgst'))
        monthly[key]['b2_igst'] += parse_amount(r.get('igst'))

    result = sorted(monthly.values(), key=lambda x: x['sort_key'])
    for m in result:
        m['pr_total_itc'] = round(m['pr_cgst'] + m['pr_sgst'] + m['pr_igst'], 2)
        m['b2_total_itc'] = round(m['b2_cgst'] + m['b2_sgst'] + m['b2_igst'], 2)
        m['diff_taxable'] = round(m['pr_taxable'] - m['b2_taxable'], 2)
        m['diff_total_itc'] = round(m['pr_total_itc'] - m['b2_total_itc'], 2)
        del m['sort_key']
    return result
