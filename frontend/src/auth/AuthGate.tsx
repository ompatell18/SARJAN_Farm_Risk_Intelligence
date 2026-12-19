import { LogIn, ShieldX } from 'lucide-react';
import type { ReactNode } from 'react';
import { Button } from '../components/ui/Button';
import { Logo } from '../components/layout/Logo';
import { useAuth } from './AuthProvider';

function Splash({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-brand-900 p-6">
      <div className="w-full max-w-md rounded-2xl bg-brand-800/60 p-8 text-center ring-1 ring-white/10">
        <div className="mb-6 flex justify-center"><Logo /></div>
        <h1 className="text-lg font-semibold text-white">{title}</h1>
        <div className="mt-2 text-sm text-brand-100/80">{children}</div>
      </div>
    </main>
  );
}

/** Renders the app only for a signed-in session; otherwise a sign-in / expired / error screen. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { status, login } = useAuth();
  if (status === 'initializing') {
    return <Splash title="Signing you in…"><p role="status">Connecting to the Kshetrapal identity service (Keycloak).</p></Splash>;
  }
  if (status === 'expired') {
    return (
      <Splash title="Your session has ended">
        <p>For security, sessions expire after a period of inactivity or when you sign out elsewhere. Nothing you saved is lost.</p>
        <Button className="mt-6 w-full" onClick={login} icon={<LogIn className="size-4" />}>Sign in again</Button>
      </Splash>
    );
  }
  if (status === 'error') {
    return (
      <Splash title="Sign-in is unavailable">
        <p className="flex items-center justify-center gap-2"><ShieldX className="size-4" aria-hidden />The identity service could not be reached.</p>
        <p className="mt-2">Check that Keycloak is running, then try again.</p>
        <Button className="mt-6 w-full" onClick={login} icon={<LogIn className="size-4" />}>Try again</Button>
      </Splash>
    );
  }
  return <>{children}</>;
}
