import { useCallback, useEffect, useRef, useState } from 'react';
import { MotionConfig } from 'framer-motion';
import { useBackendHealth } from './hooks/useBackendHealth';
import { CommandLayout } from './layouts/CommandLayout';
import { AdversarialLabPage } from './pages/AdversarialLabPage';
import { DashboardPage, type HistoryQueryState } from './pages/DashboardPage';
import { EvidenceExplorerPage } from './pages/EvidenceExplorerPage';
import { LandingPage } from './pages/LandingPage';
import { LiveDebatePage } from './pages/LiveDebatePage';
import { NewDebatePage } from './pages/NewDebatePage';
import { VerdictsPage } from './pages/VerdictsPage';
import {
  ApiError,
  fetchDebateDetail,
  fetchDebateHistory,
  submitDebate,
} from './services/api';
import type {
  AppRoute,
  DebateRequest,
  DebateResponse,
  PersistedDebateSummary,
} from './types/api';

const ROUTE_HASH: Record<AppRoute, string> = {
  landing: '#/',
  dashboard: '#/dashboard',
  'new-debate': '#/debate/new',
  'live-debate': '#/debate/live',
  evidence: '#/evidence',
  verdicts: '#/verdicts',
  adversarial: '#/adversarial',
};

function routeFromHash(hash: string): AppRoute {
  const entry = (Object.entries(ROUTE_HASH) as [AppRoute, string][]).find(
    ([, h]) => h === hash,
  );
  return entry ? entry[0] : 'landing';
}

const DEFAULT_HISTORY_QUERY: HistoryQueryState = {
  search: '',
  status: 'all',
  verdict: 'all',
  sort: 'newest',
  offset: 0,
  limit: 10,
};

export function App() {
  const [route, setRoute] = useState<AppRoute>(() => routeFromHash(window.location.hash));
  const [history, setHistory] = useState<PersistedDebateSummary[]>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyHasMore, setHistoryHasMore] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<ApiError | null>(null);
  const [historyQuery, setHistoryQuery] = useState<HistoryQueryState>(DEFAULT_HISTORY_QUERY);

  const [activeDebate, setActiveDebate] = useState<DebateResponse | null>(null);
  const [debateSource, setDebateSource] = useState<'live' | 'reopened' | null>(null);
  const [loadingMode, setLoadingMode] = useState<'live' | 'reopened'>('live');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<ApiError | null>(null);
  const [lastPayload, setLastPayload] = useState<DebateRequest | null>(null);
  const [presetAdversarial, setPresetAdversarial] = useState(false);
  const inFlightRef = useRef(false);

  const healthState = useBackendHealth();

  const loadHistory = useCallback(async (query: HistoryQueryState) => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const data = await fetchDebateHistory({
        limit: query.limit,
        offset: query.offset,
        sort: query.sort,
        search: query.search,
        status: query.status,
        verdict: query.verdict,
      });
      setHistory(data.items);
      setHistoryTotal(data.total);
      setHistoryHasMore(data.has_more);
    } catch (err) {
      setHistoryError(
        err instanceof ApiError
          ? err
          : new ApiError({ message: 'Unable to load saved debate history.' }),
      );
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (route === 'dashboard') {
      void loadHistory(historyQuery);
    }
  }, [route, historyQuery, loadHistory]);

  useEffect(() => {
    const onHashChange = () => setRoute(routeFromHash(window.location.hash));
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const navigate = useCallback((target: AppRoute) => {
    setRoute(target);
    if (window.location.hash !== ROUTE_HASH[target]) {
      window.location.hash = ROUTE_HASH[target];
    }
    window.scrollTo?.({ top: 0 });
  }, []);

  const updateHistoryQuery = useCallback((patch: Partial<HistoryQueryState>) => {
    setHistoryQuery((prev) => ({ ...prev, ...patch }));
  }, []);

  const handleDebateSubmit = useCallback(
    async (payload: DebateRequest) => {
      if (inFlightRef.current) return;
      inFlightRef.current = true;
      setLoadingMode('live');
      setIsSubmitting(true);
      setSubmitError(null);
      setLastPayload(payload);
      setPresetAdversarial(false);
      navigate('live-debate');

      try {
        const result = await submitDebate(payload);
        setActiveDebate(result);
        setDebateSource('live');
        void loadHistory(historyQuery);
      } catch (err) {
        const apiErr =
          err instanceof ApiError
            ? err
            : new ApiError({ message: 'Unexpected error while submitting debate.' });
        setSubmitError(apiErr);
      } finally {
        inFlightRef.current = false;
        setIsSubmitting(false);
      }
    },
    [navigate, loadHistory, historyQuery],
  );

  const handleOpenSavedDebate = useCallback(
    async (debateId: string) => {
      setLoadingMode('reopened');
      setIsSubmitting(true);
      setSubmitError(null);
      navigate('live-debate');
      try {
        const detail = await fetchDebateDetail(debateId);
        setActiveDebate(detail.debate);
        setDebateSource('reopened');
      } catch (err) {
        setSubmitError(
          err instanceof ApiError
            ? err
            : new ApiError({ message: 'Unable to reopen saved debate.' }),
        );
      } finally {
        setIsSubmitting(false);
      }
    },
    [navigate],
  );

  const handleRetry = useCallback(() => {
    if (lastPayload) {
      void handleDebateSubmit(lastPayload);
    } else {
      navigate('new-debate');
    }
  }, [lastPayload, handleDebateSubmit, navigate]);

  const handleStartAdversarial = useCallback(() => {
    setPresetAdversarial(true);
    setSubmitError(null);
    navigate('new-debate');
  }, [navigate]);

  return (
    <MotionConfig reducedMotion="user">
      {route === 'landing' ? (
        <LandingPage
          onNavigate={navigate}
          backendOnline={healthState.status === 'online'}
        />
      ) : (
        <CommandLayout
          route={route}
          onNavigate={navigate}
          healthState={healthState}
          hasActiveDebate={activeDebate !== null}
        >
          {route === 'dashboard' && (
            <DashboardPage
              healthState={healthState}
              history={history}
              historyTotal={historyTotal}
              historyHasMore={historyHasMore}
              historyLoading={historyLoading}
              historyError={historyError}
              historyQuery={historyQuery}
              onUpdateHistoryQuery={updateHistoryQuery}
              onRefreshHistory={() => void loadHistory(historyQuery)}
              onOpenDebate={(id) => void handleOpenSavedDebate(id)}
              onNavigate={navigate}
            />
          )}
          {route === 'new-debate' && (
            <NewDebatePage
              key={presetAdversarial ? 'adv-preset' : 'normal'}
              isSubmitting={isSubmitting}
              submitError={submitError}
              initialAdversarialEnabled={presetAdversarial}
              onSubmitDebate={handleDebateSubmit}
            />
          )}
          {route === 'live-debate' && (
            <LiveDebatePage
              debate={activeDebate}
              isLoading={isSubmitting}
              loadingMode={loadingMode}
              debateSource={debateSource}
              error={submitError}
              onRetry={handleRetry}
              onNavigate={navigate}
            />
          )}
          {route === 'evidence' && (
            <EvidenceExplorerPage debate={activeDebate} onNavigate={navigate} />
          )}
          {route === 'verdicts' && (
            <VerdictsPage debate={activeDebate} onNavigate={navigate} />
          )}
          {route === 'adversarial' && (
            <AdversarialLabPage
              debate={activeDebate}
              onStartAdversarialDebate={handleStartAdversarial}
              onNavigate={navigate}
            />
          )}
        </CommandLayout>
      )}
    </MotionConfig>
  );
}
