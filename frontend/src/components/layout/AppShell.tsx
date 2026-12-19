import { LogOut, Menu, UserRound, X } from 'lucide-react';
import { useState } from 'react';
import { NavLink, Outlet } from 'react-router';
import { useCurrentUser } from '../../api/queries';
import { useAuth } from '../../auth/AuthProvider';
import { navFor, ROLE_LABEL } from '../../lib/access';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { cx } from '../ui/cx';
import { ErrorState, Spinner } from '../ui/Feedback';
import { Logo } from './Logo';
import { AshokaChakra } from './GovtEmblem';

export function AppShell() {
  const me = useCurrentUser();
  const { logout } = useAuth();
  const [open, setOpen] = useState(false);

  if (me.isPending) return <div className="min-h-screen bg-surface"><Spinner label="Loading your profile…" /></div>;
  if (me.isError) {
    return <div className="mx-auto max-w-xl p-8"><ErrorState error={me.error} onRetry={() => void me.refetch()} title="Could not load your profile" /></div>;
  }
  const user = me.data;
  const items = navFor(user.roles);

  const nav = (
    <nav aria-label="Main" className="mt-6 flex flex-col gap-0.5 px-3">
      {items.map((item) => (
        <NavLink key={item.to} to={item.to} end={item.to === '/' || item.to === '/decisions' || item.to === '/parcels' || item.to === '/assessments'}
          onClick={() => setOpen(false)}
          className={({ isActive }) => cx('flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
            isActive ? 'bg-white/12 font-medium text-white' : 'text-brand-100/80 hover:bg-white/6 hover:text-white')}>
          <item.icon className="size-4 shrink-0" aria-hidden />
          {item.label}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen bg-surface lg:pl-64">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>
      {/* sidebar: fixed on desktop, drawer on tablet / mobile */}
      <aside className={cx('fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-brand-900 transition-transform lg:translate-x-0',
        open ? 'translate-x-0' : '-translate-x-full')} aria-label="Sidebar">
        <div className="flex items-center justify-between px-5 pt-5">
          <Logo />
          <button className="rounded p-1 text-brand-100 lg:hidden" onClick={() => setOpen(false)} aria-label="Close navigation"><X className="size-5" /></button>
        </div>
        {nav}
        <div className="mt-auto border-t border-white/10 p-4 text-xs text-brand-100/70">
          Decision support only. Kshetrapal never approves or rejects a loan.
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/30 lg:hidden" onClick={() => setOpen(false)} aria-hidden />}

      <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-line bg-panel/90 px-4 backdrop-blur sm:px-6">
        <button className="rounded-lg p-2 text-ink-soft hover:bg-brand-50 lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation">
          <Menu className="size-5" />
        </button>
        {/* min-w-0 + truncate: the notice gives way first, so the user block never wraps at ~800 px */}
        <div className="hidden min-w-0 flex-1 items-center gap-2 truncate text-sm text-ink-muted md:flex" title="Government of India · Ministry of Agriculture & Farmers Welfare — Decision support system">
          <AshokaChakra size={20} color="#0b2b5c" />
          <span className="truncate">
            <span className="font-serif font-semibold text-ink">Government of India</span>
            <span className="mx-1.5">·</span>
            <span>Decision support system — synthetic demonstration data</span>
          </span>
        </div>
        <div className="ml-auto flex shrink-0 items-center gap-3">
          <div className="flex min-w-0 items-center gap-2 text-right">
            <UserRound className="size-4 shrink-0 text-ink-muted" aria-hidden />
            <div className="min-w-0 leading-tight">
              <div className="max-w-[14rem] truncate whitespace-nowrap text-sm font-medium text-ink" data-testid="current-user"
                title={user.username ?? user.subject}>{user.username ?? user.subject}</div>
              <div className="flex justify-end gap-1 whitespace-nowrap">
                {user.roles.length === 0
                  ? <Badge tone="neutral">No Kshetrapal role</Badge>
                  : user.roles.map((r) => <span key={r} className="text-xs text-ink-muted">{ROLE_LABEL[r]}</span>)}
              </div>
            </div>
          </div>
          <Button variant="secondary" size="sm" onClick={logout} icon={<LogOut className="size-4" />} aria-label="Sign out">
            <span className="hidden sm:inline">Sign out</span>
          </Button>
        </div>
      </header>

      <main id="main" className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  );
}
