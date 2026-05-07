import React, { useState, useEffect } from "react";
import { useApp, API } from "../App";
import axios from "axios";
import { Plus, Pencil, Trash2, Building2, CheckCircle, ChevronRight } from "lucide-react";

const fmt = (d) =>
  d ? new Date(d).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—";

function ClientModal({ client, onSave, onClose }) {
  const [name, setName] = useState(client?.name || "");
  const [gstin, setGstin] = useState(client?.gstin || "");
  const [desc, setDesc] = useState(client?.description || "");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  const handleSave = async () => {
    if (!name.trim()) { setErr("Client name is required"); return; }
    setSaving(true);
    try {
      if (client) {
        await axios.put(`${API}/clients/${client.id}`, { name, gstin, description: desc });
      } else {
        await axios.post(`${API}/clients`, { name, gstin, description: desc });
      }
      onSave();
    } catch (e) {
      setErr(e.response?.data?.detail || "Failed to save");
    }
    setSaving(false);
  };

  return (
    <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
      <div className="bg-white border border-[#E9ECEF] rounded-sm shadow-lg w-full max-w-md p-6">
        <h2 className="text-base font-bold mb-5 text-[#0A0A0A]" style={{ fontFamily: "Manrope" }}>
          {client ? "Edit Client" : "Add New Client"}
        </h2>
        <div className="space-y-4">
          <div>
            <label className="text-xs font-medium text-[#495057] mb-1 block">Client Name *</label>
            <input
              data-testid="client-name-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full border border-[#E9ECEF] rounded-sm px-3 py-2 text-sm focus:outline-none focus:border-[#1C7ED6]"
              placeholder="e.g., ACME Pvt Ltd"
            />
          </div>
          <div>
            <label className="text-xs font-medium text-[#495057] mb-1 block">GSTIN</label>
            <input
              data-testid="client-gstin-input"
              value={gstin}
              onChange={(e) => setGstin(e.target.value.toUpperCase())}
              className="w-full border border-[#E9ECEF] rounded-sm px-3 py-2 text-sm font-mono focus:outline-none focus:border-[#1C7ED6]"
              placeholder="e.g., 29ABCDE1234F1Z5"
              maxLength={15}
            />
          </div>
          <div>
            <label className="text-xs font-medium text-[#495057] mb-1 block">Description</label>
            <input
              data-testid="client-desc-input"
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              className="w-full border border-[#E9ECEF] rounded-sm px-3 py-2 text-sm focus:outline-none focus:border-[#1C7ED6]"
              placeholder="Optional notes"
            />
          </div>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </div>
        <div className="flex gap-2 mt-6 justify-end">
          <button
            data-testid="cancel-client-btn"
            onClick={onClose}
            className="px-4 py-2 border border-[#E9ECEF] rounded-sm text-sm text-[#495057] hover:bg-[#F1F3F5]"
          >
            Cancel
          </button>
          <button
            data-testid="save-client-btn"
            onClick={handleSave}
            disabled={saving}
            className="px-4 py-2 bg-[#1C7ED6] text-white rounded-sm text-sm hover:bg-[#1971C2] disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save Client"}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function Clients() {
  const { clients, refreshClients, activeClient, setActiveClient } = useApp();
  const [modal, setModal] = useState(null); // null | 'create' | client object
  const [deleting, setDeleting] = useState(null);
  const [sessionsCount, setSessionsCount] = useState({});

  useEffect(() => {
    // Load session counts for each client
    clients.forEach(async (c) => {
      try {
        const { data } = await axios.get(`${API}/sessions/${c.id}`);
        setSessionsCount((prev) => ({ ...prev, [c.id]: data.length }));
      } catch (_) {}
    });
  }, [clients]);

  const handleDelete = async (c) => {
    if (!window.confirm(`Delete client "${c.name}" and all its data?`)) return;
    setDeleting(c.id);
    try {
      await axios.delete(`${API}/clients/${c.id}`);
      if (activeClient?.id === c.id) setActiveClient(null);
      await refreshClients();
    } catch (e) {
      alert("Failed to delete");
    }
    setDeleting(null);
  };

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-[#0A0A0A]" style={{ fontFamily: "Manrope" }}>Clients</h1>
          <p className="text-sm text-[#495057] mt-0.5">{clients.length} client{clients.length !== 1 ? "s" : ""}</p>
        </div>
        <button
          data-testid="add-client-btn"
          onClick={() => setModal("create")}
          className="flex items-center gap-1.5 px-3 py-2 bg-[#1C7ED6] text-white rounded-sm text-sm hover:bg-[#1971C2] transition-colors"
        >
          <Plus size={14} />
          Add Client
        </button>
      </div>

      {clients.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 gap-4">
          <div className="w-14 h-14 bg-[#F1F3F5] rounded-full flex items-center justify-center">
            <Building2 size={22} className="text-[#ADB5BD]" />
          </div>
          <p className="text-sm text-[#495057]">No clients yet. Add your first client.</p>
          <button
            onClick={() => setModal("create")}
            className="px-4 py-2 bg-[#1C7ED6] text-white rounded-sm text-sm hover:bg-[#1971C2]"
          >
            Add Client
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {clients.map((c) => (
            <div
              key={c.id}
              data-testid={`client-card-${c.id}`}
              className={`bg-white border rounded-sm p-5 hover:shadow-sm transition-shadow ${
                activeClient?.id === c.id ? "border-[#1C7ED6]" : "border-[#E9ECEF]"
              }`}
            >
              <div className="flex items-start justify-between mb-3">
                <div className="flex items-center gap-2">
                  <div className="w-8 h-8 bg-[#E7F5FF] rounded-sm flex items-center justify-center">
                    <Building2 size={14} className="text-[#1C7ED6]" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-[#0A0A0A]">{c.name}</p>
                    {c.gstin && (
                      <p className="text-xs font-mono text-[#868E96]">{c.gstin}</p>
                    )}
                  </div>
                </div>
                {activeClient?.id === c.id && (
                  <CheckCircle size={14} className="text-[#1C7ED6] flex-shrink-0" />
                )}
              </div>

              {c.description && (
                <p className="text-xs text-[#868E96] mb-3">{c.description}</p>
              )}

              <div className="flex items-center gap-3 text-xs text-[#868E96] mb-4">
                <span>{sessionsCount[c.id] ?? "…"} session{sessionsCount[c.id] !== 1 ? "s" : ""}</span>
                <span>·</span>
                <span>Added {fmt(c.created_at)}</span>
              </div>

              <div className="flex items-center gap-2">
                <button
                  data-testid={`select-client-${c.id}`}
                  onClick={() => setActiveClient(c)}
                  className={`flex-1 flex items-center justify-center gap-1 py-1.5 rounded-sm text-xs border transition-colors ${
                    activeClient?.id === c.id
                      ? "bg-[#E7F5FF] text-[#1C7ED6] border-[#BAD7F6]"
                      : "border-[#E9ECEF] text-[#495057] hover:bg-[#F1F3F5]"
                  }`}
                >
                  {activeClient?.id === c.id ? "Selected" : "Select"}
                  <ChevronRight size={11} />
                </button>
                <button
                  data-testid={`edit-client-${c.id}`}
                  onClick={() => setModal(c)}
                  className="p-1.5 border border-[#E9ECEF] rounded-sm text-[#495057] hover:bg-[#F1F3F5] transition-colors"
                >
                  <Pencil size={12} />
                </button>
                <button
                  data-testid={`delete-client-${c.id}`}
                  onClick={() => handleDelete(c)}
                  disabled={deleting === c.id}
                  className="p-1.5 border border-[#E9ECEF] rounded-sm text-red-600 hover:bg-red-50 transition-colors disabled:opacity-40"
                >
                  <Trash2 size={12} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {modal && (
        <ClientModal
          client={modal === "create" ? null : modal}
          onSave={async () => { setModal(null); await refreshClients(); }}
          onClose={() => setModal(null)}
        />
      )}
    </div>
  );
}
