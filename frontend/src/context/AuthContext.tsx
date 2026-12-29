import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import apiClient from '../api/client';

export type UserRole = 'student' | 'faculty' | 'coordinator' | 'hod' | 'admin' | 'guard' | 'verifier';

export interface EligibilityInfo {
  student_id: string;
  attendance_pct: number;
  present_days: number;
  total_days: number;
  missed_days: number;
  monthly_quota_used: number;
  subjects: Array<{
    subject_code: string;
    subject_name: string;
    attended: number;
    total: number;
    percentage: number;
  }>;
  eligible: boolean;
  minimum_required: number;
  source: string;
  last_synced_at: string;
  warning: string | null;
}

export interface AuthUser {
  user_id: string;
  full_name: string;
  name: string;
  email: string;
  registration_number?: string | null;
  roll_number?: string | null;
  employee_id?: string | null;
  phone_number?: string | null;
  designation?: string | null;
  role: UserRole;
  department: string;
  year?: string | null;
  semester?: string | null;
  email_verified: boolean;
  account_status: string;
  eligibility?: EligibilityInfo;
}

export interface RegisterResult {
  message: string;
  email_verified: boolean;
  verification_required: boolean;
  email_sent?: boolean;
  email_status?: 'sent' | 'not_configured' | 'failed';
  email_provider?: string | null;
  email_error?: string | null;
  smtp_configured?: boolean;
  user?: AuthUser;
}

interface AuthContextType {
  user: AuthUser | null;
  loading: boolean;
  login: (
    identifier: string,
    password: string,
    portal: 'student' | 'faculty' | 'hod_admin' | 'verifier'
  ) => Promise<AuthUser>;
  registerAccount: (payload: Record<string, any>) => Promise<RegisterResult>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function getDefaultHomeForRole(role: UserRole): string {
  switch (role) {
    case 'student':
      return '/student-dashboard';
    case 'faculty':
    case 'coordinator':
      return '/faculty-dashboard';
    case 'hod':
      return '/hod-dashboard';
    case 'admin':
      return '/admin-dashboard';
    case 'guard':
    case 'verifier':
      return '/verify-pass';
    default:
      return '/';
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Store authenticated user strictly in memory (revalidated from HttpOnly cookie via /auth/me).
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const refreshUser = useCallback(async () => {
    try {
      const res = await apiClient.get<AuthUser>('/auth/me');
      setUser(res.data);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = async (
    identifier: string,
    password: string,
    portal: 'student' | 'faculty' | 'hod_admin' | 'verifier'
  ): Promise<AuthUser> => {
    const res = await apiClient.post('/auth/login', { identifier, password, portal });
    const loggedUser = res.data.user as AuthUser;
    setUser(loggedUser);
    return loggedUser;
  };

  const registerAccount = async (payload: Record<string, any>): Promise<RegisterResult> => {
    const res = await apiClient.post<RegisterResult>('/auth/register', payload);
    if (!res.data.verification_required && res.data.user) {
      setUser(res.data.user);
    }
    return res.data;
  };

  const logout = async () => {
    try {
      await apiClient.post('/auth/logout');
    } catch {
      // ignore network failure
    } finally {
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, registerAccount, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextType {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside an AuthProvider');
  }
  return ctx;
}
