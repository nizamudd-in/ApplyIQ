import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Briefcase,
  Compass,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  SearchCheck,
  Settings,
  ShieldCheck,
  Sparkles,
  User,
  X,
} from "lucide-react";
import { api } from "@/api/client";
import { useAuthStore } from "@/store/authStore";
import { cn } from "@/lib/utils";

const navItems = [
  { to: "/overview", label: "Overview", icon: LayoutDashboard, active: true },
  { to: "/profile", label: "My Profile", icon: User, active: true },
  { to: "/master-resume", label: "Master Resume", icon: FileText, active: true },
  { to: "/resume-studio", label: "Resume Studio", icon: Sparkles, active: true },
  { to: "/find-jobs", label: "Find Jobs", icon: Compass, active: true },
  { to: "/job-analyzer", label: "Job Analyzer", icon: SearchCheck, active: true },
  { to: "/answers", label: "Application Answers", icon: MessageSquare, active: true },
  { to: "/tracker", label: "Job Tracker", icon: Briefcase, active: true },
  { to: "/settings", label: "AI Settings", icon: Settings, active: true },
];

export function AppLayout() {
  const navigate = useNavigate();
  const { user, refreshToken, clearSession } = useAuthStore();
  const [mobileOpen, setMobileOpen] = useState(false);

  async function handleLogout() {
    try {
      await api.logout(refreshToken);
    } catch {
      // ignore logout network errors
    } finally {
      clearSession();
      navigate("/login");
    }
  }

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-[#0b0d10] text-zinc-100">
      <header className="md:hidden h-14 px-4 flex items-center justify-between border-b border-zinc-800/80 bg-[#0e1116]">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-sky-400" />
          <span className="font-semibold text-sm">AI JobPilot</span>
        </div>
        <button
          type="button"
          aria-label="Toggle navigation"
          onClick={() => setMobileOpen((o) => !o)}
          className="p-2 text-zinc-300 hover:text-zinc-100"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      <aside
        className={`${
          mobileOpen ? "flex" : "hidden"
        } md:flex w-full md:w-64 shrink-0 border-r border-zinc-800/80 bg-[#0e1116] flex-col`}
      >
        <div className="h-14 px-4 flex items-center gap-2.5 border-b border-zinc-800/80">
          <div className="h-7 w-7 rounded-md bg-sky-500/15 border border-sky-500/30 flex items-center justify-center text-sky-400">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <span className="font-semibold text-sm tracking-tight">AI JobPilot</span>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            if (!item.active) {
              return (
                <div
                  key={item.to}
                  className="flex items-center justify-between px-3 py-2 rounded-md text-xs text-zinc-500 cursor-not-allowed"
                  title="Scheduled for upcoming phase"
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </span>
                  <span className="text-[10px] uppercase tracking-wider text-zinc-600">Soon</span>
                </div>
              );
            }
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors",
                    isActive
                      ? "bg-sky-500/10 text-sky-400 border border-sky-500/20 font-medium"
                      : "text-zinc-400 hover:text-zinc-100 hover:bg-zinc-900/70"
                  )
                }
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-zinc-800/80">
          <div className="px-3 py-2 text-xs text-zinc-400 truncate">{user?.email}</div>
          <button
            onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-3 py-2 rounded-md text-sm text-zinc-400 hover:text-zinc-100 hover:bg-zinc-900/70 transition-colors cursor-pointer"
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-5xl mx-auto px-6 py-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
