import React, { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { useApp, API } from "../App";
import axios from "axios";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer, CartesianGrid,
} from "recharts";
import {
  FileCheck2, AlertTriangle, XCircle, IndianRupee, TrendingUp,
  TrendingDown, Upload, ChevronRight, RefreshCw,
} from "lucide-react";

const fmt = (n) =>
  new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(n || 0);

const StatusDot = ({ status }) => {
  const colors = {
    MATCHED: "bg-green-500",
    MISMATCH: "bg-orange-500",
    "NOT IN 2B": "bg-red-500",
  };
  return <span className={`inline-block w-2 h-2 rounded-full ${colors[status] || "bg-gray-400"}`} />;
};

function KPICard({ label, value, icon: Icon, color, sub }) {
  return (
    <div className="bg-white border border-[#E9ECEF] rounded-sm p-5 hover:shadow-sm transition-shadow">
      <div className="flex items-start justify-between mb-3">
        <span className="text-xs uppercase tracking-widest text-[#868E96] font-medium">{label}</span>
        <span className={`p-1.5 rounded-sm ${color}`}>
          <Icon size={14} className="text-white" />
        </span>
      </div>
      <p className="text-2xl font-bold tabular-nums text-[#0A0A0A]" style={{ fontFamily: "Manrope" }}>
        ₹{fmt(value)}
      </p>
      {sub && <p className="text-xs text-[#868E96] mt-1">{sub}</p>}
    </div>
  );
}

function CountCard({ label, value, color, icon: Icon }) {
  return (
    <div className="bg-white border border-[#E9ECEF] rounded-sm p-4 flex items-center gap-3">
      <div className={`p-2 rounded-sm ${color}`}>
        <Icon size={16} className="text-white" />
      </div>
      <div>
        <p className="text-xl font-bold tabular-nums" style={{ fontFamily: "Manrope" }}>{value || 0}</p>
        <p className="text-xs text-[#868E96]">{label}</p>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { activeClient } = useApp();
  const navigate = useNavigate();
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

  if (!activeClient) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-4 text-center p-8">
        <div className="w-16 h-16 bg-[#F1F3F5] rounded-full flex items-center justify-center">
          <Upload size={24} className="text-[#868E96]" />
        </div>
        <h2 className="text-xl font-bold" style={{ fontFamily: "Manrope" }}>No Client Selected</h2>
        <p className="text-sm text-[#495057] max-w-sm">
          Create or select a client to view dashboard data.
        </p>
        <button
          onClick={() => navigate("/clients")}
          className="px-4 py-2 bg-[#1C7ED6] text-white text-sm rounded-sm hover:bg-[#1971C2] transition-colors"
        >
          Manage Clients
        </button>
      </div>
    );
  }

  const sm = data?.summary || {};

  return (
    <div className="p-6 space-y-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#0A0A0A]" style={{ fontFamily: "Manrope" }}>
            Dashboard
          </h1>
          <p className="text-sm text-[#495057] mt-0.5">
            {activeClient.name} — ITC Reconciliation Overview
          </p>
        </div>
        <div className="flex gap-2">
          <button
            data-testid="refresh-dashboard"
            onClick={load}
            className="flex items-center gap-1.5 px-3 py-1.5 border border-[#E9ECEF] rounded-sm text-xs text-[#495057] hover:bg-[#F1F3F5] transition-colors"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>
          <button
            data-testid="upload-new-btn"
            onClick={() => navigate("/upload")}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-[#1C7ED6] text-white rounded-sm text-xs hover:bg-[#1971C2] transition-colors"
          >
            <Upload size={13} />
            Upload Files
          </button>
        </div>
      </div>

      {/* ITC KPI cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard label="Total ITC (PR)" value={sm.total_pr_itc} icon={IndianRupee} color="bg-[#1C7ED6]" sub={`${sm.total_pr_records || 0} invoices`} />
        <KPICard label="Total ITC (2B)" value={sm.total_2b_itc} icon={IndianRupee} color="bg-[#495057]" sub={`${sm.total_2b_records || 0} invoices`} />
        <KPICard label="Eligible ITC" value={sm.eligible_itc} icon={TrendingUp} color="bg-[#2B8A3E]" sub="Claimable amount" />
        <KPICard label="Blocked ITC" value={sm.blocked_itc} icon={TrendingDown} color="bg-[#C92A2A]" sub="Pending resolution" />
      </div>

      {/* Count cards */}
      <div className="grid grid-cols-3 gap-4">
        <CountCard label="Matched" value={sm.matched_count} color="bg-green-600" icon={FileCheck2} />
        <CountCard label="Mismatch" value={sm.mismatch_count} color="bg-orange-500" icon={AlertTriangle} />
        <CountCard label="Not in 2B" value={sm.not_in_2b_count} color="bg-red-600" icon={XCircle} />
      </div>

      {/* Chart + Sessions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Monthly ITC chart */}
        <div className="lg:col-span-2 bg-white border border-[#E9ECEF] rounded-sm p-5">
          <h3 className="text-sm font-semibold text-[#0A0A0A] mb-4">Monthly ITC Comparison</h3>
          {data?.monthly_breakdown?.length > 0 ? (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={data.monthly_breakdown} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#F1F3F5" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}K`} />
                <Tooltip
                  formatter={(v) => `₹${fmt(v)}`}
                  contentStyle={{ fontSize: 12, border: "1px solid #E9ECEF" }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="pr_total_itc" name="PR ITC" fill="#1C7ED6" radius={[2, 2, 0, 0]} />
                <Bar dataKey="b2_total_itc" name="2B ITC" fill="#2B8A3E" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex items-center justify-center h-52 text-sm text-[#868E96]">
              No data yet — upload files to see chart
            </div>
          )}
        </div>

        {/* Recent sessions */}
        <div className="bg-white border border-[#E9ECEF] rounded-sm p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-[#0A0A0A]">Recent Sessions</h3>
            <button
              onClick={() => navigate("/reconciliation")}
              className="text-xs text-[#1C7ED6] hover:underline"
            >
              View all
            </button>
          </div>
          {data?.recent_sessions?.length > 0 ? (
            <div className="space-y-2">
              {data.recent_sessions.map((s) => (
                <button
                  key={s.id}
                  data-testid={`session-link-${s.id}`}
                  onClick={() => navigate(`/reconciliation/${s.id}`)}
                  className="w-full flex items-center justify-between p-2.5 rounded-sm border border-[#E9ECEF] hover:bg-[#F8F9FA] transition-colors text-left"
                >
                  <div>
                    <p className="text-xs font-medium text-[#0A0A0A]">{s.label}</p>
                    <p className="text-xs text-[#868E96] mt-0.5">
                      {s.pr_count} PR · {s.gstr2b_count} 2B
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="flex items-center gap-1">
                      <StatusDot status="MATCHED" />
                      <span className="text-xs tabular-nums">{s.summary?.matched_count || 0}</span>
                    </div>
                    <ChevronRight size={13} className="text-[#ADB5BD]" />
                  </div>
                </button>
              ))}
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center h-40 gap-3">
              <p className="text-xs text-[#868E96] text-center">No reconciliation sessions yet</p>
              <button
                onClick={() => navigate("/upload")}
                className="text-xs text-[#1C7ED6] hover:underline"
              >
                Upload your first files →
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
