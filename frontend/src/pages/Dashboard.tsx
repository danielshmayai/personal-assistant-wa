import { NavLink, Outlet } from "react-router-dom";
import { useSession } from "../lib/session";
import { cn } from "../components/ui";

const MODULE_TABS: Record<string, { path: string; label: string; icon: string }> = {
  nutrition: { path: "/nutrition", label: "Nutrition", icon: "🥗" },
  fitness: { path: "/fitness", label: "Fitness", icon: "💪" },
  "smart-home": { path: "/smart-home", label: "Smart Home", icon: "💡" },
  memory: { path: "/memory", label: "Memory", icon: "🧠" },
};

type Tab = { path: string; label: string; icon: string; href?: string };

// Finance lives on its own tailnet-only address (same host name, port 10443;
// on this PC: localhost:8081). It is a separate app, so it is a plain link.
function financeUrl(): string {
  const h = window.location.hostname;
  return h === "localhost" || h === "127.0.0.1" ? "http://localhost:8081/finance/" : `https://${h}:10443/finance/`;
}

export default function Dashboard() {
  const { me } = useSession();
  if (!me) return null;

  const enabledIds = new Set(me.modules.filter((m) => m.enabled).map((m) => m.id));
  const tabs: Tab[] = [
    { path: "/", label: "Home", icon: "🏠" },
    { path: "/chat", label: "Chat", icon: "💬" },
    ...Object.entries(MODULE_TABS)
      .filter(([id]) => enabledIds.has(id))
      .map(([, tab]) => tab),
    ...(me.tenant.is_owner && enabledIds.has("finance")
      ? [{ path: "finance", label: "Finance", icon: "💰", href: financeUrl() }]
      : []),
    { path: "/activity", label: "Activity", icon: "📜" },
    ...(me.tenant.is_owner ? [{ path: "/admin", label: "Admin", icon: "🛡️" }] : []),
    { path: "/settings", label: "Settings", icon: "⚙️" },
  ];

  return (
    <div className="flex h-full">
      <aside className="hidden w-56 shrink-0 flex-col border-r border-slate-800 bg-slate-950 p-3 sm:flex">
        <div className="mb-6 flex items-center gap-2 px-2 pt-2">
          <span className="text-2xl">⚡</span>
          <span className="font-semibold tracking-tight">Assistant</span>
        </div>
        <nav className="flex flex-col gap-1">
          {tabs.map((tab) => tab.href ? (
            <a
              key={tab.path}
              href={tab.href}
              className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-400 transition-colors hover:bg-slate-900 hover:text-slate-200"
            >
              <span>{tab.icon}</span>
              {tab.label}
            </a>
          ) : (
            <NavLink
              key={tab.path}
              to={tab.path}
              end={tab.path === "/"}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
                  isActive ? "bg-indigo-600/15 text-indigo-300" : "text-slate-400 hover:bg-slate-900 hover:text-slate-200",
                )
              }
            >
              <span>{tab.icon}</span>
              {tab.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto px-2 pb-2 text-xs text-slate-600">
          {me.tenant.email}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile top nav */}
        <nav className="pt-safe flex gap-1 overflow-x-auto border-b border-slate-800 p-2 sm:hidden">
          {tabs.map((tab) => tab.href ? (
            <a key={tab.path} href={tab.href} className="whitespace-nowrap rounded-lg px-3 py-1.5 text-sm text-slate-400">
              {tab.icon} {tab.label}
            </a>
          ) : (
            <NavLink
              key={tab.path}
              to={tab.path}
              end={tab.path === "/"}
              className={({ isActive }) =>
                cn(
                  "whitespace-nowrap rounded-lg px-3 py-1.5 text-sm",
                  isActive ? "bg-indigo-600/15 text-indigo-300" : "text-slate-400",
                )
              }
            >
              {tab.icon} {tab.label}
            </NavLink>
          ))}
        </nav>
        <main className="min-h-0 flex-1">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
