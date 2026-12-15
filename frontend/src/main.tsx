import React from "react";
import ReactDOM from "react-dom/client";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "./contexts/AuthContext";
import { Button, ToastProvider } from "./components/UI";
import { MarketingLayout } from "./layouts/MarketingLayout";
import { WorkspaceLayout } from "./layouts/WorkspaceLayout";
import {
  AboutPage,
  ContactPage,
  HomePage,
  LegalPage,
  NotFoundPage,
  PricingPage,
  ProductPage,
  SolutionsPage,
} from "./pages/Marketing";
import { AuthPage, NewWorkspacePage, RequireAuth } from "./pages/Auth";
import { OverviewPage, ReportsPage } from "./pages/Overview";
import { AgentsPage, ResourcePage, ServicesPage } from "./pages/Resources";
import { FinancePage } from "./pages/Finance";
import { TeamPage } from "./pages/Team";
import { SettingsPage } from "./pages/Settings";
import { AIPage, NewsPage } from "./pages/Intelligence";
import { DocumentsPage } from "./pages/Documents";
import { NotificationsPage } from "./pages/Notifications";
import { PortalPage } from "./pages/Portal";
import { AdminPage } from "./pages/Admin";
import { UpdatesPage } from "./components/PublicContent";
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/inter/latin-700.css";
import "./styles.css";
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 30000, refetchOnWindowFocus: false },
  },
});
class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { error: boolean }
> {
  state = { error: false };
  static getDerivedStateFromError() {
    return { error: true };
  }
  render() {
    return this.state.error ? (
      <div className="fatal-error">
        <h1>Something interrupted this page.</h1>
        <p>
          Your saved workspace records are safe. Reload the page to try again.
        </p>
        <Button onClick={() => window.location.reload()}>
          Reload MayaFlow
        </Button>
      </div>
    ) : (
      this.props.children
    );
  }
}
function PageEffects() {
  const { pathname, hash } = useLocation();
  React.useEffect(() => {
    if (hash) {
      requestAnimationFrame(() =>
        document
          .getElementById(hash.slice(1))
          ?.scrollIntoView({ behavior: "smooth" }),
      );
    } else window.scrollTo(0, 0);
    document.title =
      pathname === "/"
        ? "MayaFlow — Business Operations Cloud"
        : `${pathname
            .split("/")
            .filter(Boolean)
            .pop()
            ?.replaceAll("-", " ")
            .replace(/\b\w/g, (c) => c.toUpperCase())} — MayaFlow`;
  }, [pathname, hash]);
  return null;
}
export function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <BrowserRouter>
            <AuthProvider>
              <PageEffects />
              <Routes>
                <Route element={<MarketingLayout />}>
                  <Route index element={<HomePage />} />
                  <Route path="product" element={<ProductPage />} />
                  <Route path="product/:slug" element={<ProductPage />} />
                  <Route
                    path="solutions"
                    element={
                      <Navigate to="/solutions/professional-services" replace />
                    }
                  />
                  <Route path="solutions/:slug" element={<SolutionsPage />} />
                  <Route path="pricing" element={<PricingPage />} />
                  <Route path="about" element={<AboutPage />} />
                  <Route path="updates" element={<UpdatesPage />} />
                  <Route path="contact" element={<ContactPage />} />
                  <Route
                    path="privacy"
                    element={<LegalPage kind="privacy" />}
                  />
                  <Route path="terms" element={<LegalPage kind="terms" />} />
                </Route>
                <Route path="login" element={<AuthPage mode="login" />} />
                <Route path="register" element={<AuthPage mode="register" />} />
                <Route
                  path="forgot-password"
                  element={<AuthPage mode="forgot" />}
                />
                <Route
                  path="reset-password"
                  element={<AuthPage mode="reset" />}
                />
                <Route
                  path="verify-email"
                  element={<AuthPage mode="verify" />}
                />
                <Route
                  path="accept-invitation"
                  element={<AuthPage mode="invitation" />}
                />
                <Route
                  path="workspace/new"
                  element={
                    <RequireAuth>
                      <NewWorkspacePage />
                    </RequireAuth>
                  }
                />
                <Route
                  path="workspace"
                  element={
                    <RequireAuth>
                      <WorkspaceLayout />
                    </RequireAuth>
                  }
                >
                  <Route index element={<OverviewPage />} />
                  <Route
                    path="customers"
                    element={
                      <ResourcePage key="customers" resource="customers" />
                    }
                  />
                  <Route
                    path="projects"
                    element={
                      <ResourcePage key="projects" resource="projects" />
                    }
                  />
                  <Route
                    path="tasks"
                    element={<ResourcePage key="tasks" resource="tasks" />}
                  />
                  <Route path="services" element={<ServicesPage />} />
                  <Route
                    path="service-requests"
                    element={
                      <Navigate to="/workspace/services?tab=requests" replace />
                    }
                  />
                  <Route path="employees" element={<TeamPage />} />
                  <Route path="agents" element={<AgentsPage />} />
                  <Route path="finance" element={<FinancePage />} />
                  <Route path="reports" element={<ReportsPage />} />
                  <Route path="documents" element={<DocumentsPage />} />
                  <Route path="ai" element={<AIPage />} />
                  <Route path="news" element={<NewsPage />} />
                  <Route path="notifications" element={<NotificationsPage />} />
                  <Route path="settings" element={<SettingsPage />} />
                  <Route
                    path="billing"
                    element={
                      <Navigate to="/workspace/settings?tab=billing" replace />
                    }
                  />
                  <Route path="*" element={<NotFoundPage />} />
                </Route>
                <Route
                  path="portal/*"
                  element={
                    <RequireAuth>
                      <PortalPage />
                    </RequireAuth>
                  }
                />
                <Route
                  path="admin/*"
                  element={
                    <RequireAuth admin>
                      <AdminPage />
                    </RequireAuth>
                  }
                />
                <Route path="*" element={<NotFoundPage />} />
              </Routes>
            </AuthProvider>
          </BrowserRouter>
        </ToastProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
