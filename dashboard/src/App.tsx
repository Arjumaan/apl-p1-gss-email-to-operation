import { useState, type FormEvent } from "react";
import {
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import {
  ClipboardList,
  FileCheck2,
  HelpCircle,
  Monitor,
  ChartNoAxesCombined,
  Settings as SettingsIcon,
  Menu,
  X,
  LogOut,
  Anchor,
  WifiOff,
} from "lucide-react";
import { api, queryClient, unwrap } from "./api/client";
import { setSession, useSession, type User } from "./auth";
import { useHealth, useOnline } from "./api/hooks";
import { Boards, NeedsReview, Manager, Settings } from "./pages";
import { Approvals } from "./Approvals";
import { BranchScreen } from "./BranchScreen";
const nav = [
  { to: "/boards", label: "Boards", icon: ClipboardList },
  { to: "/approvals", label: "Approvals", icon: FileCheck2 },
  { to: "/needs-review", label: "Needs Review", icon: HelpCircle },
  { to: "/branch-screen", label: "Branch Screen", icon: Monitor },
  { to: "/manager", label: "Manager", icon: ChartNoAxesCombined },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
];
function Protected() {
  const session = useSession();
  const location = useLocation();
  return session ? (
    <Layout />
  ) : (
    <Navigate to="/login" replace state={{ from: location.pathname }} />
  );
}
function ManagerGuard() {
  const session = useSession();
  return session?.user.role === "staff" ? (
    <div className="state">
      <h1>Manager access required</h1>
      <p>This overview is available to managers and administrators.</p>
      <NavLink to="/boards" className="button">
        Back to boards
      </NavLink>
    </div>
  ) : (
    <Manager />
  );
}
function Layout() {
  const session = useSession();
  const health = useHealth();
  const online = useOnline();
  const [menu, setMenu] = useState(false);
  const user = session?.user;
  const initials = user?.name
    .split(" ")
    .map((n) => n[0])
    .slice(0, 2)
    .join("");
  const connected = online && health.isSuccess && !health.isError;
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      {menu && (
        <button
          className="menu-backdrop"
          aria-label="Close navigation"
          onClick={() => setMenu(false)}
        />
      )}
      <aside
        id="workspace-navigation"
        className={menu ? "sidebar is-open" : "sidebar"}
      >
        <div className="brand">
          <span className="brand-mark">
            <Anchor size={23} />
          </span>
          <div>
            <strong>GSS</strong>
            <span>OPERATIONS</span>
          </div>
          <button
            className="mobile-only icon-button"
            aria-label="Close menu"
            onClick={() => setMenu(false)}
          >
            <X />
          </button>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {nav
            .filter((n) => n.to !== "/manager" || user?.role !== "staff")
            .map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                onClick={() => setMenu(false)}
                className={({ isActive }) =>
                  isActive ? "nav-link active" : "nav-link"
                }
              >
                <n.icon size={19} />
                {n.label}
              </NavLink>
            ))}
        </nav>
        <div className="sidebar-foot">
          <div className="live-indicator">
            <span
              className={connected ? "dot connected" : "dot disconnected"}
            />
            {connected
              ? "Workspace connected"
              : online && health.isPending
                ? "Connecting…"
                : "Connection lost"}
          </div>
          <p>Global Shipping Services</p>
          <span>From inbox to action.</span>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="topbar-title">
            <button
              className="icon-button mobile-only"
              aria-label="Open navigation"
              aria-expanded={menu}
              aria-controls="workspace-navigation"
              onClick={() => setMenu(true)}
            >
              <Menu />
            </button>
            <span>GSS Operations</span>
            <span className="topbar-divider">/</span>
            <span className="muted">Team workspace</span>
          </div>
          <div className="user-block">
            <div className="user-details">
              <strong>{user?.name}</strong>
              <span>
                {user?.department || "All departments"} · {user?.role}
              </span>
            </div>
            <span className="avatar">{initials}</span>
            <button
              className="icon-button"
              aria-label="Sign out"
              onClick={() => {
                setSession(null);
                queryClient.clear();
              }}
            >
              <LogOut size={18} />
            </button>
          </div>
        </header>
        {(!online || health.isError) && (
          <div className="connection-banner" role="alert">
            <WifiOff size={18} />
            <span>
              Connection lost. We’re trying to reconnect. Data may be out of
              date.
            </span>
            <button
              onClick={() => {
                void health.refetch();
              }}
            >
              Retry
            </button>
          </div>
        )}
        <main id="main" tabIndex={-1}>
          <Outlet />
        </main>
        <footer className="workspace-footer">
          <span>GSS Operations</span>
          <span>Human judgement. Connected work.</span>
        </footer>
      </div>
    </div>
  );
}
function Login() {
  const session = useSession();
  const location = useLocation();
  const [email, setEmail] = useState("sales.staff@gss.test");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const state: unknown = location.state;
  const from =
    state &&
    typeof state === "object" &&
    "from" in state &&
    typeof state.from === "string" &&
    state.from.startsWith("/") &&
    !state.from.startsWith("//") &&
    state.from !== "/login"
      ? state.from
      : "/boards";
  if (session) return <Navigate to={from} replace />;
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = unwrap(
        await api.POST("/auth/login", { body: { email, password } }),
      );
      if (!["staff", "manager", "admin"].includes(result.user.role))
        throw new Error("This account has an unsupported role.");
      queryClient.clear();
      setSession({ token: result.token, user: result.user as User });
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Unable to sign in. Check your connection.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-page">
      <section className="login-story">
        <div className="brand">
          <span className="brand-mark">
            <Anchor size={26} />
          </span>
          <div>
            <strong>GSS</strong>
            <span>GLOBAL SHIPPING SERVICES</span>
          </div>
        </div>
        <div>
          <p className="eyebrow">FROM INBOX TO ACTION</p>
          <h1>
            A clearer day.
            <br />A connected team.
          </h1>
          <p>
            One calm workspace for every shipment, every conversation, and every
            next step.
          </p>
          <div className="login-lines">
            <span />
            <span />
            <span />
          </div>
        </div>
        <small>Global Shipping Services · Operations workspace</small>
      </section>
      <section className="login-form-wrap">
        <form onSubmit={submit}>
          <p className="eyebrow">WELCOME TO GSS OPERATIONS</p>
          <h2>Sign in to your workspace</h2>
          <p className="muted">Keep your team’s next steps in sight.</p>
          <label>
            Email
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button className="button" disabled={busy} type="submit">
            {busy ? "Signing in…" : "Sign in"}
          </button>
          <details>
            <summary>Seeded demo accounts</summary>
            <p>
              Use the demo password documented in the repository README after
              running make seed.
            </p>
            <label>
              Choose an account
              <select value={email} onChange={(e) => setEmail(e.target.value)}>
                {[
                  "sales.staff@gss.test",
                  "docs.staff@gss.test",
                  "ops.manager@gss.test",
                  "sales.manager@gss.test",
                  "admin@gss.test",
                  "backup.admin@gss.test",
                ].map((e) => (
                  <option key={e}>{e}</option>
                ))}
              </select>
            </label>
          </details>
        </form>
      </section>
    </div>
  );
}
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/branch-screen" element={<BranchScreen />} />
      <Route element={<Protected />}>
        <Route index element={<Navigate to="/boards" replace />} />
        <Route path="/boards" element={<Boards />} />
        <Route path="/approvals" element={<Approvals />} />
        <Route path="/needs-review" element={<NeedsReview />} />
        <Route path="/manager" element={<ManagerGuard />} />
        <Route path="/settings" element={<Settings />} />
        <Route
          path="*"
          element={
            <div className="state">
              <h1>Page not found</h1>
              <NavLink to="/boards" className="button">
                Back to boards
              </NavLink>
            </div>
          }
        />
      </Route>
    </Routes>
  );
}
