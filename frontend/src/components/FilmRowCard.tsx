import { Link } from 'react-router-dom';
import type { MovieSummary } from '../api/types';
import { FilmFrame } from './FilmFrame';

export function FilmRowCard({
  movie,
  footerNote,
}: {
  movie: MovieSummary;
  footerNote?: string;
}) {
  return (
    <Link className="mnp-film-card" to={`/movies/${movie.id}`}>
      <FilmFrame
        title={movie.title}
        posterUrl={movie.posterUrl}
        releaseYear={movie.releaseYear}
        durationMinutes={movie.durationMinutes}
        variant="poster"
      />
      <div className="mnp-film-body">
        <div className="mnp-film-title">{movie.title}</div>
        <div className="mnp-film-specs">
          <span>{movie.releaseYear}</span>
          <span>{movie.durationMinutes} min</span>
          <span>Rating {movie.averageRating.toFixed(1)}</span>
        </div>
        {movie.genres.length > 0 && (
          <div className="mnp-film-genres">
            {movie.genres.slice(0, 2).map((g) => g.name).join(', ')}
          </div>
        )}
        {footerNote && <div className="mnp-label">{footerNote}</div>}
      </div>
    </Link>
  );
}
