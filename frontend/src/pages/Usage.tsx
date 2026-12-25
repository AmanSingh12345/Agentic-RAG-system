import { useEffect, useState } from "react";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { usageApi, type MyUsage, type UsageSummary } from "../services/api";

const BUDGET_STYLES: Record<MyUsage["budget_level"], string> = {
  ok: "bg-green-100 text-green-800",
  warn: "bg-amber-100 text-amber-800",
  blocked: "bg-red-100 text-red-800",
};

function ProgressBar({ used, limit }: { used: number; limit: number }) {
  const pct = Math.min(100, (used / limit) * 100);
  const color = pct >= 100 ? "bg-red-500" : pct >= 80 ? "bg-amber-500" : "bg-slate-900";
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
      <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export default function Usage() {
  const { user } = useAuth();
  const [mine, setMine] = useState<MyUsage | null>(null);
  const [summary, setSummary] = useState<UsageSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    usageApi.me().then(setMine).catch(() => setError("Could not load usage."));
    if (user?.role === "admin") {
      usageApi.summary().then(setSummary).catch(() => {});
    }
  }, [user]);

  return (
    <Layout>
      <div className="mx-auto max-w-3xl space-y-6 px-6 py-8">
        <h2 className="text-xl font-semibold text-slate-900">Usage</h2>
        {error && <p className="text-sm text-red-600">{error}</p>}

        {mine && (
          <div className="space-y-4 rounded-xl bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">
                Your usage (last {mine.period_days} days)
              </h3>
              <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${BUDGET_STYLES[mine.budget_level]}`}>
                budget: {mine.budget_level}
              </span>
            </div>
            <dl className="grid grid-cols-3 gap-4 text-sm">
              <div>
                <dt className="text-slate-500">Calls</dt>
                <dd className="font-medium text-slate-900">{mine.calls}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Input tokens</dt>
                <dd className="font-medium text-slate-900">{mine.input_tokens}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Output tokens</dt>
                <dd className="font-medium text-slate-900">{mine.output_tokens}</dd>
              </div>
            </dl>
            <div>
              <div className="mb-1 flex justify-between text-xs text-slate-500">
                <span>Daily</span>
                <span>
                  {mine.daily_used} / {mine.daily_limit}
                </span>
              </div>
              <ProgressBar used={mine.daily_used} limit={mine.daily_limit} />
            </div>
            <div>
              <div className="mb-1 flex justify-between text-xs text-slate-500">
                <span>Monthly</span>
                <span>
                  {mine.monthly_used} / {mine.monthly_limit}
                </span>
              </div>
              <ProgressBar used={mine.monthly_used} limit={mine.monthly_limit} />
            </div>
          </div>
        )}

        {summary && (
          <div className="space-y-4 rounded-xl bg-white p-5 shadow-sm">
            <h3 className="text-sm font-semibold text-slate-900">
              Admin summary (last {summary.period_days} days)
            </h3>
            <dl className="grid grid-cols-3 gap-4 text-sm">
              <div>
                <dt className="text-slate-500">Total calls</dt>
                <dd className="font-medium text-slate-900">{summary.total_calls}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Cache hit rate</dt>
                <dd className="font-medium text-slate-900">{(summary.cache_hit_rate * 100).toFixed(0)}%</dd>
              </div>
              <div>
                <dt className="text-slate-500">Latency p50 / p95</dt>
                <dd className="font-medium text-slate-900">
                  {summary.latency_p50_ms?.toFixed(0) ?? "-"} / {summary.latency_p95_ms?.toFixed(0) ?? "-"} ms
                </dd>
              </div>
            </dl>

            <div className="grid grid-cols-3 gap-4 border-t pt-4 text-xs">
              <div>
                <p className="mb-1 font-medium text-slate-700">By model</p>
                {summary.by_model.map((m) => (
                  <p key={m.model} className="text-slate-500">
                    {m.model}: {m.calls} calls, {m.tokens} tok
                  </p>
                ))}
              </div>
              <div>
                <p className="mb-1 font-medium text-slate-700">By node</p>
                {summary.by_node.map((n) => (
                  <p key={n.node} className="text-slate-500">
                    {n.node}: {n.calls} calls, {n.tokens} tok
                  </p>
                ))}
              </div>
              <div>
                <p className="mb-1 font-medium text-slate-700">By user</p>
                {summary.by_user.map((u) => (
                  <p key={u.user_id} className="truncate text-slate-500">
                    {u.user_id.slice(0, 8)}...: {u.calls} calls
                  </p>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
}
