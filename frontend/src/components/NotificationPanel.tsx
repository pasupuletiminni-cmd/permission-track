import React from 'react';
import { Bell, CheckCheck, X } from 'lucide-react';

export interface NotificationItem {
  notification_id: string;
  title: string;
  message: string;
  type: string;
  app_id?: string | null;
  is_read: boolean;
  created_at: string;
}

interface NotificationPanelProps {
  open: boolean;
  onClose: () => void;
  notifications: NotificationItem[];
  onMarkRead: (id: string) => void;
  onMarkAllRead: () => void;
}

const NotificationPanel: React.FC<NotificationPanelProps> = ({
  open,
  onClose,
  notifications,
  onMarkRead,
  onMarkAllRead,
}) => {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-slate-900/20 backdrop-blur-xs" onClick={onClose} />
      <div className="relative z-10 flex h-full w-full max-w-md flex-col border-l border-sky-100 bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-sky-100 bg-sky-50/70 px-5 py-4">
          <div className="flex items-center gap-2">
            <Bell className="h-5 w-5 text-sky-600" />
            <h2 className="font-display text-base font-bold text-[#0F172A]">Notification Centre</h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onMarkAllRead}
              className="inline-flex items-center gap-1 rounded-lg border border-sky-200 bg-white px-2.5 py-1 text-xs font-semibold text-sky-700 hover:bg-sky-50"
            >
              <CheckCheck className="h-3.5 w-3.5" />
              Mark all read
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1 text-slate-500 hover:bg-sky-100"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-2.5">
          {notifications.length === 0 ? (
            <div className="py-16 text-center text-sm text-slate-500">
              You have no notifications yet.
            </div>
          ) : (
            notifications.map((n) => (
              <div
                key={n.notification_id}
                onClick={() => !n.is_read && onMarkRead(n.notification_id)}
                className={`cursor-pointer rounded-xl border p-3.5 transition ${
                  n.is_read
                    ? 'border-slate-100 bg-white text-slate-600'
                    : 'border-sky-200 bg-sky-50/80 text-[#0F172A] shadow-xs'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-semibold">{n.title}</p>
                  {!n.is_read && (
                    <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-sky-600" />
                  )}
                </div>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">{n.message}</p>
                <p className="mt-2 text-[11px] text-slate-400">
                  {new Date(n.created_at).toLocaleString()}
                </p>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

export default NotificationPanel;
