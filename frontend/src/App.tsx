import { useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { mnpApi } from './api/mnpApi';
import type { HealthStatus } from './api/types';
import { SiteFooter } from './components/SiteFooter';
import { SiteHeader } from './components/SiteHeader';
import { AdminPage } from './pages/AdminPage';
import { AuthPage } from './pages/AuthPage';
import { CatalogPage } from './pages/CatalogPage';
import { LibraryPage } from './pages/LibraryPage';
import { MovieDetailPage } from './pages/MovieDetailPage';
import { RecommendationsPage } from './pages/RecommendationsPage';
import { AuthProvider } from './state/AuthContext';

export function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    mnpApi
      .getHealth(controller.signal)
      .then(setHealth)
      .catch(() => setHealth(null));
    return () => controller.abort();
  }, []);

  return (
    <AuthProvider>
      <BrowserRouter>
        <div className="mnp-shell">
          <SiteHeader />
          <main className="mnp-main">
            <Routes>
              <Route path="/" element={<CatalogPage health={health} />} />
              <Route path="/movies/:movieId" element={<MovieDetailPage />} />
              <Route path="/recommendations" element={<RecommendationsPage />} />
              <Route path="/library" element={<LibraryPage />} />
              <Route path="/auth" element={<AuthPage />} />
              <Route path="/login" element={<AuthPage initialMode="login" />} />
              <Route path="/register" element={<AuthPage initialMode="register" />} />
              <Route path="/admin" element={<AdminPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
          <SiteFooter health={health} />
        </div>
      </BrowserRouter>
    </AuthProvider>
  );
}
