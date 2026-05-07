import React, { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { useApp, API } from "../App";
import axios from "axios";
import { ChevronDown, ChevronRight, Loader2 } from "lucide-react";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "../components/ui/select";

const fmt = (n) =>
  new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(n || 0);

function StatusDot({ status }) {
  const colors = { MATCHED: "bg-green-500", MISMATCH: "bg-orange-500", "NOT IN 2B": "bg-red-500" };
  return <span className={`inline-block w-2 h-2 rounded-full ${colors[status] || "bg-gray-300"}`} />;
}

export default function VendorReport() {
  const { activeClient } = useApp();
  const navigate = useNavigate();
  const [sessions, setSessions] = useState([]);
  const [selectedSession, setSelectedSession] = useState("");
  const [vendorData, setVendorData] = useState([]);
  const [expanded, setExpanded] = useState({});
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!activeClient) return;
    axios.get(`${API}/sessions/${activeClient.id}`).then(({ data }) => {
      setSessions(data);
      if (data.length > 0) setSelectedSession(data[0].id);
    });
  }, [activeClient]);

  useEffect(() => {
    if (!selectedSession) return;
    setLoading(true);
    axios.get(`${API}/sessions/detail/${selectedSession}`).then(({ data }) => {
      // Group results by supplier
      const groups = {};
      (data.results || []).forEach((r) => {
        const key = r.supplier_name || r.gstin || "Unknown";
        if (!groups[key]) {
          groups[key] = {
            supplier: key,
            gstin: r.gstin,
            matched: 0, mismatch: 0, not_in_2b: 0,
            pr_itc: 0, b2_itc: 0,
            records: [],
          };
        }
        const g = groups[key];
        if (r.status === "MATCHED") g.matched++;
        else if (r.status === "MISMATCH") g.mismatch++;
        else g.not_in_2b++;
        g.pr_itc += r.cgst + r.sgst + r.igst;
        g.b2_itc += r.matched_2b_cgst + r.matched_2b_sgst + r.matched_2b_igst;
        g.records.push(r);
      });
      const sorted = Object.values(groups).sort((a, b) => (b.mismatch + b.not_in_2b) - (a.mismatch + a.not_in_2b));
      setVendorData(sorted);
    }).catch(() => setVendorData([]))
      .finally(() => setLoading(false));
  }, [selectedSession]);

  const toggleExpand = (key) =>
    setExpanded((prev) => ({ ...prev, [key]: !prev[key] }));

  if (!activeClient)
    return <div className="p-6 text-sm text-[#868E96]">Select a client to view vendor report.</div>;

  return (
    <div className="p-6 space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-[#0A0A0A]" style={{ fontFamily: "Manrope" }}>Vendor Report</h1>
        <p className="text-sm text-[#495057] mt-0.5">Vendor-wise ITC and mismatch analysis</p>
      </div>

      {/* Session selector */}
      <div className="flex items-center gap-3">
        <span className="text-xs text-[#868E96]">Session:</span>
        <Select value={selectedSession} onValueChange={setSelectedSession}>
          <SelectTrigger className="h-8 w-72 text-xs border-[#E9ECEF] rounded-sm" data-testid="vendor-session-selector">
            <SelectValue placeholder="Select session…" />
          </SelectTrigger>
          <SelectContent>
            {sessions.map((s) => (
              <SelectItem key={s.id} value={s.id} className="text-xs">{s.label}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-20">
          <Loader2 size={20} className="animate-spin text-[#1C7ED6]" />
        </div>
      ) : vendorData.length === 0 ? (
        <div className="text-center py-16 text-sm text-[#868E96]">
          No data. Select a session with reconciliation results.
        </div>
      ) : (
        <div className="bg-white border border-[#E9ECEF] rounded-sm overflow-hidden">
          <table className="w-full text-xs data-table">
            <thead>
              <tr className="bg-[#F8F9FA] border-b border-[#E9ECEF]">
                <th className="text-left px-4 py-2.5 font-semibold text-[#495057]">Supplier</th>
                <th className="text-left px-4 py-2.5 font-semibold text-[#495057]">GSTIN</th>
                <th className="text-center px-4 py-2.5 font-semibold text-[#495057]">Total</th>
                <th className="text-center px-4 py-2.5 font-semibold text-green-700">Matched</th>
                <th className="text-center px-4 py-2.5 font-semibold text-orange-600">Mismatch</th>
                <th className="text-center px-4 py-2.5 font-semibold text-red-600">Not in 2B</th>
                <th className="text-right px-4 py-2.5 font-semibold text-[#1C7ED6]">PR ITC</th>
                <th className="text-right px-4 py-2.5 font-semibold text-[#2B8A3E]">2B ITC</th>
                <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">Diff ITC</th>
                <th className="px-4 py-2.5" />
              </tr>
            </thead>
            <tbody>
              {vendorData.map((v) => {
                const total = v.matched + v.mismatch + v.not_in_2b;
                const diff = v.pr_itc - v.b2_itc;
                const isExpanded = expanded[v.supplier];
                return (
                  <React.Fragment key={v.supplier}>
                    <tr className="border-b border-[#F1F3F5]">
                      <td className="px-4 py-2.5 font-medium text-[#0A0A0A] max-w-[160px] truncate" title={v.supplier}>
                        {v.supplier}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#495057] text-xs">{v.gstin || "—"}</td>
                      <td className="px-4 py-2.5 text-center tabular-nums font-semibold">{total}</td>
                      <td className="px-4 py-2.5 text-center">
                        <span className="text-green-700 font-medium tabular-nums">{v.matched}</span>
                      </td>
                      <td className="px-4 py-2.5 text-center">
                        <span className={`font-medium tabular-nums ${v.mismatch > 0 ? "text-orange-600" : "text-[#868E96]"}`}>
                          {v.mismatch}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-center">
                        <span className={`font-medium tabular-nums ${v.not_in_2b > 0 ? "text-red-600" : "text-[#868E96]"}`}>
                          {v.not_in_2b}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-[#1C7ED6] font-medium">
                        ₹{fmt(v.pr_itc)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-[#2B8A3E] font-medium">
                        ₹{fmt(v.b2_itc)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums font-medium">
                        <span className={diff === 0 ? "text-[#868E96]" : diff > 0 ? "text-[#C92A2A]" : "text-[#2B8A3E]"}>
                          {diff > 0 ? "+" : ""}{fmt(diff)}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <button
                          data-testid={`expand-vendor-${v.supplier}`}
                          onClick={() => toggleExpand(v.supplier)}
                          className="p-1 hover:bg-[#F1F3F5] rounded"
                        >
                          {isExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                        </button>
                      </td>
                    </tr>
                    {isExpanded && v.records.map((r, i) => (
                      <tr key={i} className="bg-[#FAFAFA] border-b border-[#F1F3F5]">
                        <td className="pl-8 pr-4 py-2 text-[#495057]" colSpan={2}>
                          <div className="flex items-center gap-2">
                            <StatusDot status={r.status} />
                            <span className="font-mono">{r.invoice_no}</span>
                            <span className="text-[#868E96]">{r.invoice_date ? new Date(r.invoice_date).toLocaleDateString("en-IN") : ""}</span>
                          </div>
                        </td>
                        <td className="px-4 py-2 text-center text-[#868E96]">{r.status}</td>
                        <td colSpan={5} />
                        <td className="px-4 py-2 text-xs text-[#868E96] max-w-xs truncate" title={r.difference_remark}>
                          {r.difference_remark || "—"}
                        </td>
                        <td />
                      </tr>
                    ))}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
