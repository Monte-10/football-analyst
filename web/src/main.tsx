import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import "./index.css";
import { AskPage } from "./pages/Ask";
import { ComparePage } from "./pages/Compare";
import { OverviewPage } from "./pages/Overview";
import { PlayerPage } from "./pages/Player";
import { PlayersPage } from "./pages/Players";
import { QualityPage } from "./pages/Quality";
import { ScenariosPage } from "./pages/Scenarios";
import { TeamPage } from "./pages/Team";
import { TeamsPage } from "./pages/Teams";
import { LangProvider } from "./i18n";
import { initTheme } from "./theme";

initTheme();
const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: 1 } } });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <LangProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<OverviewPage />} />
            <Route path="teams" element={<TeamsPage />} />
            <Route path="teams/:name" element={<TeamPage />} />
            <Route path="players" element={<PlayersPage />} />
            <Route path="players/:id" element={<PlayerPage />} />
            <Route path="compare" element={<ComparePage />} />
            <Route path="scenarios" element={<ScenariosPage />} />
            <Route path="ask" element={<AskPage />} />
            <Route path="quality" element={<QualityPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
      </LangProvider>
    </QueryClientProvider>
  </StrictMode>,
);
