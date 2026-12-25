import { useCallback, useEffect, useState, type FormEvent } from "react";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { ApiError, sourcesApi, type Source } from "../services/api";

const ROLE_OPTIONS = ["user", "reviewer", "admin"] as const;

// Matches github.com/<owner>/<repo>, with or without a leading https://,
// trailing .git, or trailing slash - lets someone paste a URL straight from
// their browser instead of having to split it into owner/repo by hand.
const GITHUB_URL_RE = /github\.com[/:]([^/]+)\/([^/.]+)(?:\.git)?\/?$/;

const STATUS_STYLES: Record<Source["status"], string> = {
  pending: "bg-amber-100 text-amber-800",
  processing: "bg-blue-100 text-blue-800",
  ready: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  rejected: "bg-slate-200 text-slate-700",
};

export default function Sources() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [sources, setSources] = useState<Source[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [urlInput, setUrlInput] = useState("");
  const [owner, setOwner] = useState("");
  const [repo, setRepo] = useState("");
  const [ref, setRef] = useState("HEAD");
  const [allowedRoles, setAllowedRoles] = useState<string[]>(["user"]);
  const [isSubmitting, setIsSubmitting] = useState(false);

  function handleUrlChange(value: string) {
    setUrlInput(value);
    const match = value.trim().match(GITHUB_URL_RE);
    if (match) {
      setOwner(match[1]);
      setRepo(match[2]);
    }
  }

  const load = useCallback(async () => {
    try {
      setSources(await sourcesApi.list());
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load sources.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    // Sources move pending -> processing -> ready/failed on their own once
    // approved (background ingestion, see api/v1/sources.py); poll so that
    // shows up without the user manually refreshing.
    const interval = setInterval(load, 3000);
    return () => clearInterval(interval);
  }, [load]);

  function toggleRole(role: string) {
    setAllowedRoles((prev) =>
      prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role]
    );
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await sourcesApi.create(owner.trim(), repo.trim(), ref.trim() || "HEAD", allowedRoles);
      setUrlInput("");
      setOwner("");
      setRepo("");
      setRef("HEAD");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create source.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleApprove(id: string) {
    try {
      await sourcesApi.approve(id);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not approve source.");
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Delete this source? This removes it and its index entries (not the GitHub repo).")) {
      return;
    }
    try {
      await sourcesApi.remove(id);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete source.");
    }
  }

  return (
    <Layout>
      <div className="mx-auto max-w-3xl space-y-6 px-6 py-8">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Sources</h2>
          <p className="text-sm text-slate-500">
            Connect a GitHub repo. New sources stay pending until an admin approves them (§11).
          </p>
        </div>

        <form onSubmit={handleCreate} className="space-y-3 rounded-xl bg-white p-5 shadow-sm">
          <div>
            <label className="block text-sm font-medium text-slate-700">
              GitHub repo URL <span className="font-normal text-slate-400">(or fill in the two fields below yourself)</span>
            </label>
            <input
              value={urlInput}
              onChange={(e) => handleUrlChange(e.target.value)}
              placeholder="https://github.com/kubernetes/kubernetes"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-slate-700">
                Owner <span className="font-normal text-slate-400">(the GitHub user/org, not your name)</span>
              </label>
              <input
                required
                value={owner}
                onChange={(e) => setOwner(e.target.value)}
                placeholder="e.g. kubernetes"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700">
                Repo <span className="font-normal text-slate-400">(name only, not a URL)</span>
              </label>
              <input
                required
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
                placeholder="e.g. kubernetes"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700">
              Branch / ref{" "}
              <span className="font-normal text-slate-400">
                (leave as HEAD unless you need a specific branch - branch names are case-sensitive)
              </span>
            </label>
            <input
              value={ref}
              onChange={(e) => setRef(e.target.value)}
              placeholder="HEAD"
              autoCapitalize="off"
              autoCorrect="off"
              spellCheck={false}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700">Who can search this source</label>
            <div className="mt-1 flex gap-4">
              {ROLE_OPTIONS.map((role) => (
                <label key={role} className="flex items-center gap-1.5 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={allowedRoles.includes(role)}
                    onChange={() => toggleRole(role)}
                  />
                  {role}
                </label>
              ))}
            </div>
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <button
            type="submit"
            disabled={isSubmitting || allowedRoles.length === 0}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {isSubmitting ? "Adding..." : "Add source"}
          </button>
        </form>

        <div className="space-y-3">
          {isLoading && <p className="text-sm text-slate-500">Loading...</p>}
          {!isLoading && sources.length === 0 && (
            <p className="text-sm text-slate-500">No sources yet.</p>
          )}
          {sources.map((s) => (
            <div key={s.id} className="rounded-xl bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <div>
                  <p className="font-medium text-slate-900">
                    {s.owner}/{s.repo}
                    <span className="ml-2 text-xs text-slate-400">@{s.ref}</span>
                  </p>
                  <p className="text-xs text-slate-500">
                    {s.status === "ready"
                      ? `${s.files_indexed} files, ${s.chunks_indexed} chunks - ${s.commit_sha?.slice(0, 7)}`
                      : s.error_message ?? " "}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-1 text-xs font-medium ${STATUS_STYLES[s.status]}`}
                  >
                    {s.status}
                  </span>
                  {isAdmin && s.status === "pending" && (
                    <button
                      onClick={() => handleApprove(s.id)}
                      className="rounded-md bg-slate-900 px-3 py-1 text-xs font-medium text-white hover:bg-slate-800"
                    >
                      Approve
                    </button>
                  )}
                  {isAdmin && (
                    <button
                      onClick={() => handleDelete(s.id)}
                      className="rounded-md border border-red-200 px-3 py-1 text-xs font-medium text-red-600 hover:bg-red-50"
                    >
                      Delete
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </Layout>
  );
}
