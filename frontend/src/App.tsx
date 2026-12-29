import React, { useCallback, useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useSearchParams } from 'react-router-dom';
import apiClient from './api/client';
import Navbar from './components/Navbar';
import NotificationPanel, { NotificationItem } from './components/NotificationPanel';
import ProtectedRoute from './components/ProtectedRoute';
import Sidebar from './components/Sidebar';
import { AuthProvider, useAuth } from './context/AuthContext';
import AIAssistant from './pages/AIAssistant';
import AdminDashboard from './pages/AdminDashboard';
import AttendanceDashboard from './pages/AttendanceDashboard';
import CreateRequest from './pages/CreateRequest';
import FacultyDashboard from './pages/FacultyDashboard';
import HODDashboard from './pages/HODDashboard';
import LandingPage from './pages/LandingPage';
import LoginPortal from './pages/LoginPortal';
import NotFound from './pages/NotFound';
import Profile from './pages/Profile';
import RequestReview from './pages/RequestReview';
import StudentDashboard from './pages/StudentDashboard';
import StudentRequests from './pages/StudentRequests';
import VerifyEmailPage from './pages/VerifyEmailPage';
import VerifyPass from './pages/VerifyPass';
import WorkflowBuilder from './pages/WorkflowBuilder';

const NotificationsPage: React.FC<{
  notifications: NotificationItem[];
  onMarkRead: (id: string) => void;
  onMarkAllRead: () => void;
}> = ({ notifications, onMarkRead, onMarkAllRead }) => (
  <div className="max-w-3xl space-y-4">
    <div className="flex items-center justify-between">
      <h1 className="font-display text-2xl font-extrabold text-[#0F172A]">Notifications</h1>
      <button type="button" onClick={onMarkAllRead} className="btn-secondary text-xs">
        Mark all read
      </button>
    </div>
    <div className="space-y-2.5">
      {notifications.length === 0 ? (
        <div className="glass-card p-8 text-center text-sm text-slate-500">No notifications yet.</div>
      ) : (
        notifications.map((n) => (
          <div
            key={n.notification_id}
            onClick={() => !n.is_read && onMarkRead(n.notification_id)}
            className={`cursor-pointer rounded-2xl border p-4 ${
              n.is_read ? 'bg-white border-sky-100' : 'bg-sky-50 border-sky-200 shadow-xs'
            }`}
          >
            <p className="text-sm font-bold text-[#0F172A]">{n.title}</p>
            <p className="mt-1 text-xs text-slate-600">{n.message}</p>
            <p className="mt-1.5 text-[11px] text-slate-400">
              {new Date(n.created_at).toLocaleString()}
            </p>
          </div>
        ))
      )}
    </div>
  </div>
);

const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const loadNotifications = useCallback(async () => {
    if (!user) return;
    try {
      const res = await apiClient.get('/notifications');
      setNotifications(res.data.notifications || []);
      setUnreadCount(res.data.unread_count || 0);
    } catch {
      // ignore
    }
  }, [user]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const handleMarkRead = async (id: string) => {
    await apiClient.post(`/notifications/${id}/read`);
    await loadNotifications();
  };

  const handleMarkAllRead = async () => {
    await apiClient.post('/notifications/read-all');
    await loadNotifications();
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F8FAFC]">
      <Navbar
        unreadCount={unreadCount}
        onToggleNotifications={() => {
          loadNotifications();
          setNotifOpen(true);
        }}
        onToggleMobileMenu={() => setMobileOpen((p) => !p)}
      />
      <div className="flex flex-1">
        <Sidebar
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
          onOpenNotifications={() => {
            loadNotifications();
            setNotifOpen(true);
          }}
          unreadCount={unreadCount}
        />
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {React.isValidElement(children) && children.type === NotificationsPage
            ? React.cloneElement(children as React.ReactElement<any>, {
                notifications,
                onMarkRead: handleMarkRead,
                onMarkAllRead: handleMarkAllRead,
              })
            : children}
        </main>
      </div>
      <NotificationPanel
        open={notifOpen}
        onClose={() => setNotifOpen(false)}
        notifications={notifications}
        onMarkRead={handleMarkRead}
        onMarkAllRead={handleMarkAllRead}
      />
    </div>
  );
};

const LoginPortalRedirect: React.FC = () => {
  const [searchParams] = useSearchParams();
  const portal = searchParams.get('portal');
  const target =
    portal && ['student', 'faculty', 'hod_admin', 'verifier'].includes(portal)
      ? portal
      : 'student';
  return <Navigate to={`/login/${target}`} replace />;
};

const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/login" element={<LoginPortalRedirect />} />
          <Route path="/login/:portal" element={<LoginPortal />} />

          {/* Student Portal Routes (canonical + aliases) */}
          <Route
            path="/student-dashboard"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <AppShell><StudentDashboard /></AppShell>
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/dashboard"
            element={<Navigate to="/student-dashboard" replace />}
          />
          <Route
            path="/student/apply"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <AppShell><CreateRequest /></AppShell>
              </ProtectedRoute>
            }
          />
          <Route
            path="/requests"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <AppShell><StudentRequests /></AppShell>
              </ProtectedRoute>
            }
          />
          <Route path="/student/requests" element={<Navigate to="/requests" replace />} />
          <Route
            path="/attendance"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <AppShell><AttendanceDashboard /></AppShell>
              </ProtectedRoute>
            }
          />
          <Route path="/student/attendance" element={<Navigate to="/attendance" replace />} />
          <Route
            path="/student/ai-assistant"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <AppShell><AIAssistant /></AppShell>
              </ProtectedRoute>
            }
          />

          {/* Faculty / Coordinator Routes */}
          <Route
            path="/faculty-dashboard"
            element={
              <ProtectedRoute allowedRoles={['faculty', 'coordinator']}>
                <AppShell><FacultyDashboard /></AppShell>
              </ProtectedRoute>
            }
          />
          <Route path="/faculty/dashboard" element={<Navigate to="/faculty-dashboard" replace />} />

          {/* HOD Routes */}
          <Route
            path="/hod-dashboard"
            element={
              <ProtectedRoute allowedRoles={['hod']}>
                <AppShell><HODDashboard /></AppShell>
              </ProtectedRoute>
            }
          />
          <Route path="/hod/dashboard" element={<Navigate to="/hod-dashboard" replace />} />

          {/* Admin Routes */}
          <Route
            path="/admin-dashboard"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AppShell><AdminDashboard /></AppShell>
              </ProtectedRoute>
            }
          />
          <Route path="/admin/dashboard" element={<Navigate to="/admin-dashboard" replace />} />
          <Route
            path="/admin/workflows"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AppShell><WorkflowBuilder /></AppShell>
              </ProtectedRoute>
            }
          />

          {/* Shared Reviewer Route */}
          <Route
            path="/review/:appId"
            element={
              <ProtectedRoute allowedRoles={['faculty', 'coordinator', 'hod', 'admin']}>
                <AppShell><RequestReview /></AppShell>
              </ProtectedRoute>
            }
          />

          {/* Guard / Verifier & Staff Pass Verification */}
          <Route
            path="/verify-pass"
            element={
              <ProtectedRoute allowedRoles={['guard', 'verifier', 'faculty', 'coordinator', 'hod', 'admin']}>
                <AppShell><VerifyPass /></AppShell>
              </ProtectedRoute>
            }
          />

          {/* Notifications & Profile */}
          <Route
            path="/notifications"
            element={
              <ProtectedRoute>
                <AppShell>
                  <NotificationsPage notifications={[]} onMarkRead={() => {}} onMarkAllRead={() => {}} />
                </AppShell>
              </ProtectedRoute>
            }
          />
          <Route
            path="/profile"
            element={
              <ProtectedRoute>
                <AppShell><Profile /></AppShell>
              </ProtectedRoute>
            }
          />

          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
