import axios from 'axios';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

function getCookie(name: string): string | null {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 90000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  const method = (config.method || 'get').toUpperCase();
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCookie('pt_csrf_token');
    if (csrf) {
      config.headers['X-CSRF-Token'] = csrf;
    }
  }
  return config;
});

export function getErrorMessage(error: unknown, fallback = 'An unexpected error occurred.'): string {
  if (axios.isAxiosError(error)) {
    if (error.code === 'ECONNABORTED') {
      return 'Request timed out waiting for the server/AI response. Please click Retry / Re-Check.';
    }
    if (error.code === 'ERR_NETWORK' || !error.response) {
      return `Cannot connect to Permission Track backend (${API_BASE_URL}). Please ensure the FastAPI backend server is running.`;
    }
    const detail = error.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg;
    return error.message || fallback;
  }
  if (error instanceof Error) return error.message;
  return fallback;
}

export function isAiNotConfiguredError(error: unknown): boolean {
  return (
    axios.isAxiosError(error) &&
    error.response?.status === 503 &&
    typeof error.response?.data?.detail === 'string' &&
    error.response.data.detail.includes('AI_CONFIG_MISSING')
  );
}

export default apiClient;
