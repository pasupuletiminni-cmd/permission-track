import React from 'react';
import { Link } from 'react-router-dom';
import { Bell, LogOut, Menu, ShieldCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface NavbarProps {
  unreadCount: number;
  onToggleNotifications: () => void;
  onToggleMobileMenu: () => void;
}

const ROLE_LABELS: Record<string, string> = {
  student: 'Student Portal',
  faculty: 'Faculty / Coordinator',
  coordinator: 'Coordinator',
  hod: 'Head of Department',
  admin: 'System Administrator',
  guard: 'Campus Guard / Lab Verifier',
  verifier: 'Pass Verifier',
};

const Navbar: React.FC<NavbarProps> = ({
  unreadCount,
  onToggleNotifications,
  onToggleMobileMenu,
}) => {
  const { user, logout } = useAuth();

  return (
    <header className="sticky top-0 z-30 border-b border-sky-100 bg-white/95 backdrop-blur-md">
      <div className="flex h-16 items-center justify-between px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onToggleMobileMenu}
            className="rounded-xl border border-sky-100 bg-sky-50 p-2 text-sky-700 hover:bg-sky-100 lg:hidden"
            aria-label="Toggle navigation menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-blue-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <span className="font-display text-lg font-bold text-[#0F172A]">Permission Track</span>
              <span className="hidden sm:block text-[11px] font-medium text-sky-700">
                Every Permission. Every Approval. Verified.
              </span>
            </div>
          </Link>
        </div>

        <div className="flex items-center gap-3">
          {user && (
            <>
              <span className="hidden md:inline-flex items-center rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-800">
                {ROLE_LABELS[user.role] || user.role}
              </span>

              <button
                type="button"
                onClick={onToggleNotifications}
                className="relative rounded-xl border border-sky-100 bg-white p-2 text-slate-600 transition hover:border-sky-200 hover:bg-sky-50 hover:text-sky-700"
                aria-label="Notifications"
              >
                <Bell className="h-5 w-5" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-sky-600 px-1 text-[10px] font-bold text-white shadow-sm">
                    {unreadCount > 99 ? '99+' : unreadCount}
                  </span>
                )}
              </button>

              <Link
                to="/profile"
                className="hidden sm:flex items-center gap-2 rounded-xl border border-sky-100 bg-sky-50/70 px-3 py-1.5 text-left transition hover:bg-sky-100/70"
              >
                <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-sky-600 text-xs font-bold text-white">
                  {user.name.slice(0, 2).toUpperCase()}
                </div>
                <div className="leading-tight">
                  <p className="text-xs font-semibold text-[#0F172A]">{user.name}</p>
                  <p className="text-[11px] text-slate-500">
                    {user.roll_number || user.employee_id || user.email}
                  </p>
                </div>
              </Link>

              <button
                type="button"
                onClick={logout}
                className="inline-flex items-center gap-1.5 rounded-xl border border-sky-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden sm:inline">Logout</span>
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
};

export default Navbar;
