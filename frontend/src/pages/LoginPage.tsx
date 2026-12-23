import { Eye, EyeOff, Loader2, LogIn, ShieldCheck } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { DEMO_USERS, setDemoRole } from '../auth/demoRole';
import { Logo } from '../components/layout/Logo';

const USERNAME_TO_ROLE: Record<string, keyof typeof DEMO_USERS> = Object.fromEntries(
  Object.entries(DEMO_USERS).map(([role, u]) => [u.username.toLowerCase(), role as keyof typeof DEMO_USERS]),
);

export function LoginPage() {
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    if (!username.trim() || !password) {
      setError('Enter your username and password to continue.');
      return;
    }
    const role = USERNAME_TO_ROLE[username.trim().toLowerCase()];
    if (!role) {
      setError('That account is not recognised. Check your username and try again.');
      return;
    }
    setSubmitting(true);
    // Brief delay to simulate the identity-service round-trip.
    window.setTimeout(() => {
      setDemoRole(role);
      navigate('/dashboard', { replace: true });
    }, 700);
  }

  return (
    <main className="min-h-screen bg-gradient-to-br from-brand-900 via-brand-900 to-brand-800 text-white">
      <header className="border-b border-white/5">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link to="/" className="transition hover:opacity-80">
            <Logo />
          </Link>
          <div className="hidden text-right text-xs leading-tight text-brand-100/70 sm:block">
            <div className="font-semibold text-white/90">Government of India</div>
            <div>Ministry of Agriculture &amp; Farmers Welfare</div>
          </div>
        </div>
      </header>

      <div className="flex h-1.5 w-full">
        <div className="flex-1 bg-[#ff9933]" />
        <div className="flex-1 bg-white" />
        <div className="flex-1 bg-[#138808]" />
      </div>

      <section className="flex items-center justify-center px-6 py-16">
        <div className="w-full max-w-md">
          <div className="rounded-2xl border border-white/10 bg-white/[0.04] p-8 shadow-2xl shadow-black/30 ring-1 ring-white/5 backdrop-blur-sm">
            <div className="mb-6 flex items-center gap-3">
              <div className="inline-flex size-10 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-300">
                <ShieldCheck className="size-5" aria-hidden />
              </div>
              <div>
                <h1 className="text-xl font-semibold text-white">Sign in</h1>
                <p className="text-xs text-brand-100/70">Kshetrapal identity service</p>
              </div>
            </div>

            <form onSubmit={onSubmit} className="space-y-4" noValidate>
              <div>
                <label htmlFor="username" className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-brand-100/70">
                  Username
                </label>
                <input
                  id="username"
                  type="text"
                  autoComplete="username"
                  autoFocus
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-lg border border-white/10 bg-brand-900/60 px-3.5 py-2.5 text-sm text-white placeholder-brand-100/40 outline-none ring-emerald-500/40 transition focus:border-emerald-500/50 focus:ring-2"
                  placeholder="your.username"
                  disabled={submitting}
                />
              </div>
              <div>
                <label htmlFor="password" className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-brand-100/70">
                  Password
                </label>
                <div className="relative">
                  <input
                    id="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-lg border border-white/10 bg-brand-900/60 px-3.5 py-2.5 pr-11 text-sm text-white placeholder-brand-100/40 outline-none ring-emerald-500/40 transition focus:border-emerald-500/50 focus:ring-2"
                    placeholder="••••••••"
                    disabled={submitting}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute inset-y-0 right-0 flex items-center px-3 text-brand-100/60 transition hover:text-white"
                    tabIndex={-1}
                  >
                    {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
              </div>

              {error && (
                <div className="rounded-lg border border-red-400/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-emerald-500/20 ring-1 ring-emerald-400/40 transition hover:bg-emerald-400 disabled:opacity-70"
              >
                {submitting ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Signing in…
                  </>
                ) : (
                  <>
                    <LogIn className="size-4" />
                    Sign in
                  </>
                )}
              </button>

              <div className="pt-2 text-center text-xs text-brand-100/50">
                By signing in you accept the terms of use for authorised Government of India personnel.
              </div>
            </form>
          </div>

          <div className="mt-4 text-center text-xs text-brand-100/60">
            Trouble signing in? Contact your Kshetrapal administrator.
          </div>
        </div>
      </section>
    </main>
  );
}
