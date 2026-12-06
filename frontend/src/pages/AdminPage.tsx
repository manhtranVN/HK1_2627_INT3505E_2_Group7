import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertDialog } from '@astryxdesign/core/AlertDialog';
import { Badge } from '@astryxdesign/core/Badge';
import { Button } from '@astryxdesign/core/Button';
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput';
import { Dialog } from '@astryxdesign/core/Dialog';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { NumberInput } from '@astryxdesign/core/NumberInput';
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl';
import { Selector } from '@astryxdesign/core/Selector';
import { Table, pixel, proportional, type TableColumn } from '@astryxdesign/core/Table';
import { TextArea } from '@astryxdesign/core/TextArea';
import { TextInput } from '@astryxdesign/core/TextInput';
import { ApiProblemError } from '../api/http';
import { mnpApi } from '../api/mnpApi';
import type {
  Genre,
  MovieCreateInput,
  MovieStatus,
  MovieSummary,
  ProblemDetails,
} from '../api/types';
import { ProblemBanner } from '../components/ProblemBanner';
import { useAuth } from '../state/AuthContext';

interface MovieRow extends Record<string, unknown> {
  id: string;
  title: string;
  releaseYear: number;
  durationMinutes: number;
  status: MovieStatus;
  averageRating: number;
}

interface MovieFormState {
  title: string;
  slug: string;
  overview: string;
  releaseYear: number;
  durationMinutes: number;
  posterUrl: string;
  streamUrl: string;
  director: string;
  castText: string;
  genreIds: string[];
  status: MovieStatus;
}

const EMPTY_FORM: MovieFormState = {
  title: '',
  slug: '',
  overview: '',
  releaseYear: 2026,
  durationMinutes: 90,
  posterUrl: 'https://cdn.mnp.local/posters/sample.jpg',
  streamUrl: 'http://localhost:5000/media/sintel-sample.mp4',
  director: '',
  castText: '',
  genreIds: [],
  status: 'published',
};

export function AdminPage() {
  const { user, isHydrating } = useAuth();
  const navigate = useNavigate();

  const [tab, setTab] = useState<'movies' | 'genres'>('movies');
  const [statusFilter, setStatusFilter] = useState<'all' | 'published' | 'hidden'>('all');
  const [movies, setMovies] = useState<MovieSummary[]>([]);
  const [genres, setGenres] = useState<Genre[]>([]);
  const [problem, setProblem] = useState<ProblemDetails | null>(null);

  const [editorOpen, setEditorOpen] = useState(false);
  const [editingMovieId, setEditingMovieId] = useState<string | null>(null);
  const [formState, setFormState] = useState<MovieFormState>(EMPTY_FORM);
  const [savingMovie, setSavingMovie] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<MovieRow | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [newGenreName, setNewGenreName] = useState('');
  const [newGenreSlug, setNewGenreSlug] = useState('');
  const [creatingGenre, setCreatingGenre] = useState(false);

  const loadStudioData = useCallback(async () => {
    setProblem(null);
    try {
      const [movieRes, genreRes] = await Promise.all([
        mnpApi.listMovies({ page: 1, limit: 100, includeHidden: true }),
        mnpApi.listGenres(),
      ]);
      setMovies(movieRes.items);
      setGenres(genreRes.items);
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    }
  }, []);

  useEffect(() => {
    if (user?.role === 'admin') {
      void loadStudioData();
    }
  }, [user, loadStudioData]);

  const filteredRows = useMemo<MovieRow[]>(() => {
    return movies
      .filter((m) => (statusFilter === 'all' ? true : m.status === statusFilter))
      .map((m) => ({
        id: m.id,
        title: m.title,
        releaseYear: m.releaseYear,
        durationMinutes: m.durationMinutes,
        status: m.status,
        averageRating: m.averageRating,
      }));
  }, [movies, statusFilter]);

  const openCreateModal = () => {
    setEditingMovieId(null);
    setFormState({
      ...EMPTY_FORM,
      genreIds: genres[0] ? [genres[0].id] : [],
    });
    setEditorOpen(true);
  };

  const openEditModal = async (movieId: string) => {
    setProblem(null);
    try {
      const detail = await mnpApi.getMovie(movieId);
      setEditingMovieId(detail.id);
      setFormState({
        title: detail.title,
        slug: detail.slug,
        overview: detail.overview,
        releaseYear: detail.releaseYear,
        durationMinutes: detail.durationMinutes,
        posterUrl: detail.posterUrl,
        streamUrl: detail.streamUrl ?? '',
        director: detail.director,
        castText: detail.cast.join(', '),
        genreIds: detail.genres.map((g) => g.id),
        status: detail.status,
      });
      setEditorOpen(true);
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    }
  };

  const handleSaveMovie = async (e: FormEvent) => {
    e.preventDefault();
    setSavingMovie(true);
    setProblem(null);

    const payload: MovieCreateInput = {
      title: formState.title.trim(),
      slug: formState.slug.trim(),
      overview: formState.overview.trim(),
      releaseYear: formState.releaseYear,
      durationMinutes: formState.durationMinutes,
      posterUrl: formState.posterUrl.trim(),
      streamUrl: formState.streamUrl.trim() || undefined,
      director: formState.director.trim(),
      cast: formState.castText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      genreIds: formState.genreIds,
      status: formState.status,
    };

    try {
      if (editingMovieId) {
        await mnpApi.updateMovie(editingMovieId, payload);
      } else {
        await mnpApi.createMovie(payload);
      }
      setEditorOpen(false);
      await loadStudioData();
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setSavingMovie(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setProblem(null);
    try {
      await mnpApi.deleteMovie(deleteTarget.id);
      setDeleteTarget(null);
      await loadStudioData();
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setDeleting(false);
    }
  };

  const handleCreateGenre = async (e: FormEvent) => {
    e.preventDefault();
    setCreatingGenre(true);
    setProblem(null);
    try {
      await mnpApi.createGenre({ name: newGenreName.trim(), slug: newGenreSlug.trim() });
      setNewGenreName('');
      setNewGenreSlug('');
      await loadStudioData();
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    } finally {
      setCreatingGenre(false);
    }
  };

  const handleRestoreMovie = useCallback(async (movieId: string) => {
    setProblem(null);
    try {
      await mnpApi.updateMovie(movieId, { status: 'published' });
      await loadStudioData();
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    }
  }, [loadStudioData]);

  const handleTestForbidden = async () => {
    setProblem(null);
    if (!user || user.role === 'admin') return;
    try {
      await mnpApi.createGenre({ name: 'RBAC Probe', slug: 'rbac-probe' });
    } catch (err: unknown) {
      if (err instanceof ApiProblemError) setProblem(err.problem);
    }
  };

  const columns = useMemo<TableColumn<MovieRow>[]>(
    () => [
      {
        key: 'title',
        header: 'Title',
        width: proportional(2, { minWidth: 160 }),
        renderCell: (row) => (
          <Button
            label={row.title}
            variant="ghost"
            size="sm"
            onClick={() => navigate(`/movies/${row.id}`)}
          />
        ),
      },
      {
        key: 'releaseYear',
        header: 'Release',
        width: pixel(96),
        align: 'end',
      },
      {
        key: 'durationMinutes',
        header: 'Runtime',
        width: pixel(96),
        align: 'end',
        renderCell: (row) => <span className="mnp-num">{row.durationMinutes} min</span>,
      },
      {
        key: 'status',
        header: 'Status',
        width: pixel(116),
        renderCell: (row) => (
          <Badge
            label={row.status === 'published' ? 'Published' : 'Hidden'}
            variant={row.status === 'published' ? 'success' : 'neutral'}
          />
        ),
      },
      {
        key: 'averageRating',
        header: 'Rating',
        width: pixel(88),
        align: 'end',
        renderCell: (row) => <span className="mnp-num">{row.averageRating.toFixed(1)}</span>,
      },
      {
        key: 'actions',
        header: 'Actions',
        width: pixel(240),
        align: 'end',
        renderCell: (row) => (
          <div className="mnp-hero-actions">
            <Button
              label="Edit"
              variant="secondary"
              size="sm"
              onClick={() => void openEditModal(row.id)}
            />
            {row.status === 'hidden' ? (
              <Button
                label="Restore"
                variant="secondary"
                size="sm"
                onClick={() => void handleRestoreMovie(row.id)}
              />
            ) : (
              <Button
                label="Delete"
                variant="destructive"
                size="sm"
                onClick={() => setDeleteTarget(row)}
              />
            )}
          </div>
        ),
      },
    ],
    [navigate, handleRestoreMovie],
  );

  if (!isHydrating && user?.role !== 'admin') {
    return (
      <div className="mnp-container mnp-section--page">
        <div className="mnp-form-stack">
          <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />
          <EmptyState
            title="Administrator access required"
            description="Sign in with an administrator account to create or modify catalog records."
            actions={
              <div className="mnp-hero-actions">
                <Button label="Go to sign in" variant="primary" onClick={() => navigate('/auth')} />
                {user && (
                  <Button
                    label="Test admin API (403)"
                    variant="secondary"
                    onClick={() => void handleTestForbidden()}
                  />
                )}
              </div>
            }
          />
        </div>
      </div>
    );
  }

  return (
    <div className="mnp-container mnp-section--page">
      <div className="mnp-section-head">
        <div>
          <h1 className="mnp-display mnp-h1">Catalog studio</h1>
          <p className="mnp-label mnp-num">
            {movies.length} total films, {genres.length} genres
          </p>
        </div>

        <div className="mnp-hero-actions">
          <SegmentedControl
            label="Studio section"
            value={tab}
            onChange={(val) => setTab(val as 'movies' | 'genres')}
          >
            <SegmentedControlItem value="movies" label="Movies" />
            <SegmentedControlItem value="genres" label="Genres" />
          </SegmentedControl>
          {tab === 'movies' && (
            <Button label="Add film" variant="primary" onClick={openCreateModal} />
          )}
        </div>
      </div>

      <ProblemBanner problem={problem} onDismiss={() => setProblem(null)} />

      {tab === 'movies' ? (
        <div className="mnp-form-stack">
          <div className="mnp-hero-actions">
            <SegmentedControl
              label="Status filter"
              size="sm"
              value={statusFilter}
              onChange={(val) => setStatusFilter(val as 'all' | 'published' | 'hidden')}
            >
              <SegmentedControlItem value="all" label="All" />
              <SegmentedControlItem value="published" label="Published" />
              <SegmentedControlItem value="hidden" label="Hidden" />
            </SegmentedControl>
          </div>

          <Table
            data={filteredRows}
            columns={columns}
            idKey="id"
            density="balanced"
            dividers="rows"
            hasHover
            emptyState={<EmptyState title="No films in this view" isCompact />}
          />
        </div>
      ) : (
        <div className="mnp-hairline-split">
          <div className="mnp-well">
            <form className="mnp-form-stack" onSubmit={(e) => void handleCreateGenre(e)}>
              <h2 className="mnp-h3">Add genre</h2>
              <TextInput
                label="Genre name"
                value={newGenreName}
                onChange={(val) => setNewGenreName(val)}
                isRequired
                placeholder="Tài liệu"
              />
              <TextInput
                label="Slug"
                value={newGenreSlug}
                onChange={(val) => setNewGenreSlug(val)}
                isRequired
                placeholder="documentary"
              />
              <Button type="submit" label="Create genre" variant="primary" isLoading={creatingGenre} />
            </form>
          </div>

          <div className="mnp-row-list">
            {genres.map((g) => (
              <div key={g.id} className="mnp-row-item">
                <div className="mnp-film-title">{g.name}</div>
                <div className="mnp-label">{g.slug}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <Dialog
        isOpen={editorOpen}
        onOpenChange={setEditorOpen}
        width={640}
        purpose="form"
        padding={5}
      >
        <form className="mnp-form-stack" onSubmit={(e) => void handleSaveMovie(e)}>
          <h2 className="mnp-h3">{editingMovieId ? 'Edit film' : 'Create film'}</h2>

          <div className="mnp-two-col">
            <TextInput
              label="Title"
              value={formState.title}
              onChange={(val) => setFormState((prev) => ({ ...prev, title: val }))}
              isRequired
            />
            <TextInput
              label="Slug"
              value={formState.slug}
              onChange={(val) => setFormState((prev) => ({ ...prev, slug: val }))}
              isRequired
            />
          </div>

          <TextArea
            label="Overview"
            value={formState.overview}
            onChange={(val) => setFormState((prev) => ({ ...prev, overview: val }))}
            rows={3}
            isRequired
          />

          <div className="mnp-two-col">
            <NumberInput
              label="Release year"
              value={formState.releaseYear}
              min={1900}
              max={2100}
              isIntegerOnly
              onChange={(val) => setFormState((prev) => ({ ...prev, releaseYear: val }))}
              isRequired
            />
            <NumberInput
              label="Duration minutes"
              value={formState.durationMinutes}
              min={1}
              max={600}
              isIntegerOnly
              onChange={(val) => setFormState((prev) => ({ ...prev, durationMinutes: val }))}
              isRequired
            />
          </div>

          <div className="mnp-two-col">
            <TextInput
              label="Director"
              value={formState.director}
              onChange={(val) => setFormState((prev) => ({ ...prev, director: val }))}
              isRequired
            />
            <Selector
              label="Status"
              options={[
                { value: 'published', label: 'Published' },
                { value: 'hidden', label: 'Hidden' },
              ]}
              value={formState.status}
              onChange={(val) =>
                setFormState((prev) => ({ ...prev, status: (val as MovieStatus) || 'published' }))
              }
            />
          </div>

          <TextInput
            label="Cast (comma separated)"
            value={formState.castText}
            onChange={(val) => setFormState((prev) => ({ ...prev, castText: val }))}
            isRequired
          />

          <TextInput
            label="Poster URL"
            type="url"
            value={formState.posterUrl}
            onChange={(val) => setFormState((prev) => ({ ...prev, posterUrl: val }))}
            isRequired
          />

          <TextInput
            label="Stream URL"
            type="url"
            value={formState.streamUrl}
            onChange={(val) => setFormState((prev) => ({ ...prev, streamUrl: val }))}
            isOptional
          />

          <div className="mnp-form-stack">
            <span className="mnp-label">Genres</span>
            <div className="mnp-two-col">
              {genres.map((g) => (
                <CheckboxInput
                  key={g.id}
                  label={g.name}
                  value={formState.genreIds.includes(g.id)}
                  onChange={(checked) => {
                    setFormState((prev) => ({
                      ...prev,
                      genreIds: checked
                        ? [...prev.genreIds, g.id]
                        : prev.genreIds.filter((id) => id !== g.id),
                    }));
                  }}
                />
              ))}
            </div>
          </div>

          <div className="mnp-hero-actions">
            <Button type="submit" label="Save film" variant="primary" isLoading={savingMovie} />
            <Button
              label="Cancel"
              variant="secondary"
              onClick={() => setEditorOpen(false)}
            />
          </div>
        </form>
      </Dialog>

      <AlertDialog
        isOpen={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title="Delete film record"
        description={
          deleteTarget
            ? `Permanently delete ${deleteTarget.title} from the catalog.`
            : 'Permanently delete this film.'
        }
        actionLabel="Delete"
        actionVariant="destructive"
        isActionLoading={deleting}
        onAction={() => void handleConfirmDelete()}
      />
    </div>
  );
}
