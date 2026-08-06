import React, { useState } from 'react';
import { AlertCircle, Lock, Mail, Building2 } from 'lucide-react';

const LoginForm = ({ onLogin, apiClient }) => {
  const [isLogin, setIsLogin] = useState(true);
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    role: 'employee'
  });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const endpoint = isLogin ? '/auth/login' : '/auth/register';
      const response = await apiClient.post(endpoint, formData);
      
      if (isLogin) {
        onLogin(response.data.access_token, response.data.user);
      } else {
        // After registration, automatically log in
        const loginResponse = await apiClient.post('/auth/login', {
          email: formData.email,
          password: formData.password
        });
        onLogin(loginResponse.data.access_token, loginResponse.data.user);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Ein Fehler ist aufgetreten');
    } finally {
      setLoading(false);
    }
  };

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value
    });
  };

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-md w-full space-y-8">
        <div className="text-center">
          <Building2 className="mx-auto h-16 w-16 text-primary" />
          <h2 className="mt-6 text-3xl font-bold text-gray-900">
            Business Central
          </h2>
          <p className="mt-2 text-sm text-gray-600">
            Warenwirtschaftssystem für deutsche Unternehmen
          </p>
        </div>
        
        <div className="card">
          <div className="card-body">
            <div className="flex justify-center space-x-1 mb-6">
              <button
                type="button"
                onClick={() => setIsLogin(true)}
                className={`px-4 py-2 text-sm font-medium rounded-md ${
                  isLogin
                    ? 'bg-primary text-white'
                    : 'text-gray-500 hover:text-gray-700 bg-gray-100'
                }`}
              >
                Anmelden
              </button>
              <button
                type="button"
                onClick={() => setIsLogin(false)}
                className={`px-4 py-2 text-sm font-medium rounded-md ${
                  !isLogin
                    ? 'bg-primary text-white'
                    : 'text-gray-500 hover:text-gray-700 bg-gray-100'
                }`}
              >
                Registrieren
              </button>
            </div>

            {error && (
              <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-md flex items-center text-red-700">
                <AlertCircle className="h-4 w-4 mr-2" />
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="form-group">
                <label htmlFor="email" className="form-label">
                  <Mail className="inline h-4 w-4 mr-1" />
                  E-Mail-Adresse
                </label>
                <input
                  id="email"
                  name="email"
                  type="email"
                  required
                  className="form-input"
                  placeholder="ihre@email.de"
                  value={formData.email}
                  onChange={handleChange}
                />
              </div>

              <div className="form-group">
                <label htmlFor="password" className="form-label">
                  <Lock className="inline h-4 w-4 mr-1" />
                  Passwort
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  required
                  className="form-input"
                  placeholder="••••••••"
                  value={formData.password}
                  onChange={handleChange}
                />
              </div>

              {!isLogin && (
                <div className="form-group">
                  <label htmlFor="role" className="form-label">
                    Rolle
                  </label>
                  <select
                    id="role"
                    name="role"
                    className="form-input"
                    value={formData.role}
                    onChange={handleChange}
                  >
                    <option value="employee">Mitarbeiter</option>
                    <option value="admin">Administrator</option>
                  </select>
                </div>
              )}

              <button
                type="submit"
                className="btn btn-primary btn-lg w-full"
                disabled={loading}
              >
                {loading && <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>}
                {isLogin ? 'Anmelden' : 'Registrieren'}
              </button>
            </form>
          </div>
        </div>

        <div className="text-center text-sm text-gray-500">
          <p>Professionelle Warenwirtschaft • Sicher • DSGVO-konform</p>
        </div>
      </div>
    </div>
  );
};

export default LoginForm;