import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AlertsPage } from "./pages/AlertsPage";
import { DemoPlayerPage } from "./pages/DemoPlayerPage";
import { ErrorsPage } from "./pages/ErrorsPage";
import { ExplorePage } from "./pages/ExplorePage";
import { LiveOverviewPage } from "./pages/LiveOverviewPage";
import { QualityPage } from "./pages/QualityPage";
import { SessionsPage } from "./pages/SessionsPage";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<LiveOverviewPage />} />
        <Route path="/explore" element={<ExplorePage />} />
        <Route path="/quality" element={<QualityPage />} />
        <Route path="/errors" element={<ErrorsPage />} />
        <Route path="/sessions" element={<SessionsPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/demo" element={<DemoPlayerPage />} />
      </Routes>
    </Layout>
  );
}
