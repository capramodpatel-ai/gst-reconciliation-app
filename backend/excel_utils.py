"""Excel parsing (PR / GSTR-2B uploads) and Excel export utilities."""
import re
import io
from typing import List, Dict, Tuple, Optional
from datetime import datetime

import pandas as pd
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import FormulaRule


# --------------------------------------------------------------------------- #
# Column alias mapping for flexible header detection
# --------------------------------------------------------------------------- #
_ALIASES: Dict[str, List[str]] = {
    'gstin': ['gstin', 'gstin ', 'gst', 'gst no', 'gstin no', 'supplier gstin', 'gstin number'],
    'supplier_name': ['supplier name', 'vendor name', 'party name', 'name', 'supplier', 'vendor'],
    'invoice_no': ['invoice no', 'invoice number', 'inv no', 'inv', 'bill no', 'bill number', 'invoice_no'],
    'invoice_date': ['invoice date', 'date', 'bill date', 'inv date', 'invoice_date'],
    'taxable_value': ['taxable value', 'taxable amt', 'taxable amount', 'value', 'basic value',
                      'taxable', 'taxable_value'],
    'cgst': ['cgst', 'cgst amount', 'central tax'],
    'sgst': ['sgst', 'sgst amount', 'state tax'],
    'igst': ['igst', 'igst amount', 'integrated tax'],
    'month': ['month', 'filing month', 'period', 'tax period'],
}


def _map_columns(cols: List[str]) -> Dict[str, str]:
    """Map original DataFrame column names → standard field names."""
    normalized = {str(c).strip().lower().replace('_', ' '): c for c in cols}
    mapping: Dict[str, str] = {}
    for std, aliases in _ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[std] = normalized[alias]
                break
    return mapping


def parse_excel(file_bytes: bytes, filename: str) -> Tuple[List[Dict], List[str]]:
    """Parse uploaded Excel/CSV file.

    Returns:
        (records, warnings)  – records is a list of dicts with standard field names.
    """
    warnings: List[str] = []
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'xlsx'

    try:
        if ext == 'csv':
            df = pd.read_csv(io.BytesIO(file_bytes))
        else:
            engine = 'xlrd' if ext == 'xls' else 'openpyxl'
            # Some .xls files are actually xlsx — try openpyxl as fallback
            try:
                xl = pd.ExcelFile(io.BytesIO(file_bytes), engine=engine)
            except Exception:
                fallback_engine = 'openpyxl' if engine == 'xlrd' else 'xlrd'
                try:
                    xl = pd.ExcelFile(io.BytesIO(file_bytes), engine=fallback_engine)
                except Exception as e2:
                    return [], [f"Cannot open '{filename}': {e2}"]
            sheet_names = xl.sheet_names

            # Score each sheet by how many standard columns it has
            best_df = None
            best_score = -1
            for sheet in sheet_names:
                try:
                    candidate = xl.parse(sheet)
                    candidate = candidate.dropna(how='all')
                    if candidate.empty:
                        continue
                    col_map = _map_columns(list(candidate.columns))
                    score = sum(1 for k in ['gstin', 'invoice_no', 'taxable_value', 'cgst', 'sgst', 'igst', 'month']
                                if k in col_map)
                    if score > best_score:
                        best_score = score
                        best_df = candidate
                except Exception:
                    continue

            if best_df is None:
                return [], [f"No readable sheet found in '{filename}'"]
            df = best_df

        df = df.dropna(how='all')

        col_map = _map_columns(list(df.columns))
        missing = [f for f in ['gstin', 'invoice_no', 'taxable_value'] if f not in col_map]
        if missing:
            warnings.append(f"Expected columns not found: {', '.join(missing)}")

        records: List[Dict] = []
        for _, row in df.iterrows():
            rec: Dict = {}
            for std, orig in col_map.items():
                val = row.get(orig)
                # Convert pandas NA / NaT / nan to None
                try:
                    if pd.isna(val):
                        val = None
                except TypeError:
                    pass
                rec[std] = val

            # Skip rows with no GSTIN and no invoice no
            gstin_ok = bool(rec.get('gstin') and str(rec['gstin']).strip())
            inv_ok = bool(rec.get('invoice_no') and str(rec['invoice_no']).strip())
            if not gstin_ok and not inv_ok:
                continue

            records.append(rec)

        return records, warnings
    except Exception as exc:
        return [], [f"Error parsing file '{filename}': {exc}"]


# --------------------------------------------------------------------------- #
# Excel export
# --------------------------------------------------------------------------- #
_STATUS_FILLS = {
    'MATCHED':    PatternFill('solid', fgColor='C8E6C9'),   # light green
    'MISMATCH':   PatternFill('solid', fgColor='FFD0A0'),   # light orange
    'NOT IN 2B':  PatternFill('solid', fgColor='FFCDD2'),   # light red
}
_HEADER_FILL = PatternFill('solid', fgColor='212529')
_HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)
_BORDER = Border(
    left=Side(style='thin', color='DEE2E6'),
    right=Side(style='thin', color='DEE2E6'),
    top=Side(style='thin', color='DEE2E6'),
    bottom=Side(style='thin', color='DEE2E6'),
)


def _write_header(ws, headers: List[str]) -> None:
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = _BORDER
    ws.row_dimensions[1].height = 20


def _auto_width(ws) -> None:
    for col in ws.columns:
        max_len = max((len(str(c.value)) if c.value else 0) for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 4, 40)


def _mmmyy_to_date(s) -> Optional[datetime]:
    """Convert 'Jan26' string to first-day-of-month datetime for Excel date math."""
    if not s:
        return None
    try:
        return datetime.strptime(str(s).strip(), "%b%y")
    except ValueError:
        return None


def export_to_excel(session: Dict) -> bytes:
    """Build and return Excel workbook bytes for a reconciliation session.

    Sheet 1 features:
    - PR Month & 2B Month stored as real Excel dates (formatted Mmm-YY)
    - Match Month column = live formula: MAX(PR Month, 2B Month) when Status=MATCHED
    - Conditional formatting: entire row colour changes automatically when user
      edits the Status column (MATCHED=green, MISMATCH=orange, NOT IN 2B=red)
    """
    wb = openpyxl.Workbook()

    # ---- Sheet 1: Reconciliation Results ---------------------------------- #
    ws1 = wb.active
    ws1.title = "Reconciliation Results"
    ws1.freeze_panes = "A2"

    # Column positions (1-indexed):
    # A=1  GSTIN          B=2  Supplier Name   C=3  Invoice No    D=4  Invoice Date
    # E=5  Taxable Value  F=6  CGST            G=7  SGST          H=8  IGST
    # I=9  PR Month*      J=10 Status          K=11 Match Month*  L=12 Difference Remark
    # M=13 Duplicate Flag N=14 2B Invoice No   O=15 2B Inv Date   P=16 2B Taxable
    # Q=17 2B CGST        R=18 2B SGST         S=19 2B IGST       T=20 2B Month*
    # (* = date-valued with Mmm-YY format / formula)

    MONTH_FMT  = "Mmm-YY"
    STATUS_COL = "J"      # column 10
    PR_MON_COL = "I"      # column 9
    B2_MON_COL = "T"      # column 20
    MATCH_COL  = "K"      # column 11
    NUM_COLS   = 20       # A–T

    headers1 = [
        'GSTIN', 'Supplier Name', 'Invoice No', 'Invoice Date',
        'Taxable Value', 'CGST', 'SGST', 'IGST', 'PR Month',
        'Status', 'Match Month', 'Difference Remark', 'Duplicate Flag',
        '2B Invoice No', '2B Invoice Date', '2B Taxable',
        '2B CGST', '2B SGST', '2B IGST', '2B Month',
    ]
    _write_header(ws1, headers1)

    results = session.get('results', [])

    for row_num, r in enumerate(results, 2):
        pr_month_dt = _mmmyy_to_date(r.get('pr_month'))
        b2_month_dt = _mmmyy_to_date(r.get('matched_2b_month'))

        # ---- plain data cells -------------------------------------------- #
        plain = [
            (1,  r.get('gstin', ''),                           'left',   None),
            (2,  r.get('supplier_name', ''),                   'left',   None),
            (3,  r.get('invoice_no', ''),                      'left',   None),
            (4,  r.get('invoice_date', ''),                    'left',   None),
            (5,  r.get('taxable_value', 0),                    'right',  None),
            (6,  r.get('cgst', 0),                             'right',  None),
            (7,  r.get('sgst', 0),                             'right',  None),
            (8,  r.get('igst', 0),                             'right',  None),
            (9,  pr_month_dt,                                  'center', MONTH_FMT),  # real date
            (10, r.get('status', ''),                          'center', None),       # editable
            (12, r.get('difference_remark', ''),               'left',   None),
            (13, 'Yes' if r.get('duplicate_flag') else 'No',   'center', None),
            (14, r.get('matched_2b_invoice_no', ''),           'left',   None),
            (15, r.get('matched_2b_invoice_date', ''),         'left',   None),
            (16, r.get('matched_2b_taxable_value', 0),         'right',  None),
            (17, r.get('matched_2b_cgst', 0),                  'right',  None),
            (18, r.get('matched_2b_sgst', 0),                  'right',  None),
            (19, r.get('matched_2b_igst', 0),                  'right',  None),
            (20, b2_month_dt,                                  'center', MONTH_FMT),  # real date
        ]
        for col, val, align, num_fmt in plain:
            cell = ws1.cell(row=row_num, column=col, value=val)
            cell.border = _BORDER
            cell.alignment = Alignment(vertical='center', horizontal=align)
            if num_fmt:
                cell.number_format = num_fmt
            # Static fill based on current status (shows color immediately on file open)
            static_fill = _STATUS_FILLS.get(r.get('status', ''))
            if static_fill:
                cell.fill = static_fill

        # ---- Match Month — live formula ----------------------------------- #
        # Logic: if Status=MATCHED AND at least one month exists → MAX(PR Month, 2B Month)
        # Because months are real dates, MAX() gives the later month automatically.
        formula = (
            f'=IF(AND(${STATUS_COL}{row_num}="MATCHED",'
            f'MAX(${PR_MON_COL}{row_num},${B2_MON_COL}{row_num})>0),'
            f'MAX(${PR_MON_COL}{row_num},${B2_MON_COL}{row_num}),"")'
        )
        mc = ws1.cell(row=row_num, column=11, value=formula)
        mc.number_format = MONTH_FMT
        mc.border = _BORDER
        mc.alignment = Alignment(vertical='center', horizontal='center')
        static_fill = _STATUS_FILLS.get(r.get('status', ''))
        if static_fill:
            mc.fill = static_fill

    # ---- Conditional formatting: ENTIRE ROW colour = f(Status column) ---- #
    if results:
        last_row  = len(results) + 1
        data_rng  = f"A2:{get_column_letter(NUM_COLS)}{last_row}"

        # Priority order matters — first rule wins; MATCHED is most specific, so first
        ws1.conditional_formatting.add(
            data_rng,
            FormulaRule(
                formula=[f'${STATUS_COL}2="MATCHED"'],
                fill=PatternFill('solid', fgColor='C8E6C9'),   # light green
                font=Font(color='000000'),
            ),
        )
        ws1.conditional_formatting.add(
            data_rng,
            FormulaRule(
                formula=[f'${STATUS_COL}2="MISMATCH"'],
                fill=PatternFill('solid', fgColor='FFD0A0'),   # light orange
                font=Font(color='000000'),
            ),
        )
        ws1.conditional_formatting.add(
            data_rng,
            FormulaRule(
                formula=[f'${STATUS_COL}2="NOT IN 2B"'],
                fill=PatternFill('solid', fgColor='FFCDD2'),   # light red
                font=Font(color='000000'),
            ),
        )

    # Add a small note in the header row comment to guide users
    ws1['J1'].comment = None  # clear any existing
    try:
        from openpyxl.comments import Comment
        comment = Comment(
            "Edit this column to MATCHED / MISMATCH / NOT IN 2B.\n"
            "Row colour and Match Month update automatically.",
            "GST Recon"
        )
        comment.width = 260
        comment.height = 60
        ws1['J1'].comment = comment
    except Exception:
        pass

    _auto_width(ws1)

    # ---- Sheet 2: Monthly Summary ----------------------------------------- #
    ws2 = wb.create_sheet("Monthly Summary")
    ws2.freeze_panes = "A2"
    headers2 = [
        'Month', 'PR Taxable', 'PR CGST', 'PR SGST', 'PR IGST', 'PR Total ITC',
        '2B Taxable', '2B CGST', '2B SGST', '2B IGST', '2B Total ITC',
        'Diff Taxable', 'Diff Total ITC',
    ]
    _write_header(ws2, headers2)
    for row_num, m in enumerate(session.get('monthly_breakdown', []), 2):
        vals = [
            m.get('month', ''),
            m.get('pr_taxable', 0), m.get('pr_cgst', 0),
            m.get('pr_sgst', 0), m.get('pr_igst', 0), m.get('pr_total_itc', 0),
            m.get('b2_taxable', 0), m.get('b2_cgst', 0),
            m.get('b2_sgst', 0), m.get('b2_igst', 0), m.get('b2_total_itc', 0),
            m.get('diff_taxable', 0), m.get('diff_total_itc', 0),
        ]
        for col, val in enumerate(vals, 1):
            cell = ws2.cell(row=row_num, column=col, value=val)
            cell.border = _BORDER
            cell.alignment = Alignment(vertical='center',
                                       horizontal='right' if col > 1 else 'left')
    _auto_width(ws2)

    # ---- Sheet 3: GSTR-2B Raw Data ---------------------------------------- #
    ws3 = wb.create_sheet("GSTR-2B Data")
    ws3.freeze_panes = "A2"
    headers3 = ['GSTIN', 'Supplier Name', 'Invoice No', 'Invoice Date',
                'Taxable Value', 'CGST', 'SGST', 'IGST', 'Month']
    _write_header(ws3, headers3)
    for row_num, r in enumerate(session.get('gstr2b_records', []), 2):
        from reconciliation import parse_date, parse_month, format_month_label, parse_amount
        dt = parse_date(r.get('invoice_date'))
        mt = parse_month(r.get('month'))
        vals = [
            str(r.get('gstin', '')).strip(),
            str(r.get('supplier_name', '')).strip() if r.get('supplier_name') else '',
            str(r.get('invoice_no', '')).strip() if r.get('invoice_no') else '',
            dt.strftime('%Y-%m-%d') if dt else str(r.get('invoice_date', '')),
            parse_amount(r.get('taxable_value')),
            parse_amount(r.get('cgst')),
            parse_amount(r.get('sgst')),
            parse_amount(r.get('igst')),
            format_month_label(mt) if mt else str(r.get('month', '')),
        ]
        for col, val in enumerate(vals, 1):
            cell = ws3.cell(row=row_num, column=col, value=val)
            cell.border = _BORDER
    _auto_width(ws3)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()
