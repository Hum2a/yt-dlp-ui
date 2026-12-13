import { Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { AdvancedPage } from './pages/AdvancedPage';
import { AudioPage } from './pages/AudioPage';
import { FeaturesFaqPage } from './pages/FeaturesFaqPage';
import { FormatsPage } from './pages/FormatsPage';
import { HomePage } from './pages/HomePage';
import { JobsPage } from './pages/JobsPage';
import { LibraryPage } from './pages/LibraryPage';
import { NetworkPage } from './pages/NetworkPage';
import { SubtitlesPage } from './pages/SubtitlesPage';
import { TerminalPage } from './pages/TerminalPage';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="jobs" element={<JobsPage />} />
        <Route path="library" element={<LibraryPage />} />
        <Route path="terminal" element={<TerminalPage />} />
        <Route path="faq" element={<FeaturesFaqPage />} />
        <Route path="formats" element={<FormatsPage />} />
        <Route path="subtitles" element={<SubtitlesPage />} />
        <Route path="audio" element={<AudioPage />} />
        <Route path="network" element={<NetworkPage />} />
        <Route path="advanced" element={<AdvancedPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
