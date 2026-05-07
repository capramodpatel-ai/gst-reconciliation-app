import React, { useState, useEffect, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useApp, API } from "../App";
import axios from "axios";
import {
  Download, Filter, ChevronLeft, ChevronRight, Loader2, CheckCircle2, AlertTriangle, XCircle,
} from "lucide-react";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const fmt = (n) =>
  n != null && n !== ""
    ? new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(n)
    : "—";

const fmtDate = (d) => (d ? new Date(d).toLocaleDateString("en-IN") : "—");

function StatusBadge({ status }) {
  const map = {
    MATCHED: "badge-matched",
    MISMATCH: "badge-mismatch",
    "NOT IN 2B": "badge-not-in-2b",
  };
  const icons = {
    MATCHED: <CheckCircle2 size={10} />,
    MISMATCH: <AlertTriangle size={10} />,
    "NOT IN 2B": <XCircle size={10} />,
  };
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-sm ${map[status] || ""}`}
    >
      {icons[status]}
      {status}
    </span>
  );
}

const PAGE_SIZE = 100;

export default function Reconciliation() {
  const { sessionId: urlSessionId } = useParams();
  const { activeClient } = useApp();
  const navigate = useNavigate();

  const [sessions, setSessions] = useState([]);
  const [selectedSession, setSelectedSession] = useState(urlSessionId || "");
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(false);

  // Filters
  const [filterStatus, setFilterStatus] = useState("ALL");
  const [filterVendor, setFilterVendor] = useState("ALL");
  const [filterMonth, setFilterMonth] = useState("ALL");
  const [page, setPage] = useState(1);

  // Load sessions list
  useEffect(() => {
    if (!activeClient) return;
    axios.get(`${API}/sessions/${activeClient.id}`).then(({ data }) => {
      setSessions(data);
      if (!urlSessionId && data.length > 0) {
        setSelectedSession(data[0].id);
      }
    });
  }, [activeClient, urlSessionId]);

  // Load session detail
  useEffect(() => {
    if (!selectedSession) return;
    setLoading(true);
    axios.get(`${API}/sessions/detail/${selectedSession}`).then(({ data }) => {
      setSession(data);
      setPage(1);
    }).catch(() => setSession(null))
      .finally(() => setLoading(false));
  }, [selectedSession]);

  const handleExport = async () => {
    const url = `${API}/export/${selectedSession}`;
    window.open(url, "_blank");
  };

  const results = session?.results || [];

  // Get unique vendors and months
  const vendors = ["ALL", ...new Set(results.map((r) => r.supplier_name).filter(Boolean))].sort();
  const months = ["ALL", ...new Set(results.map((r) => r.pr_month).filter(Boolean))].sort();

  const filtered = results.filter((r) => {
    if (filterStatus !== "ALL" && r.status !== filterStatus) return false;
    if (filterVendor !== "ALL" && r.supplier_name !== filterVendor) return false;
    if (filterMonth !== "ALL" && r.pr_month !== filterMonth) return false;
    return true;
  });

  const totalPages = Math.ceil(filtered.length / PAGE_SIZE);
  const paged = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const sm = session?.summary || {};

  if (!activeClient) {
    return (
      <div className="p-6 text-center text-sm text-[#868E96]">
        Select a client to view reconciliation results.
      </div>
    );
  }

  return (
    <div className="p-6 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#0A0A0A]" style={{ fontFamily: "Manrope" }}>
            Reconciliation Results
          </h1>
          {session && (
            <p className="text-sm text-[#495057] mt-0.5">
              {session.label} — {session.pr_count} PR · {session.gstr2b_count} 2B records
            </p>
          )}
        </div>
        <div className="flex gap-2">
          {selectedSession && (
            <button
              data-testid="export-excel-btn"
              onClick={handleExport}
              className="flex items-center gap-1.5 px-3 py-1.5 border border-[#E9ECEF] rounded-sm text-xs text-[#495057] hover:bg-[#F1F3F5] transition-colors"
            >
              <Download size={13} />
              Export Excel
            </button>
          )}
        </div>
      </div>

      {/* Session selector */}
      <div className="flex items-center gap-3">
        <span className="text-xs text-[#868E96]">Session:</span>
        <Select value={selectedSession} onValueChange={setSelectedSession}>
          <SelectTrigger className="h-8 w-72 text-xs border-[#E9ECEF] rounded-sm" data-testid="session-selector">
            <SelectValue placeholder="Select session…" />
          </SelectTrigger>
          <SelectContent>
            {sessions.map((s) => (
              <SelectItem key={s.id} value={s.id} className="text-xs">
                {s.label} ({s.pr_count} records)
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* Summary badges */}
      {session && (
        <div className="flex gap-3 flex-wrap">
          <span className="badge-matched text-xs px-3 py-1 rounded-sm font-medium">
            ✓ {sm.matched_count || 0} Matched
          </span>
          <span className="badge-mismatch text-xs px-3 py-1 rounded-sm font-medium">
            ⚠ {sm.mismatch_count || 0} Mismatch
          </span>
          <span className="badge-not-in-2b text-xs px-3 py-1 rounded-sm font-medium">
            ✗ {sm.not_in_2b_count || 0} Not in 2B
          </span>
          <span className="text-xs px-3 py-1 rounded-sm bg-[#F1F3F5] text-[#495057] font-medium tabular-nums">
            Eligible ITC: ₹{fmt(sm.eligible_itc)}
          </span>
          <span className="text-xs px-3 py-1 rounded-sm bg-red-50 text-red-700 font-medium tabular-nums">
            Blocked: ₹{fmt(sm.blocked_itc)}
          </span>
        </div>
      )}

      {/* Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <Filter size={13} className="text-[#868E96]" />
        <span className="text-xs text-[#868E96]">Filters:</span>
        <Select value={filterStatus} onValueChange={(v) => { setFilterStatus(v); setPage(1); }}>
          <SelectTrigger className="h-7 w-36 text-xs border-[#E9ECEF] rounded-sm" data-testid="filter-status">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="ALL" className="text-xs">All Status</SelectItem>
            <SelectItem value="MATCHED" className="text-xs">Matched</SelectItem>
            <SelectItem value="MISMATCH" className="text-xs">Mismatch</SelectItem>
            <SelectItem value="NOT IN 2B" className="text-xs">Not in 2B</SelectItem>
          </SelectContent>
        </Select>
        <Select value={filterVendor} onValueChange={(v) => { setFilterVendor(v); setPage(1); }}>
          <SelectTrigger className="h-7 w-44 text-xs border-[#E9ECEF] rounded-sm" data-testid="filter-vendor">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {vendors.map((v) => (
              <SelectItem key={v} value={v} className="text-xs">{v === "ALL" ? "All Vendors" : v}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={filterMonth} onValueChange={(v) => { setFilterMonth(v); setPage(1); }}>
          <SelectTrigger className="h-7 w-32 text-xs border-[#E9ECEF] rounded-sm" data-testid="filter-month">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {months.map((m) => (
              <SelectItem key={m} value={m} className="text-xs">{m === "ALL" ? "All Months" : m}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <span className="text-xs text-[#868E96] ml-auto">
          {filtered.length} of {results.length} records
        </span>
      </div>

      {/* Table */}
      {loading ? (
        <div className="flex items-center justify-center py-20">
          <Loader2 size={20} className="animate-spin text-[#1C7ED6]" />
        </div>
      ) : paged.length === 0 ? (
        <div className="text-center py-16 text-sm text-[#868E96]">
          {results.length === 0 ? "No results. Select a session or upload files." : "No records match filters."}
        </div>
      ) : (
        <div className="bg-white border border-[#E9ECEF] rounded-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs data-table" data-testid="results-table">
              <thead>
                <tr className="bg-[#F8F9FA] border-b border-[#E9ECEF]">
                  <th className="text-left px-3 py-2.5 font-semibold text-[#495057] whitespace-nowrap">GSTIN</th>
                  <th className="text-left px-3 py-2.5 font-semibold text-[#495057] whitespace-nowrap">Supplier</th>
                  <th className="text-left px-3 py-2.5 font-semibold text-[#495057] whitespace-nowrap">Inv No</th>
                  <th className="text-left px-3 py-2.5 font-semibold text-[#495057] whitespace-nowrap">Inv Date</th>
                  <th className="text-right px-3 py-2.5 font-semibold text-[#495057] whitespace-nowrap">Taxable</th>
                  <th className="text-right px-3 py-2.5 font-semibold text-[#495057]">CGST</th>
                  <th className="text-right px-3 py-2.5 font-semibold text-[#495057]">SGST</th>
                  <th className="text-right px-3 py-2.5 font-semibold text-[#495057]">IGST</th>
                  <th className="text-left px-3 py-2.5 font-semibold text-[#495057]">PR Month</th>
                  <th className="text-center px-3 py-2.5 font-semibold text-[#495057]">Status</th>
                  <th className="text-left px-3 py-2.5 font-semibold text-[#495057] whitespace-nowrap">Match Month</th>
                  <th className="text-left px-3 py-2.5 font-semibold text-[#495057] whitespace-nowrap">Difference Remark</th>
                  <th className="text-center px-3 py-2.5 font-semibold text-[#495057]">Dup</th>
                </tr>
              </thead>
              <tbody>
                {paged.map((r, i) => (
                  <tr key={i} className="border-b border-[#F1F3F5]">
                    <td className="px-3 py-2 font-mono text-[#495057] whitespace-nowrap">{r.gstin || "—"}</td>
                    <td className="px-3 py-2 text-[#0A0A0A] max-w-[140px] truncate" title={r.supplier_name}>
                      {r.supplier_name || "—"}
                    </td>
                    <td className="px-3 py-2 text-[#0A0A0A] font-mono">{r.invoice_no || "—"}</td>
                    <td className="px-3 py-2 text-[#495057] whitespace-nowrap">{fmtDate(r.invoice_date)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-[#0A0A0A]">{fmt(r.taxable_value)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-[#495057]">{fmt(r.cgst)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-[#495057]">{fmt(r.sgst)}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-[#495057]">{fmt(r.igst)}</td>
                    <td className="px-3 py-2 text-[#495057]">{r.pr_month || "—"}</td>
                    <td className="px-3 py-2 text-center whitespace-nowrap">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-3 py-2 text-[#2B8A3E] font-medium tabular-nums">
                      {r.match_month || "—"}
                    </td>
                    <td className="px-3 py-2 text-[#495057] max-w-[200px]" title={r.difference_remark}>
                      {r.difference_remark || "—"}
                    </td>
                    <td className="px-3 py-2 text-center">
                      {r.duplicate_flag && (
                        <span className="text-xs bg-orange-100 text-orange-700 px-1.5 py-0.5 rounded-sm font-medium">DUP</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between px-4 py-3 border-t border-[#E9ECEF]">
              <span className="text-xs text-[#868E96]">
                Page {page} of {totalPages} ({filtered.length} records)
              </span>
              <div className="flex gap-1">
                <button
                  data-testid="prev-page-btn"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="p-1.5 border border-[#E9ECEF] rounded-sm disabled:opacity-40 hover:bg-[#F1F3F5]"
                >
                  <ChevronLeft size={12} />
                </button>
                <button
                  data-testid="next-page-btn"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                  className="p-1.5 border border-[#E9ECEF] rounded-sm disabled:opacity-40 hover:bg-[#F1F3F5]"
                >
                  <ChevronRight size={12} />
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
