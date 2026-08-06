import axios from 'axios';

// In production (built app), use relative /api path since frontend and backend
// share the same domain behind nginx. Only use REACT_APP_BACKEND_URL in development.
const API = process.env.NODE_ENV === 'development' && process.env.REACT_APP_BACKEND_URL
  ? `${process.env.REACT_APP_BACKEND_URL}/api`
  : '/api';

const apiClient = axios.create({ baseURL: API });

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export default apiClient;
