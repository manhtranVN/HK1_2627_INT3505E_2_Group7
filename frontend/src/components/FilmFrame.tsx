import { useEffect, useState } from 'react';
import { Film } from 'lucide-react';
import { resolvePosterUrl } from '../api/http';

export function FilmFrame({
  title,
  posterUrl,
  releaseYear,
  durationMinutes,
  variant = 'landscape',
  priority = false,
}: {
  title: string;
  posterUrl?: string;
  releaseYear: number;
  durationMinutes: number;
  variant?: 'landscape' | 'poster';
  priority?: boolean;
}) {
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [posterUrl]);

  const resolvedPoster = resolvePosterUrl(posterUrl);
  const showImg = Boolean(resolvedPoster) && !imgFailed;

  return (
    <div className={variant === 'poster' ? 'mnp-frame mnp-frame--poster' : 'mnp-frame'}>
      {resolvedPoster && showImg && (
        <img
          className="mnp-frame-img"
          src={resolvedPoster}
          alt={title}
          fetchPriority={priority ? 'high' : 'auto'}
          onError={() => setImgFailed(true)}
        />
      )}
      <div className="mnp-frame-plate">
        {!showImg && <Film size={16} strokeWidth={1.5} color="var(--color-accent)" aria-hidden="true" />}
        <div className="mnp-frame-title">{title}</div>
        <div className="mnp-frame-meta">
          <span>{releaseYear}</span>
          <span>{durationMinutes} min</span>
        </div>
      </div>
    </div>
  );
}
