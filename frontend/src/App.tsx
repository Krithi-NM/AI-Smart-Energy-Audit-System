import { Routes, Route, Navigate } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Dashboard from './pages/Dashboard';
import Analytics from './pages/Analytics';
import Calculator from './pages/Calculator';
import DeviceStatus from './pages/DeviceStatus';
import Appliances from './pages/Appliances';
import Optimization from './pages/Optimization';
import AuditReport from './pages/AuditReport';
import Alerts from './pages/Alerts';
import Settings from './pages/Settings';
import Research from './pages/Research';
import './App.css';

function App() {
  return (
    <div className="app-layout">
      <Sidebar />
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/login" element={<Navigate to="/" replace />} />
        <Route path="/analytics" element={<Analytics />} />
        <Route path="/devices" element={<DeviceStatus />} />
        <Route path="/appliances" element={<Appliances />} />
        <Route path="/optimization" element={<Optimization />} />
        <Route path="/reports" element={<AuditReport />} />
        <Route path="/calculator" element={<Calculator />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/research" element={<Research />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}

export default App;
