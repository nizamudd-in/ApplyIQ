import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Briefcase,
  Compass,
  FilePenLine,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  SearchCheck,
  Settings,
  ShieldCheck,
  User,
  X,
} from "lucide-react";
import { api } from "@/api/client";
import { useAuthStore } from "@/store/authStore";
import { cn } from "@/lib/utils";

const navItems = [
  { to: "/overview", label: "Overview", icon: LayoutDashboard, active: true },
  { to: "/profile", label: "Profile", icon: User, active: true },
  { to: "/master-resume", label: "Master Resume", icon: FileText, active: true },
  { to: "/resume-studio", label: "Resume Studio", icon: FilePenLine, active: true },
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
    <div className="min-h-screen flex flex-col md:flex-row bg-[#FFFBEB] text-[#000000]">
      <header className="md:hidden min-h-14 px-4 flex items-center justify-between border-b-4 border-[#000000] bg-[#FFFFFF]">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 border-[3px] border-[#000000] bg-[#FFEB3B] shadow-[3px_3px_0_#000000] flex items-center justify-center text-[#000000]">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <span className="font-bold text-base tracking-tight">AI JobPilot</span>
        </div>
        <button
          type="button"
          aria-label="Toggle navigation"
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((o) => !o)}
          className="min-h-11 min-w-11 flex items-center justify-center border-[3px] border-[#000000] bg-[#FFEB3B] text-[#000000] shadow-[3px_3px_0_#000000] focus-visible:outline-4 focus-visible:outline-[#000000] focus-visible:outline-offset-4 cursor-pointer"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      <aside
        className={`${
          mobileOpen ? "flex" : "hidden"
        } md:flex w-full md:w-64 shrink-0 border-b-4 md:border-b-0 md:border-r-4 border-[#000000] bg-[#FFFFFF] flex-col`}
      >
        <div className="h-16 px-4 hidden md:flex items-center gap-3 border-b-4 border-[#000000] bg-[#FFEB3B]">
          <div className="h-9 w-9 border-[3px] border-[#000000] bg-[#FFFFFF] shadow-[3px_3px_0_#000000] flex items-center justify-center text-[#000000]">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <span className="font-bold text-base tracking-tight text-[#000000]">AI JobPilot</span>
        </div>

        <nav aria-label="Primary" className="flex-1 p-3 space-y-1.5">
          {navItems.map((item) => {
            const Icon = item.icon;
            if (!item.active) {
              return (
                <div
                  key={item.to}
                  className="flex items-center justify-between px-3 py-2 border-[3px] border-[#000000] bg-[#FFFBEB] text-xs font-bold text-[#000000] cursor-not-allowed"
                  title="Scheduled for upcoming phase"
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </span>
                  <span className="tag text-[10px]">Soon</span>
                </div>
              );
            }
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 px-3 min-h-11 md:min-h-10 py-1.5 text-sm font-bold transition-[transform,box-shadow,background-color] duration-100 focus-visible:outline-4 focus-visible:outline-[#000000] focus-visible:outline-offset-2",
                    isActive
                      ? "bg-[#FFEB3B] text-[#000000] border-[3px] border-[#000000] shadow-[4px_4px_0_#000000]"
                      : "text-[#000000] border-[3px] border-transparent hover:border-[#000000] hover:bg-[#2196F3]"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t-4 border-[#000000] bg-[#FFFBEB] space-y-2">
          {user?.email && (
            <div className="px-2 py-1 text-xs font-mono font-bold text-[#000000] truncate">
              {user.email}
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 min-h-11 md:min-h-10 py-1.5 border-[3px] border-[#000000] bg-[#FF5252] text-sm font-bold text-[#000000] shadow-[4px_4px_0_#000000] hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[6px_6px_0_#000000] active:translate-x-1 active:translate-y-1 active:shadow-none transition-[transform,box-shadow] duration-100 cursor-pointer focus-visible:outline-4 focus-visible:outline-[#000000] focus-visible:outline-offset-4"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
