import { Link } from 'react-router-dom';
import type { HealthStatus } from '../api/types';

export function SiteFooter({ health }: { health: HealthStatus | null }) {
  return (
    <footer className="mnp-footer">
      <div className="mnp-container mnp-footer-grid">
        <div className="mnp-footer-col">
          <span className="mnp-footer-title">MNP Cinema</span>
          <p className="mnp-label">
            Direct streaming catalog with HTTP 206 byte range playback and TF-IDF similarity scoring.
          </p>
        </div>

        <div className="mnp-footer-col">
          <span className="mnp-footer-title">Catalog</span>
          <Link className="mnp-footer-link" to="/">
            Browse films
          </Link>
          <Link className="mnp-footer-link" to="/recommendations">
            Personalized feed
          </Link>
          <Link className="mnp-footer-link" to="/library">
            Continue watching
          </Link>
        </div>

        <div className="mnp-footer-col">
          <span className="mnp-footer-title">Workspace</span>
          <Link className="mnp-footer-link" to="/auth">
            Account access
          </Link>
          <Link className="mnp-footer-link" to="/admin">
            Admin studio
          </Link>
          <a className="mnp-footer-link" href="/hairline-reel-deck.html?theme=dark" target="_blank" rel="noreferrer">
            Reel deck diagram
          </a>
        </div>

        <div className="mnp-footer-col">
          <span className="mnp-footer-title">Service</span>
          <span className="mnp-label mnp-num">
            {health ? `${health.service} v${health.version}` : 'API status unavailable'}
          </span>
          <span className="mnp-label">
            {health ? `Database ${health.database}` : 'Database offline'}
          </span>
        </div>
      </div>
    </footer>
  );
}
