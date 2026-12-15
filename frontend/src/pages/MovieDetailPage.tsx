import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Badge } from '@astryxdesign/core/Badge';
import { Button } from '@astryxdesign/core/Button';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { ArrowLeft, Bookmark, BookmarkCheck, Radio } from 'lucide-react';
import { ApiProblemError, resolveMediaUrl, resolvePosterUrl } from '../api/http';
import { MovieAiStudio } from '../components/MovieAiStudio';
import { mnpApi } from '../api/mnpApi';
import type {
  MediaRangeProbe,
  MovieDetail,
  ProblemDetails,
  RecommendationResponse,
} from '../api/types';
import { FilmFrame } from '../components/FilmFrame';
import { ProblemBanner } from '../components/ProblemBanner';
import { useAuth } from '../state/AuthContext';

const RATING_STEPS = [1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5];

export function MovieDetailPage() {
  const { movieId } = useParams<{ movieId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const [movie, setMovie] = useState<MovieDetail | null>(null);
  const [similar, setSimilar] = useState<RecommendationResponse | null>(null);
  const [isFavorite, setIsFavorite] = useState(false);
  const [userScore, setUserScore] = useState<number | null>(null);
  const [savedSeconds, setSavedSeconds] = useState(0);
  const [probe, setProbe] = useState<MediaRangeProbe | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState(false);
  const [problem, setProblem] = useState<ProblemDetails | null>(null);

  useEffect(() => {
    if (!movieId) return;
    const controller = new AbortController();
    setLoading(true);
    setProblem(null);
    setProbe(null);
    setStatusMessage('');

    Promise.all([
      mnpApi.getMovie(movieId, controller.signal),
      mnpApi.getSimilarMovies(movieId, 6, controller.signal),
    ])
      .then(([detail, sim]) => {
        setMovie(detail);
        setSimilar(sim);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        if (err instanceof ApiProblemError) setProblem(err.problem);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [movieId]);

  useEffect(() => {
    if (!user || !movieId) {
      setIsFavorite(false);
      setSavedSeconds(0);
      return;
    }
    const controller = new AbortController();
    Promise.all([
      mnpApi.listFavorites(1, 100, controller.signal),
      mnpApi.listWatchProgress(1, 100, controller.signal),
    ])
      .then(([favPage, progPage]) => {
        setIsFavorite(favPage.items.some((f) => f.movieId === movieId));
        const prog = progPage.items.find((p) => p.movieId === movieId);
        if (prog) {
          setSavedSeconds(prog.positionSeconds);
        }
      })
      .catch(() => {
        // Non-critical user state hydration.
      });
    return () => controller.abort();
  }, [user, movieId]);

  const handleToggleFavorite = async () => {
    if (!movie) return;
    if (!user) {
      navigate('/auth');
      return;
    }
    setBusyAction(true);
    setProblem(null);
    try {
      if (isFavorite) {
        await mnpApi.removeFavorite(movie.id);
        setIsFavorite(false);
        setStatusMessage('Removed from favorites (HTTP 204 No Content).');
      } else {
        const { status } = await mnpApi.addFavoriteWithStatus(movie.id);
        setIsFavorite(true);
        setStatusMessage(
          status === 201
            ? 'Saved to favorites (HTTP 201 Created).'
            : `Already in favorites (HTTP ${status} OK, idempotent).`,
        );
      }
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setBusyAction(false);
    }
  };

  const handleVerifyIdempotentPut = async () => {
    if (!movie || !user) return;
    setBusyAction(true);
    setProblem(null);
    try {
      const { status } = await mnpApi.addFavoriteWithStatus(movie.id);
      setIsFavorite(true);
      setStatusMessage(
        status === 201
          ? 'Created favorite (HTTP 201 Created).'
          : `Repeated PUT returned HTTP ${status} OK (idempotent).`,
      );
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setBusyAction(false);
    }
  };

  const handleRate = async (score: number) => {
    if (!movie) return;
    if (!user) {
      navigate('/auth');
      return;
    }
    setBusyAction(true);
    setProblem(null);
    try {
      await mnpApi.rateMovie(movie.id, score);
      setUserScore(score);
      const updated = await mnpApi.getMovie(movie.id);
      setMovie(updated);
      setStatusMessage(`Saved rating ${score.toFixed(1)}.`);
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setBusyAction(false);
    }
  };

  const handleSaveProgress = async (markCompleted = false) => {
    if (!movie) return;
    if (!user) {
      navigate('/auth');
      return;
    }
    const playerTime = Math.floor(videoRef.current?.currentTime ?? 0);
    const currentPos = playerTime > 0 ? playerTime : Math.max(savedSeconds + 30, 30);
    setBusyAction(true);
    setProblem(null);
    try {
      const saved = await mnpApi.saveWatchProgress(movie.id, currentPos, markCompleted);
      setSavedSeconds(saved.positionSeconds);
      setStatusMessage(
        saved.completed
          ? 'Marked playback complete.'
          : `Saved playback position at ${saved.positionSeconds}s.`,
      );
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setBusyAction(false);
    }
  };

  const handleVerifyRange = async () => {
    if (!movie?.streamUrl) return;
    setProblem(null);
    try {
      const result = await mnpApi.probeMediaRange(movie.streamUrl);
      setProbe(result);
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    }
  };

  if (loading) {
    return (
      <div className="mnp-container mnp-section--page">
        <Skeleton height={420} />
      </div>
    );
  }

  if (!movie) {
    return (
      <div className="mnp-container mnp-section--page">
        <ProblemBanner problem={problem} />
        <EmptyState
          title="Film not found"
          description="The requested identifier is unavailable or hidden."
          actions={<Button label="Back to catalog" variant="primary" onClick={() => navigate('/')} />}
        />
      </div>
    );
  }

  const streamSrc = movie.streamUrl ? resolveMediaUrl(movie.streamUrl) : '';

  return (
    <div className="mnp-container mnp-section--page">
      <div className="mnp-form-stack">
        <div>
          <Button
            label="Back to catalog"
            variant="ghost"
            size="sm"
            icon={<ArrowLeft size={16} strokeWidth={1.5} />}
            onClick={() => navigate('/')}
          />
        </div>

        <div className="mnp-section-head">
          <div>
            <h1 className="mnp-display mnp-h1">{movie.title}</h1>
            <p className="mnp-lead">{movie.overview}</p>
          </div>
          <Badge label={movie.status === 'published' ? 'Published' : 'Hidden'} variant="neutral" />
        </div>

        <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />

        {statusMessage && (
          <div className="mnp-label" role="status">
            {statusMessage}
          </div>
        )}

        <div className="mnp-detail-grid">
          <div className="mnp-form-stack">
            {streamSrc ? (
              <video
                ref={videoRef}
                className="mnp-video-box"
                controls
                playsInline
                preload="metadata"
                poster={resolvePosterUrl(movie.posterUrl) ?? '/poster-midnight.svg'}
                src={streamSrc}
              />
            ) : (
              <FilmFrame
                title={movie.title}
                posterUrl={movie.posterUrl}
                releaseYear={movie.releaseYear}
                durationMinutes={movie.durationMinutes}
              />
            )}

            <div className="mnp-well">
              <div className="mnp-section-head">
                <div>
                  <h2 className="mnp-h3">Stream range telemetry</h2>
                  <p className="mnp-label">
                    {streamSrc ? streamSrc : 'No video file attached to this record'}
                  </p>
                </div>
                {streamSrc && (
                  <Button
                    label="Verify HTTP 206"
                    variant="secondary"
                    size="sm"
                    icon={<Radio size={16} strokeWidth={1.5} />}
                    onClick={() => void handleVerifyRange()}
                  />
                )}
              </div>

              {probe && (
                <dl className="mnp-spec-list">
                  <div className="mnp-spec-row">
                    <dt className="mnp-spec-dt">Status</dt>
                    <dd className="mnp-spec-dd">{probe.status} Partial Content</dd>
                  </div>
                  <div className="mnp-spec-row">
                    <dt className="mnp-spec-dt">Content range</dt>
                    <dd className="mnp-spec-dd">{probe.contentRange ?? 'Unreported'}</dd>
                  </div>
                  <div className="mnp-spec-row">
                    <dt className="mnp-spec-dt">Accept ranges</dt>
                    <dd className="mnp-spec-dd">{probe.acceptRanges ?? 'bytes'}</dd>
                  </div>
                </dl>
              )}
            </div>
          </div>

          <div className="mnp-well">
            <div className="mnp-form-stack">
              <h2 className="mnp-h3">Technical metadata</h2>
              <dl className="mnp-spec-list">
                <div className="mnp-spec-row">
                  <dt className="mnp-spec-dt">Director</dt>
                  <dd className="mnp-spec-dd">{movie.director}</dd>
                </div>
                <div className="mnp-spec-row">
                  <dt className="mnp-spec-dt">Release</dt>
                  <dd className="mnp-spec-dd">{movie.releaseYear}</dd>
                </div>
                <div className="mnp-spec-row">
                  <dt className="mnp-spec-dt">Runtime</dt>
                  <dd className="mnp-spec-dd">{movie.durationMinutes} min</dd>
                </div>
                <div className="mnp-spec-row">
                  <dt className="mnp-spec-dt">Average rating</dt>
                  <dd className="mnp-spec-dd">
                    {movie.averageRating.toFixed(1)} ({movie.ratingCount})
                  </dd>
                </div>
                <div className="mnp-spec-row">
                  <dt className="mnp-spec-dt">Genres</dt>
                  <dd className="mnp-spec-dd">{movie.genres.map((g) => g.name).join(', ')}</dd>
                </div>
                <div className="mnp-spec-row">
                  <dt className="mnp-spec-dt">Cast</dt>
                  <dd className="mnp-spec-dd">{movie.cast.join(', ')}</dd>
                </div>
              </dl>

              <div className="mnp-hero-actions">
                <Button
                  label={isFavorite ? 'Saved in favorites' : 'Add to favorites'}
                  variant={isFavorite ? 'primary' : 'secondary'}
                  isDisabled={busyAction}
                  icon={
                    isFavorite ? (
                      <BookmarkCheck size={16} strokeWidth={1.5} />
                    ) : (
                      <Bookmark size={16} strokeWidth={1.5} />
                    )
                  }
                  onClick={() => void handleToggleFavorite()}
                />
                {isFavorite && (
                  <Button
                    label="Verify idempotent PUT"
                    variant="secondary"
                    isDisabled={busyAction}
                    onClick={() => void handleVerifyIdempotentPut()}
                  />
                )}
                <Button
                  label={savedSeconds > 0 ? `Save progress (${savedSeconds}s)` : 'Save progress'}
                  variant="secondary"
                  isDisabled={busyAction}
                  onClick={() => void handleSaveProgress(false)}
                />
                <Button
                  label="Mark watched"
                  variant="secondary"
                  isDisabled={busyAction}
                  onClick={() => void handleSaveProgress(true)}
                />
              </div>

              <div>
                <div className="mnp-label">Rate this title</div>
                <div className="mnp-rating-strip">
                  {RATING_STEPS.map((val) => (
                    <button
                      key={val}
                      type="button"
                      disabled={busyAction}
                      className={userScore === val ? 'mnp-score-btn is-active' : 'mnp-score-btn'}
                      onClick={() => void handleRate(val)}
                    >
                      {val.toFixed(1)}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>

        <MovieAiStudio movieId={movie.id} hasVideo={Boolean(streamSrc)} />

        <section className="mnp-section">
          <div className="mnp-section-head">
            <div>
              <h2 className="mnp-display mnp-h2">Similar films</h2>
              <p className="mnp-label mnp-num">
                {similar
                  ? `Strategy ${similar.strategy}, model v${similar.modelVersion ?? '1.0.0'}`
                  : 'Loading similar films'}
              </p>
            </div>
          </div>

          {!similar || similar.items.length === 0 ? (
            <EmptyState
              title="No similar films ranked"
              description="Additional published titles are required to compute TF-IDF overlap."
            />
          ) : (
            <div className="mnp-row-list">
              {similar.items.map((item) => (
                <div key={item.movie.id} className="mnp-row-item">
                  <div>
                    <Link className="mnp-film-title" to={`/movies/${item.movie.id}`}>
                      {item.movie.title}
                    </Link>
                    <p className="mnp-label">{item.reason}</p>
                    <div className="mnp-meter" aria-hidden="true">
                      <span
                        className="mnp-meter-fill"
                        style={{ width: `${Math.max(8, Math.round(item.score * 100))}%` }}
                      />
                    </div>
                  </div>
                  <div className="mnp-spec-dd mnp-num">
                    {Math.round(item.score * 100)}%
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
