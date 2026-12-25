import { useCallback, useEffect, useState } from "react";
import Layout from "../components/Layout";
import { ApiError, reviewsApi, type ReviewItem } from "../services/api";

export default function Reviews() {
  const [items, setItems] = useState<ReviewItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await reviewsApi.list());
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load reviews.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const interval = setInterval(load, 5000);
    return () => clearInterval(interval);
  }, [load]);

  async function decide(id: string, decision: "approved" | "edited" | "rejected", finalAnswer?: string) {
    setBusyId(id);
    try {
      await reviewsApi.decide(id, decision, finalAnswer);
      setEditingId(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not resolve review item.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <Layout>
      <div className="mx-auto max-w-3xl space-y-4 px-6 py-8">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Reviews</h2>
          <p className="text-sm text-slate-500">
            Low-confidence or contradicted answers, paused for sign-off (§11).
          </p>
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}
        {isLoading && <p className="text-sm text-slate-500">Loading...</p>}
        {!isLoading && items.length === 0 && (
          <p className="text-sm text-slate-500">Nothing pending review.</p>
        )}

        {items.map((item) => (
          <div key={item.id} className="space-y-3 rounded-xl bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <p className="text-sm font-medium text-slate-900">{item.question}</p>
              <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-700">
                {item.reason}
              </span>
            </div>
            <p className="whitespace-pre-wrap rounded-md bg-slate-50 p-3 text-sm text-slate-700">
              {item.draft_answer}
            </p>
            <div className="flex gap-3 text-xs text-slate-500">
              <span>confidence: {item.confidence?.toFixed(2) ?? "N/A"}</span>
              <span>groundedness: {item.groundedness?.toFixed(2) ?? "N/A"}</span>
              <span>{item.evidence.length} evidence item(s)</span>
            </div>

            {editingId === item.id ? (
              <div className="space-y-2">
                <textarea
                  value={editText}
                  onChange={(e) => setEditText(e.target.value)}
                  rows={3}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  placeholder="Corrected answer..."
                />
                <div className="flex gap-2">
                  <button
                    disabled={busyId === item.id || !editText.trim()}
                    onClick={() => decide(item.id, "edited", editText)}
                    className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                  >
                    Save edit
                  </button>
                  <button
                    onClick={() => setEditingId(null)}
                    className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex gap-2">
                <button
                  disabled={busyId === item.id}
                  onClick={() => decide(item.id, "approved")}
                  className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                >
                  Approve
                </button>
                <button
                  disabled={busyId === item.id}
                  onClick={() => {
                    setEditingId(item.id);
                    setEditText(item.draft_answer);
                  }}
                  className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 disabled:opacity-50"
                >
                  Edit
                </button>
                <button
                  disabled={busyId === item.id}
                  onClick={() => decide(item.id, "rejected")}
                  className="rounded-md border border-red-200 px-3 py-1.5 text-xs font-medium text-red-600 disabled:opacity-50"
                >
                  Reject
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </Layout>
  );
}
