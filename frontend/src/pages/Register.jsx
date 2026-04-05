import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import api from '../services/api';

const Register = () => {
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: '', email: '', password: '' });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const password = form.password || '';
  const pwdChecks = {
    length: password.length >= 12,
    upper: /[A-Z]/.test(password),
    lower: /[a-z]/.test(password),
    number: /[0-9]/.test(password),
    special: /[^A-Za-z0-9]/.test(password),
  };
  const isPasswordValid =
    pwdChecks.length && pwdChecks.upper && pwdChecks.lower && pwdChecks.number && pwdChecks.special;

  const missingPasswordParts = [];
  if (password.length > 0) {
    if (!pwdChecks.length) missingPasswordParts.push('at least 12 characters');
    if (!pwdChecks.upper) missingPasswordParts.push('an uppercase letter (A–Z)');
    if (!pwdChecks.lower) missingPasswordParts.push('a lowercase letter (a–z)');
    if (!pwdChecks.number) missingPasswordParts.push('a number (0–9)');
    if (!pwdChecks.special) missingPasswordParts.push('a special character (e.g. ! @ # $ %)');
  }

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!isPasswordValid) {
      const msg =
        missingPasswordParts.length > 0
          ? `Password must include: ${missingPasswordParts.join(', ')}.`
          : 'Enter a password that meets all requirements.';
      setError(msg);
      return;
    }
    setLoading(true);
    try {
      await api.post('register', form);
      navigate('/login', {
        replace: true,
        state: { registerMessage: 'Registration successful. Please log in.' },
      });
    } catch (err) {
      const detail = err.response?.data?.detail;
      const message = Array.isArray(detail)
        ? detail.map((e) => e.msg || e.message).join(', ')
        : typeof detail === 'string'
          ? detail
          : 'Registration failed. Check that the backend is running and try again.';
      const status = err.response?.status;
      const alreadyExists =
        status === 400 &&
        typeof detail === 'string' &&
        /already exists/i.test(detail);
      if (alreadyExists) {
        navigate('/login', {
          replace: true,
          state: {
            registerMessage:
              'An account with this email or username already exists. Log in below.',
          },
        });
        return;
      }
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="app-card w-full max-w-md p-8 sm:p-10">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500/30 to-violet-600/20 ring-1 ring-indigo-400/30">
            <svg className="h-8 w-8 text-indigo-400" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M4 6h16v12H4V6zm2 2v8h12V8H6zm2 2h2v4H8v-4zm6 0h2v4h-2v-4z" />
            </svg>
          </div>
          <h1 className="font-display text-2xl font-semibold tracking-tight text-white">Storyboard Studio</h1>
          <p className="mt-2 text-sm text-slate-400">Create an account to get started.</p>
        </div>
        <h2 className="mb-6 text-center text-lg font-medium text-slate-200">Register</h2>
        {error && (
          <div className="mb-4 rounded-xl border border-red-500/40 bg-red-950/50 px-4 py-3 text-sm text-red-200">
            {error}
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label className="app-label mb-2 block">Username</label>
            <input
              type="text"
              name="username"
              value={form.username}
              onChange={handleChange}
              required
              className="app-input"
              autoComplete="username"
            />
          </div>
          <div>
            <label className="app-label mb-2 block">Email</label>
            <input
              type="email"
              name="email"
              value={form.email}
              onChange={handleChange}
              required
              className="app-input"
              autoComplete="email"
            />
          </div>
          <div>
            <label className="app-label mb-2 block">Password</label>
            <div className="relative">
              <input
                type={showPassword ? 'text' : 'password'}
                name="password"
                value={form.password}
                onChange={handleChange}
                required
                autoComplete="new-password"
                className="app-input pr-11"
              />

              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute inset-y-0 right-3 flex items-center text-slate-300 hover:text-white"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? (
                  // eye-off icon
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    className="h-5 w-5"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                  >
                    <path d="M2 2l20 20" />
                    <path d="M10.58 10.58A2 2 0 0012 14a2 2 0 001.42-.58" />
                    <path d="M9.88 5.08A10.9 10.9 0 0112 5c7 0 10 7 10 7a18.2 18.2 0 01-2.5 3.57" />
                    <path d="M6.61 6.61A18.2 18.2 0 004 12s3 7 10 7c1.12 0 2.2-.2 3.2-.6" />
                  </svg>
                ) : (
                  // eye icon
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    className="h-5 w-5"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                  >
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8S1 12 1 12z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                )}
              </button>
            </div>

            {password.length > 0 && !isPasswordValid && (
              <p className="mt-2 text-sm text-amber-200/95" role="status">
                Add: {missingPasswordParts.join('; ')}.
              </p>
            )}
            {password.length > 0 && isPasswordValid && (
              <p className="mt-2 text-sm text-emerald-300/95" role="status">
                Password meets the required format.
              </p>
            )}
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 py-3.5 font-semibold text-white shadow-lg shadow-indigo-900/30 transition hover:from-indigo-500 hover:to-violet-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? 'Creating account…' : 'Create account'}
          </button>
        </form>
        <p className="mt-8 text-center text-sm text-slate-500">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-indigo-400 hover:text-indigo-300">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
};

export default Register;

