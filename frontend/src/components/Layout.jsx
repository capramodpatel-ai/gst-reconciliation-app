import React, { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useApp } from "../App";
import {
  LayoutDashboard, Users, Upload, FileSpreadsheet,
  BarChart3, Building2, ChevronDown, Menu, X, TrendingUp
} from "lucide-react";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "./ui/select";

const NAV_ITEMS = [
  { path: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { path: "/clients", label: "Clients", icon: Users },
  { path: "/upload", label: "Upload & Reconcile", icon: Upload },
  { path: "/reconciliation", label: "Results", icon: FileSpreadsheet },
  { path: "/itc-summary", label: "ITC Summary", icon: BarChart3 },
  { path: "/vendor-report", label: "Vendor Report", icon: TrendingUp },
];

export default function Layout({ children }) {
  const { activeClient, setActiveClient, clients } = useApp();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const navigate = useNavigate();

  const handleClientChange = (id) => {
    const c = clients.find((x) => x.id === id);
    if (c) setActiveClient(c);
  };

  return (
    <div className="flex h-screen bg-[#F8F9FA] overflow-hidden">
      {/* Sidebar */}
      <aside
        data-testid="sidebar"
        className={`${sidebarOpen ? "w-52" : "w-0"} flex-shrink-0 bg-white border-r border-[#E9ECEF] flex flex-col transition-all duration-200 overflow-hidden`}
      >
        {/* Logo */}
        <div className="h-12 flex items-center px-4 border-b border-[#E9ECEF] gap-2">
          <div className="w-6 h-6 bg-[#1C7ED6] rounded-sm flex items-center justify-center">
            <span className="text-white text-xs font-bold">G</span>
          </div>
          <span className="font-bold text-sm text-[#0A0A0A]" style={{ fontFamily: 'Manrope, sans-serif' }}>
            GST Recon
          </span>
        </div>

        {/* Nav */}
        <nav className="flex-1 p-2 overflow-y-auto">
          {NAV_ITEMS.map(({ path, label, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              data-testid={`nav-${label.toLowerCase().replace(/\s+/g, '-')}`}
              className={({ isActive }) =>
                `nav-link flex items-center gap-2.5 px-3 py-2 rounded-sm text-sm mb-0.5 cursor-pointer ${
                  isActive ? "active" : "text-[#495057]"
                }`
              }
            >
              <Icon size={15} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        {/* Version */}
        <div className="p-3 border-t border-[#E9ECEF]">
          <p className="text-xs text-[#868E96]">GST Recon v1.0</p>
          <p className="text-xs text-[#868E96]">GSTR-2B Reconciliation</p>
        </div>
      </aside>

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top header */}
        <header className="h-12 bg-white border-b border-[#E9ECEF] flex items-center px-4 gap-3 flex-shrink-0">
          <button
            data-testid="sidebar-toggle"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="p-1 rounded hover:bg-[#F1F3F5] transition-colors"
          >
            {sidebarOpen ? <X size={16} /> : <Menu size={16} />}
          </button>

          <div className="h-5 w-px bg-[#E9ECEF]" />

          <Building2 size={14} className="text-[#868E96]" />
          <span className="text-xs text-[#868E96] font-medium">Active Client:</span>

          {clients.length > 0 ? (
            <Select
              value={activeClient?.id || ""}
              onValueChange={handleClientChange}
              data-testid="client-selector"
            >
              <SelectTrigger
                className="h-7 w-52 text-xs border-[#E9ECEF] bg-[#F8F9FA] rounded-sm"
                data-testid="client-selector-trigger"
              >
                <SelectValue placeholder="Select client…" />
              </SelectTrigger>
              <SelectContent>
                {clients.map((c) => (
                  <SelectItem key={c.id} value={c.id} className="text-xs">
                    {c.name} {c.gstin ? `(${c.gstin})` : ""}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <button
              onClick={() => navigate("/clients")}
              className="text-xs text-[#1C7ED6] hover:underline"
            >
              + Add first client
            </button>
          )}

          <div className="ml-auto flex items-center gap-2">
            <span className="text-xs text-[#868E96] uppercase tracking-wider">
              {new Date().toLocaleDateString("en-IN", { month: "short", year: "numeric" })}
            </span>
          </div>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
