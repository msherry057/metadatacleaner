"use client";

import { useEffect, useState } from "react";
import {
  ApiClientError,
  fetchBackendHealth,
  type HealthResponse,
} from "@/lib/api-client";
import { Spinner } from "@/components/ui/spinner";
import { StatusBadge } from "@/components/ui/status-badge";

type ConnectionState =
  | { kind: "checking" }
  | { kind: "connected"; payload: HealthResponse }
  | { kind: "error"; message: string };

export function SystemStatus() {
  const [state, setState] = useState<ConnectionState>({ kind: "checking" });
  const [refreshTick, setRefreshTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function checkHealth() {
      try {
        const payload = await fetchBackendHealth(controller.signal);
        setState({ kind: "connected", payload });
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        const message =
          error instanceof ApiClientError
            ? error.message
            : "Backend health check failed.";
        setState({ kind: "error", message });
      }
    }

    void checkHealth();

    return () => controller.abort();
  }, [refreshTick]);

  const badge =
    state.kind === "connected" ? (
      <StatusBadge variant="connected" label="Connected" showDot />
    ) : state.kind === "checking" ? (
      <StatusBadge variant="checking" label="Checking" showDot />
    ) : (
      <StatusBadge variant="offline" label="Unreachable" showDot />
    );

  return (
    <section
      aria-label="Backend connectivity"
      className="mrl-panel overflow-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-3">
        <div className="flex items-center gap-3">
          <h2 className="text-xs font-semibold tracking-wider text-[var(--mrl-ink-secondary)] uppercase">
            Analysis Service
          </h2>
          {badge}
        </div>
        <button
          type="button"
          disabled={state.kind === "checking"}
          onClick={() => {
            setState({ kind: "checking" });
            setRefreshTick((tick) => tick + 1);
          }}
          className="mrl-btn-secondary min-h-8 px-3 py-1 text-xs"
        >
          {state.kind === "checking" && <Spinner className="h-3.5 w-3.5" />}
          {state.kind === "checking" ? "Checking..." : "Recheck"}
        </button>
      </div>

      <dl className="grid grid-cols-1 divide-y divide-[var(--mrl-border)] text-xs sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        <div className="min-w-0 p-5">
          <dt className="mrl-section-kicker">Status</dt>
          <dd className="mt-1.5 break-words text-[var(--mrl-ink)]">
            {state.kind === "checking" && "Checking..."}
            {state.kind === "connected" && state.payload.status}
            {state.kind === "error" && state.message}
          </dd>
        </div>

        <div className="min-w-0 p-5">
          <dt className="mrl-section-kicker">Service</dt>
          <dd className="mt-1.5 break-words text-[var(--mrl-ink)]">
            {state.kind === "connected"
              ? `${state.payload.service} (${state.payload.version})`
              : "-"}
          </dd>
        </div>

        <div className="min-w-0 p-5">
          <dt className="mrl-section-kicker">Checked (UTC)</dt>
          <dd className="mt-1.5 break-all tabular-nums text-[var(--mrl-ink-secondary)]">
            {state.kind === "connected" ? state.payload.timestamp : "-"}
          </dd>
        </div>
      </dl>
    </section>
  );
}
