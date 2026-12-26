import { useCallback, useEffect, useState } from 'react';
import { ApiError, fetchHealth } from '../services/api';
import type { HealthResponse } from '../types/api';

export interface BackendHealthState {
  health: HealthResponse | null;
  status: 'checking' | 'online' | 'offline';
  error: string | null;
  lastChecked: string | null;
  refresh: () => Promise<void>;
}

export function useBackendHealth(): BackendHealthState {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [status, setStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [error, setError] = useState<string | null>(null);
  const [lastChecked, setLastChecked] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setStatus('checking');
    setError(null);
    try {
      const data = await fetchHealth();
      setHealth(data);
      setStatus('online');
      setLastChecked(new Date().toISOString());
    } catch (err) {
      setHealth(null);
      setStatus('offline');
      setError(err instanceof ApiError ? err.message : 'Unable to check backend health.');
      setLastChecked(new Date().toISOString());
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { health, status, error, lastChecked, refresh };
}
