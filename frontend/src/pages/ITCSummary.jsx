import React, { useEffect, useState, useCallback } from "react";
import { useApp, API } from "../App";
import axios from "axios";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer, CartesianGrid,
} from "recharts";
import { Loader2 } from "lucide-react";

const fmt = (n) =>
  new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(n || 0);

function DiffCell({ val }) {
  const v = Number(val || 0);
  if (v === 0) return <span className="tabular-nums text-[#495057]">—</span>;
  const color = v > 0 ? "text-[#2B8A3E]" : "text-[#C92A2A]";
  return <span className={`tabular-nums font-medium ${color}`}>{v > 0 ? "+" : ""}{fmt(v)}</span>;
}

export default function ITCSummary() {
  const { activeClient } = useApp();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    if (!activeClient) return;
    setLoading(true);
    try {
      const { data: d } = await axios.get(`${API}/dashboard/${activeClient.id}`);
      setData(d);
    } catch (e) {
      console.error(e);
    }
    setLoading(false);
  }, [activeClient]);

  useEffect(() => { load(); }, [load]);

  if (!activeClient)
    return <div className="p-6 text-sm text-[#868E96]">Select a client to view ITC summary.</div>;

  if (loading)
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 size={20} className="animate-spin text-[#1C7ED6]" />
      </div>
    );

  const monthly = data?.monthly_breakdown || [];
  const sm = data?.summary || {};

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#0A0A0A]" style={{ fontFamily: "Manrope" }}>ITC Summary</h1>
        <p className="text-sm text-[#495057] mt-0.5">
          {activeClient.name} — Monthly ITC breakdown across all sessions
        </p>
      </div>

      {/* Top KPI row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: "Total ITC (PR)", value: sm.total_pr_itc, bg: "bg-[#E7F5FF] text-[#1C7ED6]" },
          { label: "Total ITC (2B)", value: sm.total_2b_itc, bg: "bg-[#F3F0FF] text-[#6741D9]" },
          { label: "Eligible ITC", value: sm.eligible_itc, bg: "bg-[#EBFBEE] text-[#2B8A3E]" },
          { label: "Blocked ITC", value: sm.blocked_itc, bg: "bg-[#FFF5F5] text-[#C92A2A]" },
        ].map(({ label, value, bg }) => (
          <div key={label} className="bg-white border border-[#E9ECEF] rounded-sm p-4">
            <p className={`text-xs font-medium px-2 py-0.5 rounded-sm inline-block mb-2 ${bg}`}>{label}</p>
            <p className="text-xl font-bold tabular-nums" style={{ fontFamily: "Manrope" }}>₹{fmt(value)}</p>
          </div>
        ))}
      </div>

      {/* Chart */}
      <div className="bg-white border border-[#E9ECEF] rounded-sm p-5">
        <h3 className="text-sm font-semibold text-[#0A0A0A] mb-4">PR vs 2B ITC by Month</h3>
        {monthly.length > 0 ? (
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={monthly} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#F1F3F5" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}K`} />
              <Tooltip
                formatter={(v, n) => [`₹${fmt(v)}`, n]}
                contentStyle={{ fontSize: 12, border: "1px solid #E9ECEF" }}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="pr_total_itc" name="PR ITC" fill="#1C7ED6" radius={[2, 2, 0, 0]} />
              <Bar dataKey="b2_total_itc" name="2B ITC" fill="#2B8A3E" radius={[2, 2, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="flex items-center justify-center h-48 text-sm text-[#868E96]">
            No monthly data. Upload reconciliation files first.
          </div>
        )}
      </div>

      {/* Monthly breakdown table */}
      {monthly.length > 0 && (
        <div className="bg-white border border-[#E9ECEF] rounded-sm overflow-hidden">
          <div className="px-5 py-3 border-b border-[#E9ECEF]">
            <h3 className="text-sm font-semibold text-[#0A0A0A]">Monthly ITC Breakdown</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs data-table" data-testid="monthly-summary-table">
              <thead>
                <tr className="bg-[#F8F9FA] border-b border-[#E9ECEF]">
                  <th className="text-left px-4 py-2.5 font-semibold text-[#495057]">Month</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">PR Taxable</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">PR CGST</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">PR SGST</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">PR IGST</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#1C7ED6]">PR Total ITC</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">2B Taxable</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">2B CGST</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">2B SGST</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">2B IGST</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#2B8A3E]">2B Total ITC</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#495057]">Diff Taxable</th>
                  <th className="text-right px-4 py-2.5 font-semibold text-[#C92A2A]">Diff ITC</th>
                </tr>
              </thead>
              <tbody>
                {monthly.map((m, i) => (
                  <tr key={i} className="border-b border-[#F1F3F5]">
                    <td className="px-4 py-2.5 font-medium text-[#0A0A0A]">{m.month}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.pr_taxable)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.pr_cgst)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.pr_sgst)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.pr_igst)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums font-semibold text-[#1C7ED6]">{fmt(m.pr_total_itc)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.b2_taxable)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.b2_cgst)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.b2_sgst)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-[#495057]">{fmt(m.b2_igst)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums font-semibold text-[#2B8A3E]">{fmt(m.b2_total_itc)}</td>
                    <td className="px-4 py-2.5 text-right"><DiffCell val={m.diff_taxable} /></td>
                    <td className="px-4 py-2.5 text-right"><DiffCell val={m.diff_total_itc} /></td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="bg-[#F8F9FA] border-t-2 border-[#E9ECEF] font-semibold">
                  <td className="px-4 py-2.5 text-[#0A0A0A]">TOTAL</td>
                  {[
                    monthly.reduce((s, m) => s + (m.pr_taxable || 0), 0),
                    monthly.reduce((s, m) => s + (m.pr_cgst || 0), 0),
                    monthly.reduce((s, m) => s + (m.pr_sgst || 0), 0),
                    monthly.reduce((s, m) => s + (m.pr_igst || 0), 0),
                    monthly.reduce((s, m) => s + (m.pr_total_itc || 0), 0),
                    monthly.reduce((s, m) => s + (m.b2_taxable || 0), 0),
                    monthly.reduce((s, m) => s + (m.b2_cgst || 0), 0),
                    monthly.reduce((s, m) => s + (m.b2_sgst || 0), 0),
                    monthly.reduce((s, m) => s + (m.b2_igst || 0), 0),
                    monthly.reduce((s, m) => s + (m.b2_total_itc || 0), 0),
                  ].map((v, i) => (
                    <td key={i} className="px-4 py-2.5 text-right tabular-nums text-[#0A0A0A]">{fmt(v)}</td>
                  ))}
                  <td className="px-4 py-2.5 text-right">
                    <DiffCell val={monthly.reduce((s, m) => s + (m.diff_taxable || 0), 0)} />
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <DiffCell val={monthly.reduce((s, m) => s + (m.diff_total_itc || 0), 0)} />
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
