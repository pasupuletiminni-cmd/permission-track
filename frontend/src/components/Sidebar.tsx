import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  Activity,
  Bell,
  Bot,
  CalendarCheck,
  CheckSquare,
  FilePlus2,
  FileText,
  GitBranch,
  KeyRound,
  LayoutDashboard,
  LogOut,
  ShieldAlert,
  User,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onOpenNotifications: () => void;
  unreadCount: number;
}

interface NavItem {
  label: string;
  to?: string;
  icon: React.ReactNode;
  onClick?: () => void;
  badge?: number;
}

const Sidebar: React.FC<SidebarProps> = ({
  mobileOpen,
  onCloseMobile,
  onOpenNotifications,
  unreadCount,
}) => {
  const { user, logout } = useAuth();
  if (!user) return null;

  let items: NavItem[] = [];

  if (user.role === 'student') {
    items = [
      { label: 'Dashboard', to: '/student-dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
      { label: 'Apply for Permission', to: '/student/apply', icon: <FilePlus2 className="h-4 w-4" /> },
      { label: 'My Requests', to: '/requests', icon: <FileText className="h-4 w-4" /> },
      { label: 'Attendance', to: '/attendance', icon: <CalendarCheck className="h-4 w-4" /> },
      { label: 'AI Smart Assistant', to: '/student/ai-assistant', icon: <Bot className="h-4 w-4" /> },
      { label: 'Digital Permission Pass', to: '/requests?pass=1', icon: <KeyRound className="h-4 w-4" /> },
      { label: 'Notifications', icon: <Bell className="h-4 w-4" />, onClick: onOpenNotifications, badge: unreadCount },
      { label: 'Profile', to: '/profile', icon: <User className="h-4 w-4" /> },
    ];
  } else if (user.role === 'faculty' || user.role === 'coordinator') {
    items = [
      { label: 'Faculty Dashboard', to: '/faculty-dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
      { label: 'Verify Digital Pass', to: '/verify-pass', icon: <KeyRound className="h-4 w-4" /> },
      { label: 'Notifications', icon: <Bell className="h-4 w-4" />, onClick: onOpenNotifications, badge: unreadCount },
      { label: 'Profile', to: '/profile', icon: <User className="h-4 w-4" /> },
    ];
  } else if (user.role === 'hod') {
    items = [
      { label: 'HOD Dashboard', to: '/hod-dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
      { label: 'Analytics & Audit', to: '/hod-dashboard?tab=analytics', icon: <Activity className="h-4 w-4" /> },
      { label: 'Verify Digital Pass', to: '/verify-pass', icon: <KeyRound className="h-4 w-4" /> },
      { label: 'Notifications', icon: <Bell className="h-4 w-4" />, onClick: onOpenNotifications, badge: unreadCount },
      { label: 'Profile', to: '/profile', icon: <User className="h-4 w-4" /> },
    ];
  } else if (user.role === 'admin') {
    items = [
      { label: 'Admin Dashboard', to: '/admin-dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
      { label: 'Workflow Builder', to: '/admin/workflows', icon: <GitBranch className="h-4 w-4" /> },
      { label: 'Verify Digital Pass', to: '/verify-pass', icon: <KeyRound className="h-4 w-4" /> },
      { label: 'Notifications', icon: <Bell className="h-4 w-4" />, onClick: onOpenNotifications, badge: unreadCount },
      { label: 'Profile', to: '/profile', icon: <User className="h-4 w-4" /> },
    ];
  } else {
    items = [
      { label: 'Verify Digital Pass', to: '/verify-pass', icon: <CheckSquare className="h-4 w-4" /> },
      { label: 'Notifications', icon: <Bell className="h-4 w-4" />, onClick: onOpenNotifications, badge: unreadCount },
      { label: 'Profile', to: '/profile', icon: <User className="h-4 w-4" /> },
    ];
  }

  const content = (
    <div className="flex h-full flex-col justify-between bg-white px-3 py-5 border-r border-sky-100">
      <div className="space-y-1.5">
        <div className="mb-4 flex items-center justify-between px-3 lg:hidden">
          <span className="font-display text-sm font-bold text-[#0F172A]">Navigation</span>
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-sky-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-sky-700/80">
          Workspace
        </p>

        {items.map((item) =>
          item.to ? (
            <NavLink
              key={item.label}
              to={item.to}
              onClick={onCloseMobile}
              className={({ isActive }) =>
                `flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'border border-sky-200 bg-sky-50 text-sky-800 shadow-sm'
                    : 'text-slate-600 hover:bg-sky-50/70 hover:text-[#0F172A]'
                }`
              }
            >
              <span className="flex items-center gap-2.5">
                {item.icon}
                {item.label}
              </span>
            </NavLink>
          ) : (
            <button
              key={item.label}
              type="button"
              onClick={() => {
                onCloseMobile();
                item.onClick?.();
              }}
              className="flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-sm font-medium text-slate-600 transition hover:bg-sky-50/70 hover:text-[#0F172A]"
            >
              <span className="flex items-center gap-2.5">
                {item.icon}
                {item.label}
              </span>
              {item.badge !== undefined && item.badge > 0 && (
                <span className="rounded-full bg-sky-600 px-2 py-0.5 text-[11px] font-bold text-white">
                  {item.badge}
                </span>
              )}
            </button>
          )
        )}
      </div>

      <div className="space-y-3 pt-4 border-t border-sky-100">
        <div className="rounded-xl border border-sky-100 bg-sky-50/70 p-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-sky-900">
            <ShieldAlert className="h-4 w-4 text-sky-600" />
            <span>RBAC Enforced</span>
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-slate-600">
            Signed in as <span className="font-semibold text-slate-800">{user.department}</span>
          </p>
        </div>

        <button
          type="button"
          onClick={logout}
          className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-medium text-rose-600 transition hover:bg-rose-50"
        >
          <LogOut className="h-4 w-4" />
          Logout
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop rail */}
      <aside className="hidden w-64 shrink-0 lg:block">{content}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/25 backdrop-blur-xs" onClick={onCloseMobile} />
          <aside className="relative z-50 w-72 max-w-[85vw] bg-white shadow-xl">{content}</aside>
        </div>
      )}
    </>
  );
};

export default Sidebar;
