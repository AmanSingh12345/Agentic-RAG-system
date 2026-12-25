import { useEffect, useState, type FormEvent } from "react";
import Layout from "../components/Layout";
import { ApiError, chatApi, sourcesApi, type ChatResponse, type Source } from "../services/api";

const BAND_STYLES: Record<string, string> = {
  high: "bg-green-100 text-green-800",
  medium: "bg-amber-100 text-amber-800",
  low: "bg-red-100 text-red-800",
};

interface Turn {
  id: string;
  question: string;
  status: "streaming" | "awaiting_approval" | "pending_review" | "done" | "error";
  response?: ChatResponse;
  proposedQuery?: string;
  runId?: string;
  progress?: string;
  reviewItemId?: string;
  errorDetail?: string;
}

export default function Chat() {
  const [sources, setSources] = useState<Source[]>([]);
  const [selectedSourceIds, setSelectedSourceIds] = useState<string[]>([]);
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    sourcesApi
      .list()
      .then((all) => setSources(all.filter((s) => s.status === "ready")))
      .catch(() => {});
  }, []);

  function updateTurn(id: string, patch: Partial<Turn>) {
    setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, ...patch } : t)));
  }

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;

    const id = crypto.randomUUID();
    const q = question;
    setQuestion("");
    setTurns((prev) => [...prev, { id, question: q, status: "streaming" }]);
    setIsBusy(true);

    try {
      await chatApi.ask(q, selectedSourceIds, (evt) => {
        if (evt.event === "evidence") return; // shown as part of the final "done" response below
        if (evt.event === "status") return updateTurn(id, { progress: evt.data.message });
        if (evt.event === "approval_required") {
          updateTurn(id, {
            status: "awaiting_approval",
            proposedQuery: evt.data.proposed_query,
            runId: evt.data.run_id,
          });
        } else if (evt.event === "pending_review") {
          updateTurn(id, { status: "pending_review", reviewItemId: evt.data.review_item_id });
        } else if (evt.event === "done") {
          updateTurn(id, { status: "done", response: evt.data });
        } else if (evt.event === "error") {
          updateTurn(id, { status: "error", errorDetail: evt.data.detail });
        }
      });
    } catch (err) {
      updateTurn(id, { status: "error", errorDetail: err instanceof ApiError ? err.message : "Request failed." });
    } finally {
      setIsBusy(false);
    }
  }

  async function handleDecision(turn: Turn, approved: boolean) {
    if (!turn.runId) return;
    setIsBusy(true);
    updateTurn(turn.id, { status: "streaming", progress: undefined });
    try {
      await chatApi.decide(turn.runId, approved, (evt) => {
        if (evt.event === "evidence") return;
        if (evt.event === "status") return updateTurn(turn.id, { progress: evt.data.message });
        if (evt.event === "approval_required") {
          updateTurn(turn.id, { status: "awaiting_approval", proposedQuery: evt.data.proposed_query });
        } else if (evt.event === "pending_review") {
          updateTurn(turn.id, { status: "pending_review", reviewItemId: evt.data.review_item_id });
        } else if (evt.event === "done") {
          updateTurn(turn.id, { status: "done", response: evt.data });
        } else if (evt.event === "error") {
          updateTurn(turn.id, { status: "error", errorDetail: evt.data.detail });
        }
      });
    } catch (err) {
      updateTurn(turn.id, {
        status: "error",
        errorDetail: err instanceof ApiError ? err.message : "Request failed.",
      });
    } finally {
      setIsBusy(false);
    }
  }

  function toggleSource(id: string) {
    setSelectedSourceIds((prev) => (prev.includes(id) ? prev.filter((s) => s !== id) : [...prev, id]));
  }

  return (
    <Layout>
      <div className="mx-auto flex h-[calc(100vh-57px)] max-w-3xl flex-col px-6 py-6">
        <div className="mb-3 flex flex-wrap gap-2">
          {sources.length === 0 && (
            <p className="text-sm text-slate-400">
              No ready sources yet - add one on the Sources page first (or ask without one for a
              greeting).
            </p>
          )}
          {sources.map((s) => (
            <button
              key={s.id}
              onClick={() => toggleSource(s.id)}
              className={`rounded-full border px-3 py-1 text-xs font-medium ${
                selectedSourceIds.includes(s.id)
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-300 text-slate-600"
              }`}
            >
              {s.owner}/{s.repo}
            </button>
          ))}
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto">
          {turns.map((turn) => (
            <div key={turn.id} className="space-y-2">
              <div className="ml-auto max-w-lg rounded-2xl bg-slate-900 px-4 py-2 text-sm text-white">
                {turn.question}
              </div>

              {turn.status === "streaming" && (
                <p className="text-sm text-slate-400">{turn.progress ?? "Thinking..."}</p>
              )}

              {turn.status === "awaiting_approval" && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
                  <p className="text-sm text-amber-900">
                    Search external websites for this?
                  </p>
                  <p className="mt-1 rounded bg-white px-3 py-2 text-sm font-mono text-slate-800">
                    {turn.proposedQuery}
                  </p>
                  <div className="mt-3 flex gap-2">
                    <button
                      disabled={isBusy}
                      onClick={() => handleDecision(turn, true)}
                      className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                    >
                      Approve search
                    </button>
                    <button
                      disabled={isBusy}
                      onClick={() => handleDecision(turn, false)}
                      className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 disabled:opacity-50"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              )}

              {turn.status === "pending_review" && (
                <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
                  Waiting for reviewer approval (item{" "}
                  <span className="font-mono">{turn.reviewItemId}</span>).
                </div>
              )}

              {turn.status === "error" && (
                <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
                  {turn.errorDetail}
                </div>
              )}

              {turn.status === "done" && turn.response && (
                <div className="max-w-xl space-y-2 rounded-2xl border bg-white p-4">
                  <p className="whitespace-pre-wrap text-sm text-slate-800">{turn.response.answer}</p>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">
                      source: {turn.response.source_used}
                    </span>
                    {turn.response.band ? (
                      <span className={`rounded-full px-2 py-0.5 ${BAND_STYLES[turn.response.band]}`}>
                        confidence: {turn.response.band} (
                        {turn.response.confidence?.toFixed(2)})
                      </span>
                    ) : (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-500">
                        confidence: N/A
                      </span>
                    )}
                    {turn.response.groundedness !== null && (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">
                        groundedness: {turn.response.groundedness.toFixed(2)}
                      </span>
                    )}
                  </div>
                  {turn.response.evidence.length > 0 && (
                    <div className="space-y-1 border-t pt-2">
                      {turn.response.evidence.map((e) => (
                        <div key={e.id} className="text-xs text-slate-500">
                          <span className="font-mono text-slate-700">[{e.id}]</span> {e.title}
                          {e.url && (
                            <a
                              href={e.url}
                              target="_blank"
                              rel="noreferrer"
                              className="ml-1 text-blue-600 hover:underline"
                            >
                              link
                            </a>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>

        <form onSubmit={handleAsk} className="mt-4 flex gap-2">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask something..."
            disabled={isBusy}
            className="flex-1 rounded-full border border-slate-300 px-4 py-2 text-sm focus:border-slate-500 focus:outline-none disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={isBusy || !question.trim()}
            className="rounded-full bg-slate-900 px-5 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Ask
          </button>
        </form>
      </div>
    </Layout>
  );
}
