import { apiRequest, apiRequestWithStatus, resolveMediaUrl } from './http';
import type {
  AuthTokenResponse,
  ContinueWatchingItem,
  EndingTone,
  FavoriteItem,
  Genre,
  GenreListResponse,
  GenrePreferences,
  HealthStatus,
  MediaRangeProbe,
  MovieAiEnding,
  MovieAiStory,
  MovieCreateInput,
  MovieDetail,
  MovieListParams,
  MovieSummary,
  MovieUpdateInput,
  PaginatedResponse,
  RatingItem,
  RecommendationResponse,
  User,
  WatchProgressItem,
} from './types';

export const mnpApi = {
  // 1. System
  getHealth(signal?: AbortSignal): Promise<HealthStatus> {
    return apiRequest<HealthStatus>('/health', { signal });
  },

  // 2-4. Auth
  register(payload: { email: string; password: string; displayName: string }): Promise<AuthTokenResponse> {
    return apiRequest<AuthTokenResponse>('/auth/register', { method: 'POST', body: payload });
  },

  login(payload: { email: string; password: string }): Promise<AuthTokenResponse> {
    return apiRequest<AuthTokenResponse>('/auth/login', { method: 'POST', body: payload });
  },

  getMe(token?: string | null, signal?: AbortSignal): Promise<User> {
    return apiRequest<User>('/auth/me', { token, signal });
  },

  // 5-10. Movies & Recommendations (similar)
  listMovies(params: MovieListParams = {}, signal?: AbortSignal): Promise<PaginatedResponse<MovieSummary>> {
    return apiRequest<PaginatedResponse<MovieSummary>>('/movies', {
      query: {
        page: params.page,
        limit: params.limit,
        q: params.q,
        genre: params.genre,
        year: params.year,
        sortBy: params.sortBy,
        sortOrder: params.sortOrder,
        includeHidden: params.includeHidden ? 'true' : undefined,
      },
      token: params.includeHidden ? undefined : null,
      signal,
    });
  },

  getMovie(movieId: string, signal?: AbortSignal): Promise<MovieDetail> {
    return apiRequest<MovieDetail>(`/movies/${encodeURIComponent(movieId)}`, { signal });
  },

  createMovie(payload: MovieCreateInput): Promise<MovieDetail> {
    return apiRequest<MovieDetail>('/movies', { method: 'POST', body: payload });
  },

  updateMovie(movieId: string, payload: MovieUpdateInput): Promise<MovieDetail> {
    return apiRequest<MovieDetail>(`/movies/${encodeURIComponent(movieId)}`, {
      method: 'PATCH',
      body: payload,
    });
  },

  deleteMovie(movieId: string): Promise<void> {
    return apiRequest<void>(`/movies/${encodeURIComponent(movieId)}`, { method: 'DELETE' });
  },

  getSimilarMovies(movieId: string, limit = 8, signal?: AbortSignal): Promise<RecommendationResponse> {
    return apiRequest<RecommendationResponse>(`/movies/${encodeURIComponent(movieId)}/similar`, {
      query: { limit },
      token: null,
      signal,
    });
  },

  // 11-12. Genres
  listGenres(signal?: AbortSignal): Promise<GenreListResponse> {
    return apiRequest<GenreListResponse>('/genres', { token: null, signal });
  },

  createGenre(payload: { name: string; slug: string }): Promise<Genre> {
    return apiRequest<Genre>('/genres', { method: 'POST', body: payload });
  },

  // 13-20. Personalization (/me/*)
  listFavorites(page = 1, limit = 20, signal?: AbortSignal): Promise<PaginatedResponse<FavoriteItem>> {
    return apiRequest<PaginatedResponse<FavoriteItem>>('/me/favorites', {
      query: { page, limit },
      signal,
    });
  },

  addFavorite(movieId: string): Promise<FavoriteItem> {
    return apiRequest<FavoriteItem>(`/me/favorites/${encodeURIComponent(movieId)}`, { method: 'PUT' });
  },

  addFavoriteWithStatus(movieId: string): Promise<{ data: FavoriteItem; status: number }> {
    return apiRequestWithStatus<FavoriteItem>(`/me/favorites/${encodeURIComponent(movieId)}`, {
      method: 'PUT',
    });
  },

  removeFavorite(movieId: string): Promise<void> {
    return apiRequest<void>(`/me/favorites/${encodeURIComponent(movieId)}`, { method: 'DELETE' });
  },

  rateMovie(movieId: string, score: number): Promise<RatingItem> {
    return apiRequest<RatingItem>(`/me/ratings/${encodeURIComponent(movieId)}`, {
      method: 'PUT',
      body: { score },
    });
  },

  listWatchProgress(page = 1, limit = 20, signal?: AbortSignal): Promise<PaginatedResponse<ContinueWatchingItem>> {
    return apiRequest<PaginatedResponse<ContinueWatchingItem>>('/me/watch-progress', {
      query: { page, limit },
      signal,
    });
  },

  saveWatchProgress(movieId: string, positionSeconds: number, completed: boolean): Promise<WatchProgressItem> {
    return apiRequest<WatchProgressItem>(`/me/watch-progress/${encodeURIComponent(movieId)}`, {
      method: 'PUT',
      body: { positionSeconds: Math.max(0, Math.floor(positionSeconds)), completed },
    });
  },

  getGenrePreferences(signal?: AbortSignal): Promise<GenrePreferences> {
    return apiRequest<GenrePreferences>('/me/preferences/genres', { signal });
  },

  updateGenrePreferences(genreIds: string[]): Promise<GenrePreferences> {
    return apiRequest<GenrePreferences>('/me/preferences/genres', {
      method: 'PUT',
      body: { genreIds },
    });
  },

  // 21. Personalized AI Recommendations & AI Story Studio
  getRecommendations(limit = 10, signal?: AbortSignal): Promise<RecommendationResponse> {
    return apiRequest<RecommendationResponse>('/me/recommendations', {
      query: { limit },
      signal,
    });
  },

  getMovieAiStory(movieId: string, signal?: AbortSignal): Promise<MovieAiStory> {
    return apiRequest<MovieAiStory>(`/movies/${encodeURIComponent(movieId)}/ai-story`, {
      signal,
    });
  },

  generateMovieAiEnding(
    movieId: string,
    payload: { tone: EndingTone; customPrompt?: string; variation?: number },
  ): Promise<MovieAiEnding> {
    return apiRequest<MovieAiEnding>(`/movies/${encodeURIComponent(movieId)}/ai-ending`, {
      method: 'POST',
      body: payload,
    });
  },

  // Video HTTP 206 Partial Content verification
  async probeMediaRange(streamUrl: string): Promise<MediaRangeProbe> {
    const resolved = resolveMediaUrl(streamUrl);
    const res = await fetch(resolved, {
      method: 'GET',
      headers: { Range: 'bytes=0-1023' },
    });
    return {
      status: res.status,
      contentRange: res.headers.get('Content-Range'),
      contentLength: res.headers.get('Content-Length'),
      acceptRanges: res.headers.get('Accept-Ranges'),
    };
  },
};
