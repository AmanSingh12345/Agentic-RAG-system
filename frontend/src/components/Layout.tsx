import type { ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function navClass({ isActive }: { isActive: boolean }): string {
  return `rounded-md px-3 py-1.5 text-sm font-medium ${
    isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
  }`;
}

export default function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const canReview = user?.role === "reviewer" || user?.role === "admin";

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="flex items-center justify-between border-b bg-white px-6 py-3">
        <div className="flex items-center gap-6">
          <h1 className="text-lg font-semibold text-slate-900">Agentic RAG</h1>
          <nav className="flex items-center gap-1">
            <NavLink to="/sources" className={navClass}>
              Sources
            </NavLink>
            <NavLink to="/chat" className={navClass}>
              Chat
            </NavLink>
            {canReview && (
              <NavLink to="/reviews" className={navClass}>
                Reviews
              </NavLink>
            )}
            <NavLink to="/usage" className={navClass}>
              Usage
            </NavLink>
          </nav>
        </div>
        <div className="flex items-center gap-4 text-sm text-slate-600">
          <span>{user?.role}</span>
          <button onClick={handleLogout} className="font-medium text-slate-900 hover:underline">
            Log out
          </button>
        </div>
      </header>
      <main className="flex-1">{children}</main>
    </div>
  );
}
