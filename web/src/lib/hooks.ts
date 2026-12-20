import { useCallback, useEffect, useRef, useState } from "react";
import type { DependencyList } from "react";
import { errorMessage } from "./format";

export interface AsyncResource<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  refreshing: boolean;
  reload: () => void;
}

interface AsyncState<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  refreshing: boolean;
}

export function useAsync<T>(load: () => Promise<T>, deps: DependencyList): AsyncResource<T> {
  const [state, setState] = useState<AsyncState<T>>({
    data: null,
    error: null,
    loading: true,
    refreshing: false,
  });
  const [nonce, setNonce] = useState(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    let cancelled = false;
    setState(previous =>
      previous.data === null
        ? { data: null, error: null, loading: true, refreshing: false }
        : { data: previous.data, error: null, loading: false, refreshing: true },
    );
    loadRef
      .current()
      .then(data => {
        if (!cancelled) setState({ data, error: null, loading: false, refreshing: false });
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setState(previous => ({
            data: previous.data,
            error: errorMessage(error),
            loading: false,
            refreshing: false,
          }));
        }
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);

  const reload = useCallback(() => setNonce(value => value + 1), []);
  return { ...state, reload };
}

export interface ToastMessage {
  id: number;
  tone: "ok" | "error";
  message: string;
}

export interface ToastControls {
  toast: ToastMessage | null;
  showToast: (tone: "ok" | "error", message: string) => void;
  dismissToast: () => void;
}

export function useToast(timeoutMs = 4200): ToastControls {
  const [toast, setToast] = useState<ToastMessage | null>(null);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), timeoutMs);
    return () => window.clearTimeout(timer);
  }, [toast, timeoutMs]);

  const showToast = useCallback((tone: "ok" | "error", message: string) => {
    setToast({ id: Date.now(), tone, message });
  }, []);
  const dismissToast = useCallback(() => setToast(null), []);

  return { toast, showToast, dismissToast };
}
