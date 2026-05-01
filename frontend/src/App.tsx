import { Routes, Route, Navigate } from 'react-router-dom';
import { Suspense, lazy, useEffect, type ReactNode } from 'react';
import { Shell } from './components/layout/Shell';
import { ToastContainer } from './components/ui/Toast';
import { ChunkErrorBoundary } from './components/ChunkErrorBoundary';
import { OnboardingTour } from './components/OnboardingTour';

// Light pages kept eager (small, frequently navigated, no heavy deps).
import { PatientsPage } from './pages/PatientsPage';
import { MoleculesPage } from './pages/MoleculesPage';
import { TargetsPage } from './pages/TargetsPage';
import { TargetPage } from './pages/TargetPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { SimilarityPage } from './pages/SimilarityPage';
import { AnalysesList } from './pages/AnalysesList';
import { NewAnalysis } from './pages/NewAnalysis';

// Heavy routes lazy-loaded. Each pulls Mol*, Plotly, radar charts, sketcher,
// or streaming infrastructure — all code-split out of the initial bundle.
const AnalysisPage = lazy(() =>
  import('./pages/AnalysisPage').then((m) => ({ default: m.AnalysisPage })),
);
const ChatPage = lazy(() =>
  import('./pages/ChatPage').then((m) => ({ default: m.ChatPage })),
);
const MoleculeDesignerPage = lazy(() =>
  import('./pages/MoleculeDesignerPage').then((m) => ({
    default: m.MoleculeDesignerPage,
  })),
);
const PatientPage = lazy(() =>
  import('./pages/PatientPage').then((m) => ({ default: m.PatientPage })),
);
const ProjectPage = lazy(() =>
  import('./pages/ProjectPage').then((m) => ({ default: m.ProjectPage })),
);
const ComparisonView = lazy(() =>
  import('./components/ComparisonView').then((m) => ({
    default: m.ComparisonView,
  })),
);
const BenchmarkLabPage = lazy(() =>
  import('./pages/BenchmarkLabPage').then((m) => ({
    default: m.BenchmarkLabPage,
  })),
);

function RouteFallback() {
  return (
    <div
      className="flex min-h-[40vh] w-full items-center justify-center"
      role="status"
      aria-label="Loading page"
    >
      <div className="flex flex-col items-center gap-3 text-gray-500">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-gray-300 border-t-blue-500" />
        <span className="text-sm">Loading…</span>
      </div>
    </div>
  );
}

function lazyRoute(element: ReactNode) {
  return (
    <ChunkErrorBoundary>
      <Suspense fallback={<RouteFallback />}>{element}</Suspense>
    </ChunkErrorBoundary>
  );
}

function ensureRole() {
  if (typeof window === 'undefined') return;
  if (!localStorage.getItem('helix_role')) {
    localStorage.setItem('helix_role', 'researcher');
  }
}

function App() {
  useEffect(() => {
    ensureRole();
    // Warm the default landing route chunk so cold loads of `/` → `/chat`
    // rarely hit the Suspense fallback. Fire-and-forget; the dynamic import
    // is cached by the browser and reused when the route actually mounts.
    void import('./pages/ChatPage');
  }, []);

  return (
    <>
      <Routes>
        <Route element={<Shell />}>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={lazyRoute(<ChatPage />)} />
          <Route path="/new" element={<NewAnalysis />} />
          <Route path="/analyses" element={<AnalysesList />} />
          <Route path="/analysis/:id" element={lazyRoute(<AnalysisPage />)} />
          <Route path="/patients" element={<PatientsPage />} />
          <Route path="/patients/:id" element={lazyRoute(<PatientPage />)} />
          <Route path="/molecules" element={<MoleculesPage />} />
          <Route path="/targets" element={<TargetsPage />} />
          <Route path="/targets/:gene" element={<TargetPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/:id" element={lazyRoute(<ProjectPage />)} />
          <Route path="/compare" element={lazyRoute(<ComparisonView />)} />
          <Route path="/similarity" element={<SimilarityPage />} />
          <Route
            path="/designer"
            element={lazyRoute(<MoleculeDesignerPage />)}
          />
          <Route
            path="/benchmark-lab"
            element={lazyRoute(<BenchmarkLabPage />)}
          />
          <Route path="*" element={<Navigate to="/analyses" replace />} />
        </Route>
      </Routes>
      <ToastContainer />
      <OnboardingTour />
    </>
  );
}

export default App;
