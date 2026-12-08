import { Suspense, lazy, type ComponentType } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { LoadingState } from "../components/ui";
import { DashboardLayout } from "../layouts";
import { NotFoundPage } from "../pages/NotFoundPage";
import { OverviewDashboardPage } from "../pages/OverviewDashboardPage";

function lazyPage<
  TModule extends Record<string, unknown>,
  TKey extends keyof TModule,
>(loader: () => Promise<TModule>, exportName: TKey) {
  return lazy(async () => {
    const mod = await loader();
    return {
      default: mod[exportName] as ComponentType<Record<string, never>>,
    };
  });
}

const TextAnalysisPage = lazyPage(
  () => import("../pages/TextAnalysisPage"),
  "TextAnalysisPage",
);
const FactVerifyPage = lazyPage(
  () => import("../pages/TextAnalysisPage"),
  "FactVerifyPage",
);
const UrlAnalysisPage = lazyPage(
  () => import("../pages/UrlAnalysisPage"),
  "UrlAnalysisPage",
);
const ImageAnalysisPage = lazyPage(
  () => import("../pages/ImageAnalysisPage"),
  "ImageAnalysisPage",
);
const VideoAnalysisPage = lazyPage(
  () => import("../pages/VideoAnalysisPage"),
  "VideoAnalysisPage",
);
const AnalysisResultsPage = lazyPage(
  () => import("../pages/AnalysisResultsPage"),
  "AnalysisResultsPage",
);
const GeographicalDashboardPage = lazyPage(
  () => import("../pages/GeographicalDashboardPage"),
  "GeographicalDashboardPage",
);
const HistoryPage = lazyPage(
  () => import("../pages/HistoryPage"),
  "HistoryPage",
);
const AboutProjectPage = lazyPage(
  () => import("../pages/AboutProjectPage"),
  "AboutProjectPage",
);

function RouteElement({ component: Component }: { component: ComponentType }) {
  return (
    <Suspense
      fallback={
        <LoadingState
          title="Loading view"
          description="Preparing analysis workspace module."
        />
      }
    >
      <Component />
    </Suspense>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<DashboardLayout />}>
        <Route path="/" element={<OverviewDashboardPage />} />
        <Route path="/workspace" element={<Navigate to="/" replace />} />
        <Route
          path="/analyze/text"
          element={<RouteElement component={TextAnalysisPage} />}
        />
        <Route
          path="/verify"
          element={<RouteElement component={FactVerifyPage} />}
        />
        <Route
          path="/analyze/url"
          element={<RouteElement component={UrlAnalysisPage} />}
        />
        <Route
          path="/analyze/image"
          element={<RouteElement component={ImageAnalysisPage} />}
        />
        <Route
          path="/analyze/video"
          element={<RouteElement component={VideoAnalysisPage} />}
        />
        <Route
          path="/results"
          element={<RouteElement component={AnalysisResultsPage} />}
        />
        <Route
          path="/results/:analysisId"
          element={<RouteElement component={AnalysisResultsPage} />}
        />
        <Route
          path="/map"
          element={<RouteElement component={GeographicalDashboardPage} />}
        />
        <Route
          path="/history"
          element={<RouteElement component={HistoryPage} />}
        />
        <Route
          path="/about"
          element={<RouteElement component={AboutProjectPage} />}
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
