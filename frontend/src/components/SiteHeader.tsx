import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { Button } from '@astryxdesign/core/Button';
import { Menu, X } from 'lucide-react';
import { useAuth } from '../state/AuthContext';

export function SiteHeader() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    isActive ? 'mnp-nav-link is-active' : 'mnp-nav-link';

  const handleLogout = () => {
    logout();
    setMenuOpen(false);
    navigate('/');
  };

  return (
    <header className="mnp-header">
      <div className="mnp-container mnp-header-inner">
        <Link className="mnp-brand" to="/" onClick={() => setMenuOpen(false)}>
          <span className="mnp-brand-mark" aria-hidden="true" />
          <span>MNP Cinema</span>
        </Link>

        <nav className="mnp-nav" aria-label="Primary">
          <NavLink className={navLinkClass} to="/" end>
            Catalog
          </NavLink>
          <NavLink className={navLinkClass} to="/recommendations">
            Recommendations
          </NavLink>
          <NavLink className={navLinkClass} to="/library">
            Library
          </NavLink>
          {user?.role === 'admin' && (
            <NavLink className={navLinkClass} to="/admin">
              Studio
            </NavLink>
          )}
        </nav>

        <div className="mnp-nav-actions">
          {user ? (
            <>
              <span className="mnp-nav-account">{user.displayName}</span>
              <Button label="Sign out" variant="secondary" size="sm" onClick={handleLogout} />
            </>
          ) : (
            <Button
              label="Sign in"
              variant="primary"
              size="sm"
              onClick={() => navigate('/auth')}
            />
          )}
        </div>

        <div className="mnp-mobile-toggle">
          <Button
            label={menuOpen ? 'Close menu' : 'Open menu'}
            isIconOnly
            variant="secondary"
            size="sm"
            icon={menuOpen ? <X size={16} strokeWidth={1.5} /> : <Menu size={16} strokeWidth={1.5} />}
            onClick={() => setMenuOpen((prev) => !prev)}
          />
        </div>
      </div>

      <div className={menuOpen ? 'mnp-mobile-drawer is-open' : 'mnp-mobile-drawer'}>
        <NavLink className={navLinkClass} to="/" end onClick={() => setMenuOpen(false)}>
          Catalog
        </NavLink>
        <NavLink className={navLinkClass} to="/recommendations" onClick={() => setMenuOpen(false)}>
          Recommendations
        </NavLink>
        <NavLink className={navLinkClass} to="/library" onClick={() => setMenuOpen(false)}>
          Library
        </NavLink>
        {user?.role === 'admin' && (
          <NavLink className={navLinkClass} to="/admin" onClick={() => setMenuOpen(false)}>
            Studio
          </NavLink>
        )}
        {user ? (
          <Button label="Sign out" variant="secondary" size="sm" onClick={handleLogout} />
        ) : (
          <Button
            label="Sign in"
            variant="primary"
            size="sm"
            onClick={() => {
              setMenuOpen(false);
              navigate('/auth');
            }}
          />
        )}
      </div>
    </header>
  );
}
