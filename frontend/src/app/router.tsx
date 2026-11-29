import { Navigate, Route, Routes } from "react-router-dom";
import { DashboardLayout } from "../layouts";
import { AboutProjectPage } from "../pages/AboutProjectPage";
import { AnalysisResultsPage } from "../pages/AnalysisResultsPage";
import { GeographicalDashboardPage } from "../pages/GeographicalDashboardPage";
import { HistoryPage } from "../pages/HistoryPage";
import { ImageAnalysisPage } from "../pages/ImageAnalysisPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { OverviewDashboardPage } from "../pages/OverviewDashboardPage";
import { TextAnalysisPage } from "../pages/TextAnalysisPage";
import { VideoAnalysisPage } from "../pages/VideoAnalysisPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<DashboardLayout />}>
        <Route path="/" element={<OverviewDashboardPage />} />
        <Route path="/workspace" element={<Navigate to="/" replace />} />
        <Route path="/analyze/text" element={<TextAnalysisPage />} />
        <Route path="/analyze/image" element={<ImageAnalysisPage />} />
        <Route path="/analyze/video" element={<VideoAnalysisPage />} />
        <Route path="/results" element={<AnalysisResultsPage />} />
        <Route path="/results/:analysisId" element={<AnalysisResultsPage />} />
        <Route path="/map" element={<GeographicalDashboardPage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/about" element={<AboutProjectPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
