import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Briefcase,
  Building2,
  Compass,
  FilePenLine,
  FileText,
  Inbox,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  MessageSquare,
  Search,
  SearchCheck,
  Send,
  Settings,
  ShieldCheck,
  User,
  UserCheck,
  Users,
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

const outreachNavItems = [
  { to: "/outreach/dashboard", label: "Outreach Dashboard", icon: LayoutDashboard },
  { to: "/outreach/companies", label: "Discover Companies", icon: Building2 },
  { to: "/outreach/contacts", label: "Find Contacts", icon: Users },
  { to: "/outreach/email-finder", label: "Email Finder", icon: Search },
  { to: "/outreach/verification", label: "Email Verification", icon: ShieldCheck },
  { to: "/outreach/studio", label: "AI Email Studio", icon: Mail },
  { to: "/outreach/campaigns", label: "Campaigns", icon: Send },
  { to: "/outreach/inbox", label: "Outreach Inbox", icon: Inbox },
  { to: "/outreach/crm", label: "Outreach CRM", icon: UserCheck },
  { to: "/outreach/analytics", label: "Outreach Analytics", icon: BarChart3 },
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
    <div className="min-h-screen flex flex-col md:flex-row bg-[#FBF9F6] text-[#2C1E16]">
      <header className="md:hidden sticky top-3 z-50 mx-4 mt-3 px-4 py-2.5 flex items-center justify-between pb-nav-pill">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-full bg-[#2C1E16] flex items-center justify-center text-[#FBF9F6]">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <span className="font-bold text-sm tracking-tight" style={{ fontFamily: "var(--font-display)" }}>
            AI JobPilot
          </span>
        </div>
        <button
          type="button"
          aria-label="Toggle navigation"
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((o) => !o)}
          className="min-h-11 min-w-11 flex items-center justify-center rounded-full text-[#2C1E16] hover:bg-[#F3ECE4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2C1E16] cursor-pointer"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      <aside
        className={`${
          mobileOpen ? "flex" : "hidden"
        } md:flex w-full md:w-64 shrink-0 border-b md:border-b-0 md:border-r border-[#E6DDD3] bg-[#FAF7F2] flex-col`}
      >
        <div className="h-16 px-5 hidden md:flex items-center gap-3 border-b border-[#E6DDD3]">
          <div className="h-9 w-9 rounded-full bg-[#2C1E16] flex items-center justify-center text-[#FBF9F6]">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <span className="font-bold text-base tracking-tight text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
            AI JobPilot
          </span>
        </div>

        <nav aria-label="Primary" className="flex-1 p-3.5 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            if (!item.active) {
              return (
                <div
                  key={item.to}
                  className="flex items-center justify-between px-4 py-2 rounded-full text-xs text-[#5C4D44] cursor-not-allowed"
                  title="Scheduled for upcoming phase"
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </span>
                  <span className="text-xs italic text-[#5C4D44]">Soon</span>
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
                    "flex items-center gap-2.5 px-4 min-h-11 md:min-h-10 py-1.5 rounded-full text-[15px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2C1E16]",
                    isActive
                      ? "bg-[#2C1E16] text-[#FBF9F6] shadow-[0_6px_16px_rgba(44,30,22,0.12)]"
                      : "text-[#5C4D44] hover:text-[#2C1E16] hover:bg-[#F3ECE4]"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </NavLink>
            );
          })}

          <div className="pt-4 pb-1 px-4 text-[11px] font-semibold uppercase tracking-wider text-[#5C4D44]">
            Career Outreach
          </div>
          {outreachNavItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 px-4 min-h-10 py-1.5 rounded-full text-[14px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2C1E16]",
                    isActive
                      ? "bg-[#2C1E16] text-[#FBF9F6] shadow-[0_6px_16px_rgba(44,30,22,0.12)]"
                      : "text-[#5C4D44] hover:text-[#2C1E16] hover:bg-[#F3ECE4]"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3.5 border-t border-[#E6DDD3] space-y-2">
          {user?.email && (
            <div className="px-3 py-1 text-xs text-[#5C4D44] truncate">{user.email}</div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-4 min-h-11 md:min-h-10 py-1.5 rounded-full text-[15px] font-medium text-[#5C4D44] hover:text-[#2C1E16] hover:bg-[#F3ECE4] transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2C1E16]"
          >
            <LogOut className="h-4 w-4 shrink-0" />
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 overflow-y-auto">
        <div className="max-w-6xl mx-auto px-4 sm:px-8 py-6 sm:py-9">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
