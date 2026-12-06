import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '@astryxdesign/core/Button';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { ApiProblemError } from '../api/http';
import { mnpApi } from '../api/mnpApi';
import type { Genre, ProblemDetails, RecommendationResponse } from '../api/types';
import { HairlineReelDeck } from '../components/HairlineReelDeck';
import { ProblemBanner } from '../components/ProblemBanner';
import { useAuth } from '../state/AuthContext';

export function RecommendationsPage() {
  const { user, isHydrating } = useAuth();
  const navigate = useNavigate();

  const [genres, setGenres] = useState<Genre[]>([]);
  const [selectedGenreIds, setSelectedGenreIds] = useState<string[]>([]);
  const [recs, setRecs] = useState<RecommendationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [savingPrefs, setSavingPrefs] = useState(false);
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
      mnpApi.listGenres(controller.signal),
      mnpApi.getGenrePreferences(controller.signal),
      mnpApi.getRecommendations(12, controller.signal),
    ])
      .then(([genreRes, prefRes, recRes]) => {
        setGenres(genreRes.items);
        setSelectedGenreIds(prefRes.genreIds);
        setRecs(recRes);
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

  const toggleGenre = async (genreId: string) => {
    const exists = selectedGenreIds.includes(genreId);
    const nextIds = exists
      ? selectedGenreIds.filter((id) => id !== genreId)
      : [...selectedGenreIds, genreId];

    setSelectedGenreIds(nextIds);
    setSavingPrefs(true);
    setProblem(null);
    try {
      await mnpApi.updateGenrePreferences(nextIds);
      const refreshed = await mnpApi.getRecommendations(12);
      setRecs(refreshed);
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setSavingPrefs(false);
    }
  };

  if (!isHydrating && !user) {
    return (
      <div className="mnp-container mnp-section--page">
        <div className="mnp-hairline-split">
          <div className="mnp-form-stack">
            <h1 className="mnp-display mnp-h1">Personalized recommendations</h1>
            <p className="mnp-lead">
              Sign in to blend your watch history, high ratings, and preferred genres into a ranked film slate.
            </p>
            <div className="mnp-hero-actions">
              <Button label="Sign in" variant="primary" size="lg" onClick={() => navigate('/auth')} />
              <Button label="Browse catalog" variant="secondary" size="lg" onClick={() => navigate('/')} />
            </div>
          </div>
          <HairlineReelDeck title="Screening tray" />
        </div>
      </div>
    );
  }

  return (
    <div className="mnp-container mnp-section--page">
      <div className="mnp-section-head">
        <div>
          <h1 className="mnp-display mnp-h1">Recommended films</h1>
          <p className="mnp-label mnp-num">
            {recs
              ? `Active strategy ${recs.strategy}, model v${recs.modelVersion ?? '1.0.0'}`
              : 'Computing recommendations'}
          </p>
        </div>
      </div>

      <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />

      <div className="mnp-well">
        <div className="mnp-form-stack">
          <h2 className="mnp-h3">Genre preferences</h2>
          <p className="mnp-label">
            Select preferred genres to update the fallback recommendation slate immediately.
          </p>
          <div className="mnp-genre-bar" role="group" aria-label="Preferred genres">
            {genres.map((g) => {
              const selected = selectedGenreIds.includes(g.id);
              return (
                <button
                  key={g.id}
                  type="button"
                  disabled={savingPrefs}
                  className={selected ? 'mnp-filter-chip is-selected' : 'mnp-filter-chip'}
                  onClick={() => void toggleGenre(g.id)}
                >
                  {g.name}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <section className="mnp-section">
        {loading ? (
          <Skeleton height={320} />
        ) : !recs || recs.items.length === 0 ? (
          <EmptyState
            title="No recommendations available"
            description="Watch, favorite, or rate a title to initialize content-based ranking."
            actions={<Button label="Browse catalog" variant="primary" onClick={() => navigate('/')} />}
          />
        ) : (
          <div className="mnp-hairline-split">
            <div className="mnp-row-list">
              {recs.items.map((item) => (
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

            <HairlineReelDeck title="Screening tray" />
          </div>
        )}
      </section>
    </div>
  );
}
