import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button } from '@astryxdesign/core/Button';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Kbd } from '@astryxdesign/core/Kbd';
import { NumberInput } from '@astryxdesign/core/NumberInput';
import { Pagination } from '@astryxdesign/core/Pagination';
import { Selector } from '@astryxdesign/core/Selector';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Search } from 'lucide-react';
import { ApiProblemError } from '../api/http';
import { mnpApi } from '../api/mnpApi';
import type {
  ContinueWatchingItem,
  Genre,
  HealthStatus,
  MovieSummary,
  PageMeta,
  ProblemDetails,
} from '../api/types';
import { FilmFrame } from '../components/FilmFrame';
import { FilmRowCard } from '../components/FilmRowCard';
import { HairlineReelDeck } from '../components/HairlineReelDeck';
import { ProblemBanner } from '../components/ProblemBanner';
import { useAuth } from '../state/AuthContext';

type SortOption = 'createdAt' | 'releaseYear' | 'averageRating' | 'title';
type SortOrderOption = 'desc' | 'asc';

export function CatalogPage({ health }: { health: HealthStatus | null }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const queryText = searchParams.get('q') ?? '';
  const genreSlug = searchParams.get('genre') ?? '';
  const yearParam = searchParams.get('year');
  const filterYear = yearParam ? Number(yearParam) : null;
  const sortBy = (searchParams.get('sort') as SortOption | null) ?? 'createdAt';
  const sortOrder = (searchParams.get('order') as SortOrderOption | null) ?? (sortBy === 'title' ? 'asc' : 'desc');
  const page = Math.max(1, Number(searchParams.get('page') ?? '1') || 1);

  const [draftQuery, setDraftQuery] = useState(queryText);
  const [draftYear, setDraftYear] = useState<number | null>(filterYear);
  const [featuredPool, setFeaturedPool] = useState<MovieSummary[]>([]);
  const [continueItems, setContinueItems] = useState<ContinueWatchingItem[]>([]);
  const [selectedHeroIdx, setSelectedHeroIdx] = useState(0);
  const [movies, setMovies] = useState<MovieSummary[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [genres, setGenres] = useState<Genre[]>([]);
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [problem, setProblem] = useState<ProblemDetails | null>(null);

  const searchContainerRef = useRef<HTMLDivElement | null>(null);
  const catalogSectionRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    setDraftQuery(queryText);
    setDraftYear(filterYear);
  }, [queryText, filterYear]);

  useEffect(() => {
    if (!user) {
      setContinueItems([]);
      return;
    }
    const controller = new AbortController();
    mnpApi
      .listWatchProgress(1, 4, controller.signal)
      .then((res) => setContinueItems(res.items))
      .catch(() => setContinueItems([]));
    return () => controller.abort();
  }, [user]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (
        e.key === '/' &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.altKey &&
        document.activeElement?.tagName !== 'INPUT' &&
        document.activeElement?.tagName !== 'TEXTAREA'
      ) {
        e.preventDefault();
        const input = searchContainerRef.current?.querySelector('input');
        input?.focus();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      mnpApi.listGenres(controller.signal),
      mnpApi.listMovies({ page: 1, limit: 4, sortBy: 'averageRating', sortOrder: 'desc' }, controller.signal),
    ])
      .then(([genreRes, heroRes]) => {
        setGenres(genreRes.items);
        setFeaturedPool(heroRes.items);
      })
      .catch(() => {
        // Catalog request handles visible error reporting.
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingCatalog(true);
    setProblem(null);

    mnpApi
      .listMovies(
        {
          page,
          limit: 8,
          q: queryText || undefined,
          genre: genreSlug || undefined,
          year: filterYear ?? undefined,
          sortBy,
          sortOrder,
        },
        controller.signal,
      )
      .then((res) => {
        setMovies(res.items);
        setMeta(res.meta);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        if (err instanceof ApiProblemError) {
          setProblem(err.problem);
        } else {
          setProblem({
            title: 'Catalog unavailable',
            status: 500,
            detail: 'Could not reach the backend API.',
          });
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingCatalog(false);
        }
      });

    return () => controller.abort();
  }, [page, queryText, genreSlug, filterYear, sortBy, sortOrder]);

  const updateQueryParams = (patch: {
    q?: string;
    genre?: string;
    year?: number | null;
    sort?: SortOption;
    order?: SortOrderOption;
    page?: number;
  }) => {
    const next = new URLSearchParams(searchParams);
    if (patch.q !== undefined) {
      if (patch.q.trim()) next.set('q', patch.q.trim());
      else next.delete('q');
    }
    if (patch.genre !== undefined) {
      if (patch.genre) next.set('genre', patch.genre);
      else next.delete('genre');
    }
    if (patch.year !== undefined) {
      if (patch.year !== null && Number.isFinite(patch.year)) next.set('year', String(patch.year));
      else next.delete('year');
    }
    if (patch.sort !== undefined) {
      if (patch.sort !== 'createdAt') next.set('sort', patch.sort);
      else next.delete('sort');
    }
    if (patch.order !== undefined) {
      if (patch.order !== 'desc') next.set('order', patch.order);
      else next.delete('order');
    }
    if (patch.page !== undefined) {
      if (patch.page > 1) next.set('page', String(patch.page));
      else next.delete('page');
    }
    setSearchParams(next);
  };

  const activeFeatured = featuredPool[selectedHeroIdx] ?? movies[0] ?? null;

  const sortOptions = useMemo(
    () => [
      { value: 'createdAt', label: 'Recently added' },
      { value: 'averageRating', label: 'Highest rated' },
      { value: 'releaseYear', label: 'Release year' },
      { value: 'title', label: 'Title' },
    ],
    [],
  );

  const orderOptions = useMemo(
    () => [
      { value: 'desc', label: 'Descending' },
      { value: 'asc', label: 'Ascending' },
    ],
    [],
  );

  return (
    <div>
      <section className="mnp-hero mnp-settle">
        <div className="mnp-container mnp-hero-grid">
          <div className="mnp-hero-copy">
            <h1 className="mnp-display mnp-h1">Cinema catalog and direct playback</h1>
            <p className="mnp-lead">
              Browse curated releases, inspect byte range streams, and explore content recommendations.
            </p>
            <div className="mnp-hero-actions">
              <Button
                label="Watch featured"
                variant="primary"
                size="lg"
                isDisabled={!activeFeatured}
                onClick={() => activeFeatured && navigate(`/movies/${activeFeatured.id}`)}
              />
              <Button
                label="Browse catalog"
                variant="secondary"
                size="lg"
                onClick={() => catalogSectionRef.current?.scrollIntoView({ behavior: 'smooth' })}
              />
            </div>
          </div>

          <div className="mnp-hero-stage">
            <div className="mnp-well mnp-well-raised">
              {featuredPool.length > 0 && (
                <div className="mnp-deck-tabs" role="tablist" aria-label="Featured screening queue">
                  {featuredPool.map((item, idx) => (
                    <button
                      key={item.id}
                      type="button"
                      role="tab"
                      aria-selected={idx === selectedHeroIdx}
                      className={idx === selectedHeroIdx ? 'mnp-deck-tab is-active' : 'mnp-deck-tab'}
                      onClick={() => setSelectedHeroIdx(idx)}
                    >
                      {item.title}
                    </button>
                  ))}
                </div>
              )}

              {activeFeatured ? (
                <div className="mnp-deck-grid">
                  <FilmFrame
                    title={activeFeatured.title}
                    posterUrl={activeFeatured.posterUrl}
                    releaseYear={activeFeatured.releaseYear}
                    durationMinutes={activeFeatured.durationMinutes}
                    priority
                  />
                  <div>
                    <dl className="mnp-spec-list">
                      <div className="mnp-spec-row">
                        <dt className="mnp-spec-dt">Release</dt>
                        <dd className="mnp-spec-dd">{activeFeatured.releaseYear}</dd>
                      </div>
                      <div className="mnp-spec-row">
                        <dt className="mnp-spec-dt">Runtime</dt>
                        <dd className="mnp-spec-dd">{activeFeatured.durationMinutes} min</dd>
                      </div>
                      <div className="mnp-spec-row">
                        <dt className="mnp-spec-dt">Rating</dt>
                        <dd className="mnp-spec-dd">
                          {activeFeatured.averageRating.toFixed(1)} ({activeFeatured.ratingCount})
                        </dd>
                      </div>
                      <div className="mnp-spec-row">
                        <dt className="mnp-spec-dt">Video source</dt>
                        <dd className="mnp-spec-dd">
                          {activeFeatured.hasVideo ? 'HTTP 206 MP4' : 'Metadata only'}
                        </dd>
                      </div>
                    </dl>
                    <div className="mnp-meter" aria-hidden="true">
                      <span
                        className="mnp-meter-fill"
                        style={{
                          width: `${Math.max(15, Math.min(100, activeFeatured.averageRating * 20))}%`,
                        }}
                      />
                    </div>
                  </div>
                </div>
              ) : (
                <Skeleton height={220} />
              )}
            </div>
          </div>
        </div>
      </section>

      <section className="mnp-section" ref={catalogSectionRef} id="catalog">
        <div className="mnp-container">
          {continueItems.length > 0 && (
            <div className="mnp-continue-strip">
              <div className="mnp-section-head">
                <div>
                  <h2 className="mnp-h3">Continue watching</h2>
                  <p className="mnp-label mnp-num">
                    {continueItems.length} playback checkpoints in your history
                  </p>
                </div>
                <Button label="Open library" variant="secondary" size="sm" onClick={() => navigate('/library')} />
              </div>
              <div className="mnp-continue-grid">
                {continueItems.map((entry) => {
                  const totalSec = Math.max(60, entry.movie.durationMinutes * 60);
                  const pct = entry.completed
                    ? 100
                    : Math.min(100, Math.round((entry.positionSeconds / totalSec) * 100));
                  return (
                    <div key={entry.movieId} className="mnp-well">
                      <div className="mnp-film-title">{entry.movie.title}</div>
                      <div className="mnp-label mnp-num">
                        {entry.completed ? 'Completed' : `${entry.positionSeconds}s / ${totalSec}s`}
                      </div>
                      <div className="mnp-meter" aria-hidden="true">
                        <span className="mnp-meter-fill" style={{ width: `${Math.max(4, pct)}%` }} />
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
            </div>
          )}

          <div className="mnp-section-head">
            <div>
              <h2 className="mnp-display mnp-h2">Published catalog</h2>
              <p className="mnp-label mnp-num">
                {meta ? `${meta.totalItems} matching films` : 'Loading catalog'}
              </p>
            </div>
            <Kbd keys="/" />
          </div>

          <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />

          <div className="mnp-toolbar" ref={searchContainerRef}>
            <TextInput
              label="Search titles"
              placeholder="Search"
              value={draftQuery}
              hasClear
              startIcon={<Search size={16} strokeWidth={1.5} />}
              onChange={(val) => setDraftQuery(val)}
              onEnter={() => updateQueryParams({ q: draftQuery, year: draftYear, page: 1 })}
            />

            <NumberInput
              label="Release year"
              placeholder="2010"
              value={draftYear}
              min={1900}
              max={2100}
              isIntegerOnly
              hasClear
              formatValue={(val) => String(val)}
              onChange={(val) => setDraftYear(val === null || Number.isNaN(val) ? null : val)}
              onEnter={() => updateQueryParams({ q: draftQuery, year: draftYear, page: 1 })}
            />

            <Selector
              label="Sort field"
              options={sortOptions}
              value={sortBy}
              onChange={(val) => updateQueryParams({ sort: (val as SortOption) || 'createdAt', page: 1 })}
            />

            <Selector
              label="Order"
              options={orderOptions}
              value={sortOrder}
              onChange={(val) => updateQueryParams({ order: (val as SortOrderOption) || 'desc', page: 1 })}
            />

            <div className="mnp-hero-actions">
              <Button
                label="Apply filter"
                variant="primary"
                onClick={() => updateQueryParams({ q: draftQuery, year: draftYear, page: 1 })}
              />
              {(queryText || genreSlug || filterYear !== null) && (
                <Button
                  label="Reset"
                  variant="secondary"
                  onClick={() => {
                    setDraftQuery('');
                    setDraftYear(null);
                    updateQueryParams({ q: '', genre: '', year: null, sort: 'createdAt', order: 'desc', page: 1 });
                  }}
                />
              )}
            </div>
          </div>

          <div className="mnp-genre-bar" role="group" aria-label="Genre filter">
            <button
              type="button"
              className={!genreSlug ? 'mnp-filter-chip is-selected' : 'mnp-filter-chip'}
              onClick={() => updateQueryParams({ genre: '', page: 1 })}
            >
              All genres
            </button>
            {genres.map((g) => (
              <button
                key={g.id}
                type="button"
                className={genreSlug === g.slug ? 'mnp-filter-chip is-selected' : 'mnp-filter-chip'}
                onClick={() => updateQueryParams({ genre: genreSlug === g.slug ? '' : g.slug, page: 1 })}
              >
                {g.name}
              </button>
            ))}
          </div>

          {loadingCatalog ? (
            <div className="mnp-catalog-grid">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} height={320} />
              ))}
            </div>
          ) : movies.length === 0 ? (
            <EmptyState
              title="No matching films"
              description="Try clearing the search query or selecting another genre."
              actions={
                <Button
                  label="Show all films"
                  variant="primary"
                  onClick={() => {
                    setDraftQuery('');
                    updateQueryParams({ q: '', genre: '', page: 1 });
                  }}
                />
              }
            />
          ) : (
            <div className="mnp-catalog-grid">
              {movies.map((movie) => (
                <FilmRowCard key={movie.id} movie={movie} />
              ))}
            </div>
          )}

          {meta && meta.totalPages > 1 && (
            <div className="mnp-pagination-bar">
              <span className="mnp-label mnp-num">
                Page {meta.page} of {meta.totalPages}
              </span>
              <Pagination
                page={meta.page}
                totalPages={meta.totalPages}
                onChange={(nextPage) => updateQueryParams({ page: nextPage })}
              />
            </div>
          )}
        </div>
      </section>

      <section className="mnp-section mnp-section--band">
        <div className="mnp-container mnp-hairline-split">
          <div className="mnp-form-stack">
            <h2 className="mnp-display mnp-h2">Screening archive and range delivery</h2>
            <p className="mnp-lead">
              Every playable film validates byte range seeking directly against Flask media storage while TF-IDF computes title similarity on demand.
            </p>
            <dl className="mnp-spec-list">
              <div className="mnp-spec-row">
                <dt className="mnp-spec-dt">Catalog index</dt>
                <dd className="mnp-spec-dd">{meta ? `${meta.totalItems} films` : 'Pending'}</dd>
              </div>
              <div className="mnp-spec-row">
                <dt className="mnp-spec-dt">Active genres</dt>
                <dd className="mnp-spec-dd">{genres.length}</dd>
              </div>
              <div className="mnp-spec-row">
                <dt className="mnp-spec-dt">API service</dt>
                <dd className="mnp-spec-dd">
                  {health ? `${health.status} (${health.database})` : 'Connecting'}
                </dd>
              </div>
            </dl>
            <div className="mnp-hero-actions">
              <Button
                label="Open recommendations"
                variant="secondary"
                onClick={() => navigate('/recommendations')}
              />
            </div>
          </div>

          <HairlineReelDeck title="Screening tray" />
        </div>
      </section>
    </div>
  );
}
