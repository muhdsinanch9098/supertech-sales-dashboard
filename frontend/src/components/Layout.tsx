import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

const NAV = [
  { to: '/', label: 'Dashboard', icon: '▦', title: 'Sales Overview' },
  { to: '/upload', label: 'Upload Reports', icon: '⇧', title: 'Upload Sales Reports' },
  { to: '/transactions', label: 'Transactions', icon: '▤', title: 'Transaction Explorer' },
  { to: '/team', label: 'Sales Team', icon: '♙', title: 'Sales Team Performance' },
  { to: '/products', label: 'Products', icon: '▣', title: 'Product Performance' },
  { to: '/customers', label: 'Customers', icon: '☰', title: 'Customer Performance' },
  { to: '/companies', label: 'Company Comparison', icon: '⇄', title: 'Company Comparison' },
  { to: '/reports', label: 'Reports', icon: '⤓', title: 'Reports & Exports' },
  { to: '/imports', label: 'Import History', icon: '◷', title: 'Import History' },
];

/** Resolves the section heading for nested routes, including individual import reviews. */
function titleFor(path: string): string {
  if (path.startsWith('/imports/')) return 'Import Details';
  const hit = NAV.find((n) => (n.to === '/' ? path === '/' : path === n.to || path.startsWith(n.to + '/')));
  return hit?.title ?? 'Sales Intelligence';
}

/** Hosts nested sales routes and account controls within the authenticated navigation shell. */
export function Layout() {
  const { me, logout } = useAuth();
  const { pathname } = useLocation();
  const initial = (me.name || me.email).trim().charAt(0).toUpperCase();
  return (
    <div className="flex min-h-screen max-sm:block">
      <aside className="w-[215px] shrink-0 bg-navy px-3.5 py-[25px] text-navy-text max-md:w-[165px] max-sm:flex max-sm:w-full max-sm:items-center max-sm:gap-1.5 max-sm:overflow-x-auto max-sm:p-2.5">
        <div className="mx-2 mb-[35px] text-[19px] font-extrabold text-white max-sm:mx-0 max-sm:mb-0 max-sm:mr-2 max-sm:whitespace-nowrap max-sm:text-[13px]">
          ◈ SUPERTECH
          <small className="mt-[5px] block text-[10px] font-normal tracking-[2px] text-navy-muted max-sm:hidden">SALES INTELLIGENCE</small>
        </div>
        <nav aria-label="Main" className="max-sm:flex max-sm:gap-1.5">
          {NAV.map((n) => (
            <NavLink
              key={n.to} to={n.to} end={n.to === '/'}
              className={({ isActive }) =>
                `mb-[5px] block w-full rounded-[9px] p-[13px] text-left text-sm text-inherit no-underline hover:bg-brand-dark hover:text-white max-sm:mb-0 max-sm:w-auto max-sm:whitespace-nowrap max-sm:p-2.5 ${isActive ? 'bg-brand-dark text-white' : ''}`
              }
            >
              <span aria-hidden="true" className="mr-1.5">{n.icon}</span>{n.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 max-w-[1500px] flex-1 p-7 max-md:p-4">
        <header className="mb-[22px] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1>{titleFor(pathname)}</h1>
            <div className="sub">Management portal</div>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2.5">
              {me.picture ? (
                <img src={me.picture} alt="" referrerPolicy="no-referrer" className="h-8 w-8 rounded-full" />
              ) : (
                <span aria-hidden="true" className="flex h-8 w-8 items-center justify-center rounded-full bg-brand text-sm font-bold text-white">{initial}</span>
              )}
              <div className="text-xs leading-tight">
                <div className="font-semibold text-ink-soft">{me.name || me.email}</div>
                {me.name && <div className="text-ink-muted">{me.email}</div>}
              </div>
            </div>
            <button className="btn" onClick={() => void logout()}>Logout</button>
          </div>
        </header>
        <Outlet />
        <div className="mt-6 text-[11px] text-ink-faint">Supertech Computer · Sales Intelligence Platform</div>
      </main>
    </div>
  );
}
