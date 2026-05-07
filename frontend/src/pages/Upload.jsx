import React, { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { useApp, API } from "../App";
import axios from "axios";
import { UploadCloud, FileText, X, CheckCircle, AlertCircle, ChevronRight, Loader2 } from "lucide-react";

function DropZone({ label, file, onFile, testId }) {
  const [dragging, setDragging] = useState(false);
  const ref = useRef(null);

  const handleDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files[0];
    if (f) onFile(f);
  };

  return (
    <div
      data-testid={testId}
      className={`drop-zone rounded-sm p-8 flex flex-col items-center gap-3 cursor-pointer ${dragging ? "drag-over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      onClick={() => ref.current?.click()}
    >
      <input
        ref={ref}
        type="file"
        accept=".xlsx,.xls,.xlsm,.xlsb,.csv"
        className="hidden"
        onChange={(e) => e.target.files[0] && onFile(e.target.files[0])}
      />
      {file ? (
        <>
          <CheckCircle size={32} className="text-green-600" />
          <p className="text-sm font-medium text-[#0A0A0A]">{file.name}</p>
          <p className="text-xs text-[#868E96]">{(file.size / 1024).toFixed(1)} KB</p>
          <button
            onClick={(e) => { e.stopPropagation(); onFile(null); }}
            className="text-xs text-red-500 hover:underline flex items-center gap-1"
          >
            <X size={11} /> Remove
          </button>
        </>
      ) : (
        <>
          <div className="w-12 h-12 bg-[#F1F3F5] rounded-full flex items-center justify-center">
            <FileText size={22} className="text-[#ADB5BD]" />
          </div>
          <p className="text-sm font-medium text-[#495057]">{label}</p>
          <p className="text-xs text-[#868E96]">Drag & drop or click to browse</p>
          <p className="text-xs text-[#ADB5BD]">Excel (.xlsx, .xls, .xlsm) or CSV</p>
        </>
      )}
    </div>
  );
}

export default function Upload() {
  const { activeClient } = useApp();
  const navigate = useNavigate();
  const [prFile, setPrFile] = useState(null);
  const [gstr2bFile, setGstr2bFile] = useState(null);
  const [label, setLabel] = useState("");
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [processMsg, setProcessMsg] = useState("");
  const [error, setError] = useState("");
  const [warnings, setWarnings] = useState([]);

  const pollStatus = async (sessionId, prCount, gsCount) => {
    setProcessing(true);
    const maxAttempts = 120; // 4 minutes max
    for (let i = 0; i < maxAttempts; i++) {
      await new Promise((r) => setTimeout(r, 2000));
      try {
        const { data } = await axios.get(`${API}/sessions/status/${sessionId}`);
        if (data.status === "completed") {
          setProcessing(false);
          navigate(`/reconciliation/${sessionId}`);
          return;
        }
        if (data.status === "failed") {
          setProcessing(false);
          setError(`Reconciliation failed: ${data.error || "Unknown error"}`);
          return;
        }
        const elapsed = (i + 1) * 2;
        setProcessMsg(`Processing ${prCount} PR + ${gsCount} 2B records… (${elapsed}s elapsed)`);
      } catch (_) {
        // transient error — keep polling
      }
    }
    setProcessing(false);
    setError("Processing timed out. Please try again.");
  };

  const handleUpload = async () => {
    if (!activeClient) { setError("Please select a client first"); return; }
    if (!prFile) { setError("Please upload Purchase Register file"); return; }
    if (!gstr2bFile) { setError("Please upload GSTR-2B file"); return; }

    setUploading(true);
    setError("");
    setWarnings([]);

    const form = new FormData();
    form.append("pr_file", prFile);
    form.append("gstr2b_file", gstr2bFile);
    if (label.trim()) form.append("label", label.trim());

    try {
      const { data } = await axios.post(`${API}/reconcile/${activeClient.id}`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setUploading(false);
      if (data.warnings?.length) setWarnings(data.warnings);

      if (data.status === "completed") {
        navigate(`/reconciliation/${data.id}`);
      } else {
        setProcessMsg(`Processing ${data.pr_count} PR + ${data.gstr2b_count} 2B records…`);
        pollStatus(data.id, data.pr_count, data.gstr2b_count);
      }
    } catch (e) {
      setUploading(false);
      setError(e.response?.data?.detail || e.message || "Upload failed. Please check file format and try again.");
    }
  };

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <h1 className="text-2xl font-bold text-[#0A0A0A] mb-1" style={{ fontFamily: "Manrope" }}>
        Upload & Reconcile
      </h1>
      <p className="text-sm text-[#495057] mb-6">
        Upload Purchase Register and GSTR-2B files to run reconciliation.
      </p>

      {/* Client indicator */}
      {!activeClient ? (
        <div className="bg-orange-50 border border-orange-200 rounded-sm p-3 mb-5 flex items-center gap-2">
          <AlertCircle size={14} className="text-orange-600" />
          <span className="text-xs text-orange-700">No client selected. Please select a client from the header.</span>
        </div>
      ) : (
        <div className="bg-[#E7F5FF] border border-[#BAD7F6] rounded-sm p-3 mb-5 flex items-center gap-2">
          <CheckCircle size={14} className="text-[#1C7ED6]" />
          <span className="text-xs text-[#1C7ED6]">
            Uploading for: <strong>{activeClient.name}</strong>
            {activeClient.gstin && ` (${activeClient.gstin})`}
          </span>
        </div>
      )}

      {/* Session label */}
      <div className="mb-5">
        <label className="text-xs font-medium text-[#495057] mb-1 block">Session Label (optional)</label>
        <input
          data-testid="session-label-input"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          className="w-full border border-[#E9ECEF] rounded-sm px-3 py-2 text-sm focus:outline-none focus:border-[#1C7ED6]"
          placeholder="e.g., FY2025-26 January"
        />
      </div>

      {/* Column requirements */}
      <div className="bg-[#F8F9FA] border border-[#E9ECEF] rounded-sm p-4 mb-5 text-xs text-[#495057]">
        <p className="font-semibold mb-2">Required columns in both files:</p>
        <div className="grid grid-cols-2 gap-x-6 gap-y-1">
          {["GSTIN", "Supplier Name", "Invoice No", "Invoice Date", "Taxable Value", "CGST", "SGST", "IGST", "Month"].map(c => (
            <span key={c}>• {c}</span>
          ))}
        </div>
      </div>

      {/* Drop zones */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-5">
        <div>
          <p className="text-xs font-semibold text-[#495057] mb-2 uppercase tracking-wider">Purchase Register</p>
          <DropZone label="Drop PR file here" file={prFile} onFile={setPrFile} testId="pr-dropzone" />
        </div>
        <div>
          <p className="text-xs font-semibold text-[#495057] mb-2 uppercase tracking-wider">GSTR-2B</p>
          <DropZone label="Drop GSTR-2B file here" file={gstr2bFile} onFile={setGstr2bFile} testId="gstr2b-dropzone" />
        </div>
      </div>

      {/* Warnings */}
      {warnings.length > 0 && (
        <div className="bg-yellow-50 border border-yellow-200 rounded-sm p-3 mb-4">
          {warnings.map((w, i) => (
            <p key={i} className="text-xs text-yellow-700">&#9888; {w}</p>
          ))}
        </div>
      )}

      {/* Processing status */}
      {processing && (
        <div className="bg-[#E7F5FF] border border-[#BAD7F6] rounded-sm p-4 mb-4 flex items-center gap-3">
          <Loader2 size={16} className="animate-spin text-[#1C7ED6] flex-shrink-0" />
          <div>
            <p className="text-sm font-medium text-[#1C7ED6]">Reconciliation in progress…</p>
            <p className="text-xs text-[#495057] mt-0.5">{processMsg}</p>
            <p className="text-xs text-[#868E96] mt-1">Large files may take 1-2 minutes. Please wait.</p>
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-sm p-3 mb-4 flex items-center gap-2">
          <AlertCircle size={14} className="text-red-600" />
          <span className="text-xs text-red-700">{error}</span>
        </div>
      )}

      {/* Submit */}
      <button
        data-testid="run-reconciliation-btn"
        onClick={handleUpload}
        disabled={uploading || processing || !prFile || !gstr2bFile || !activeClient}
        className="w-full flex items-center justify-center gap-2 py-3 bg-[#1C7ED6] text-white rounded-sm text-sm font-medium hover:bg-[#1971C2] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
      >
        {uploading ? (
          <>
            <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            Uploading & Parsing Files…
          </>
        ) : processing ? (
          <>
            <Loader2 size={14} className="animate-spin" />
            Reconciliation Running…
          </>
        ) : (
          <>
            <UploadCloud size={14} />
            Run Reconciliation
            <ChevronRight size={14} />
          </>
        )}
      </button>
    </div>
  );
}
