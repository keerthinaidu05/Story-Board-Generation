import axios from 'axios';

// Direct backend URL avoids 404 from Vite. Must match your uvicorn port (default 8000).
// With baseURL '/api', axios paths starting with '/' ignore '/api' and hit Vite → 404.
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

const api = axios.create({
  baseURL: API_BASE_URL,
});

api.interceptors.request.use((config) => {
  const base = config.baseURL || '';
  const url = config.url;
  if (typeof url === 'string' && url.startsWith('/') && base && !base.startsWith('http')) {
    config.url = url.slice(1);
  }
  const token = sessionStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export default api;

