import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import axios from "axios";
import "./App.css";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import Clients from "./pages/Clients";
import Upload from "./pages/Upload";
import Reconciliation from "./pages/Reconciliation";
import ITCSummary from "./pages/ITCSummary";
import VendorReport from "./pages/VendorReport";

export const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export const AppContext = createContext({
  activeClient: null,
  setActiveClient: () => {},
  clients: [],
  refreshClients: async () => {},
});

export function useApp() {
  return useContext(AppContext);
}

function AppProvider({ children }) {
  const [clients, setClients] = useState([]);
  const [activeClient, setActiveClientState] = useState(null);

  const refreshClients = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/clients`);
      setClients(data);
      // Restore previously selected client
      const saved = localStorage.getItem("activeClientId");
      if (saved) {
        const found = data.find((c) => c.id === saved);
        if (found) {
          setActiveClientState(found);
          return;
        }
      }
      // Auto-select first client
      if (data.length > 0) {
        setActiveClientState(data[0]);
        localStorage.setItem("activeClientId", data[0].id);
      }
    } catch (e) {
      console.error("Failed to load clients", e);
    }
  }, []);

  const setActiveClient = (client) => {
    setActiveClientState(client);
    if (client) localStorage.setItem("activeClientId", client.id);
    else localStorage.removeItem("activeClientId");
  };

  useEffect(() => {
    refreshClients();
  }, [refreshClients]);

  return (
    <AppContext.Provider value={{ activeClient, setActiveClient, clients, refreshClients }}>
      {children}
    </AppContext.Provider>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AppProvider>
        <Layout>
          <Routes>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/clients" element={<Clients />} />
            <Route path="/upload" element={<Upload />} />
            <Route path="/reconciliation/:sessionId?" element={<Reconciliation />} />
            <Route path="/itc-summary" element={<ITCSummary />} />
            <Route path="/vendor-report" element={<VendorReport />} />
          </Routes>
        </Layout>
      </AppProvider>
    </BrowserRouter>
  );
}

export default App;
