import { Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { Skeleton } from './components/States';
import { AuthGate } from './hooks/useAuth';
import { DashboardPage } from './pages/DashboardPage';
import { ImportDetailPage, ImportHistoryPage } from './pages/ImportHistoryPage';
import { LoginPage } from './pages/LoginPage';
import { RankedPage } from './pages/RankedPage';
import { ReportsPage } from './pages/ReportsPage';
import { TransactionsPage } from './pages/TransactionsPage';
import { UploadPage } from './pages/UploadPage';

/** Keeps login public and renders sales routes inside the authenticated layout. */
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <AuthGate fallback={<div className="p-8"><Skeleton className="h-8 w-64" /></div>} onUnauth={<Navigate to="/login" replace />}>
            <Layout />
          </AuthGate>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="upload" element={<UploadPage />} />
        <Route path="transactions" element={<TransactionsPage />} />
        <Route path="team" element={<RankedPage dim="salespeople" title="Salesperson leaderboard" noun="salespeople" />} />
        <Route path="products" element={<RankedPage dim="products" title="Products" noun="products" />} />
        <Route path="customers" element={<RankedPage dim="customers" title="Customers" noun="customers" />} />
        <Route path="companies" element={<RankedPage dim="companies" title="Company comparison" noun="companies" show={['date', 'salesperson', 'brand', 'customer', 'product']} />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="imports" element={<ImportHistoryPage />} />
        <Route path="imports/:id" element={<ImportDetailPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
