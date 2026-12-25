import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";
import ProtectedRoute from "./components/ProtectedRoute";
import { AuthProvider } from "./context/AuthContext";
import Chat from "./pages/Chat";
import Login from "./pages/Login";
import Reviews from "./pages/Reviews";
import Sources from "./pages/Sources";
import Usage from "./pages/Usage";

function withProtection(element: JSX.Element) {
  return <ProtectedRoute>{element}</ProtectedRoute>;
}

export default function App() {
  return (
    <Router>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/sources" element={withProtection(<Sources />)} />
          <Route path="/chat" element={withProtection(<Chat />)} />
          <Route path="/reviews" element={withProtection(<Reviews />)} />
          <Route path="/usage" element={withProtection(<Usage />)} />
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Routes>
      </AuthProvider>
    </Router>
  );
}
