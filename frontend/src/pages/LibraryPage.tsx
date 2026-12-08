import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@astryxdesign/core/Button';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { ApiProblemError } from '../api/http';
import { mnpApi } from '../api/mnpApi';
import type { ContinueWatchingItem, FavoriteItem, Genre, ProblemDetails } from '../api/types';
import { FilmRowCard } from '../components/FilmRowCard';
import { HairlineReelDeck } from '../components/HairlineReelDeck';
import { ProblemBanner } from '../components/ProblemBanner';
import { useAuth } from '../state/AuthContext';

export function LibraryPage() {
  const { user, isHydrating } = useAuth();
  const navigate = useNavigate();

  const [tab, setTab] = useState<'progress' | 'favorites' | 'preferences'>('progress');
  const [progressItems, setProgressItems] = useState<ContinueWatchingItem[]>([]);
  const [favorites, setFavorites] = useState<FavoriteItem[]>([]);
  const [genres, setGenres] = useState<Genre[]>([]);
  const [selectedGenreIds, setSelectedGenreIds] = useState<string[]>([]);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [loading, setLoading] = useState(true);
  const [problem, setProblem] = useState<ProblemDetails | null>(null);

  useEffect(() => {
    if (isHydrating) return;
    if (!user) {
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setProblem(null);

    Promise.all([
      mnpApi.listWatchProgress(1, 50, controller.signal),
      mnpApi.listFavorites(1, 50, controller.signal),
      mnpApi.listGenres(controller.signal),
      mnpApi.getGenrePreferences(controller.signal),
    ])
      .then(([progRes, favRes, genreRes, prefRes]) => {
        setProgressItems(progRes.items);
        setFavorites(favRes.items);
        setGenres(genreRes.items);
        setSelectedGenreIds(prefRes.genreIds);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        if (err instanceof ApiProblemError) setProblem(err.problem);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [user, isHydrating]);

  const handleTogglePreference = async (genreId: string) => {
    const exists = selectedGenreIds.includes(genreId);
    const nextIds = exists
      ? selectedGenreIds.filter((id) => id !== genreId)
      : [...selectedGenreIds, genreId];
    setSelectedGenreIds(nextIds);
    setSavingPrefs(true);
    setProblem(null);
    try {
      const updated = await mnpApi.updateGenrePreferences(nextIds);
      setSelectedGenreIds(updated.genreIds);
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setSavingPrefs(false);
    }
  };

  const handleRemoveFavorite = async (movieId: string) => {
    setProblem(null);
    try {
      await mnpApi.removeFavorite(movieId);
      setFavorites((prev) => prev.filter((item) => item.movieId !== movieId));
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    }
  };

  if (!isHydrating && !user) {
    return (
      <div className="mnp-container mnp-section--page">
        <div className="mnp-hairline-split">
          <div className="mnp-form-stack">
            <h1 className="mnp-display mnp-h1">Personal library</h1>
            <p className="mnp-lead">
              Sign in to resume playback across sessions and organize your saved film queue.
            </p>
            <div className="mnp-hero-actions">
              <Button label="Sign in" variant="primary" size="lg" onClick={() => navigate('/auth')} />
              <Button label="Browse catalog" variant="secondary" size="lg" onClick={() => navigate('/')} />
            </div>
          </div>
          <HairlineReelDeck title="Saved reels" />
        </div>
      </div>
    );
  }

  return (
    <div className="mnp-container mnp-section--page">
      <div className="mnp-section-head">
        <div>
          <h1 className="mnp-display mnp-h1">Personal library</h1>
          <p className="mnp-label mnp-num">
            {progressItems.length} playback records, {favorites.length} saved films
          </p>
        </div>

        <SegmentedControl
          label="Library view"
          value={tab}
          onChange={(val) => setTab(val as 'progress' | 'favorites' | 'preferences')}
        >
          <SegmentedControlItem value="progress" label="Continue watching" />
          <SegmentedControlItem value="favorites" label="Favorites" />
          <SegmentedControlItem value="preferences" label="Preferences" />
        </SegmentedControl>
      </div>

      <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />

      {loading ? (
        <Skeleton height={280} />
      ) : tab === 'progress' ? (
        progressItems.length === 0 ? (
          <EmptyState
            title="No playback history"
            description="Start watching any published film to record playback checkpoints."
            actions={<Button label="Browse catalog" variant="primary" onClick={() => navigate('/')} />}
          />
        ) : (
          <div className="mnp-row-list">
            {progressItems.map((entry) => {
              const totalSec = Math.max(60, entry.movie.durationMinutes * 60);
              const pct = entry.completed ? 100 : Math.min(100, Math.round((entry.positionSeconds / totalSec) * 100));
              return (
                <div key={entry.movieId} className="mnp-row-item">
                  <div>
                    <div className="mnp-film-title">{entry.movie.title}</div>
                    <p className="mnp-label mnp-num">
                      {entry.completed
                        ? 'Completed'
                        : `Position ${entry.positionSeconds}s of ${totalSec}s (${pct}%)`}
                    </p>
                    <div className="mnp-meter" aria-hidden="true">
                      <span className="mnp-meter-fill" style={{ width: `${Math.max(4, pct)}%` }} />
                    </div>
                  </div>
                  <Button
                    label="Resume"
                    variant="secondary"
                    size="sm"
                    onClick={() => navigate(`/movies/${entry.movieId}`)}
                  />
                </div>
              );
            })}
          </div>
        )
      ) : tab === 'favorites' ? (
        favorites.length === 0 ? (
          <EmptyState
            title="No favorite films"
            description="Save films from the catalog or detail view to keep them here."
            actions={<Button label="Browse catalog" variant="primary" onClick={() => navigate('/')} />}
          />
        ) : (
          <div className="mnp-catalog-grid">
            {favorites.map((fav) => (
              <div key={fav.movieId} className="mnp-form-stack">
                <FilmRowCard movie={fav.movie} />
                <Button
                  label="Remove"
                  variant="ghost"
                  size="sm"
                  onClick={() => void handleRemoveFavorite(fav.movieId)}
                />
              </div>
            ))}
          </div>
        )
      ) : (
        <div className="mnp-well">
          <div className="mnp-form-stack">
            <h2 className="mnp-h3">Genre preferences</h2>
            <p className="mnp-label mnp-num">
              {selectedGenreIds.length} selected genres stored for recommendation fallback
            </p>
            <div className="mnp-genre-bar" role="group" aria-label="Saved genre preferences">
              {genres.map((g) => {
                const selected = selectedGenreIds.includes(g.id);
                return (
                  <button
                    key={g.id}
                    type="button"
                    disabled={savingPrefs}
                    className={selected ? 'mnp-filter-chip is-selected' : 'mnp-filter-chip'}
                    onClick={() => void handleTogglePreference(g.id)}
                  >
                    {g.name}
                  </button>
                );
              })}
            </div>
            <div className="mnp-hero-actions">
              <Button
                label="View recommendations"
                variant="primary"
                size="sm"
                onClick={() => navigate('/recommendations')}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
