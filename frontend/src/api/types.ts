export type UserRole = 'user' | 'admin';

export type MovieStatus = 'published' | 'hidden';

export type RecommendationStrategy =
  | 'content_based'
  | 'genre_fallback'
  | 'popular_fallback';

export interface User {
  id: string;
  email: string;
  displayName: string;
  role: UserRole;
  createdAt: string;
}

export interface AuthTokenResponse {
  accessToken: string;
  tokenType: 'Bearer';
  expiresIn: number;
  user: User;
}

export interface Genre {
  id: string;
  name: string;
  slug: string;
}

export interface GenreListResponse {
  items: Genre[];
  total: number;
}

export interface MovieSummary {
  id: string;
  title: string;
  slug: string;
  releaseYear: number;
  durationMinutes: number;
  posterUrl: string;
  genres: Genre[];
  averageRating: number;
  ratingCount: number;
  hasVideo: boolean;
  status: MovieStatus;
}

export interface MovieDetail extends MovieSummary {
  overview: string;
  director: string;
  cast: string[];
  streamUrl?: string;
  tmdbId?: number;
  createdAt: string;
  updatedAt: string;
}

export interface PageMeta {
  page: number;
  limit: number;
  totalItems: number;
  totalPages: number;
  hasNext: boolean;
  hasPrev: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  meta: PageMeta;
}

export interface FavoriteItem {
  movieId: string;
  movie: MovieSummary;
  createdAt: string;
}

export interface RatingItem {
  movieId: string;
  score: number;
  updatedAt: string;
}

export interface WatchProgressItem {
  movieId: string;
  positionSeconds: number;
  completed: boolean;
  updatedAt: string;
}

export interface ContinueWatchingItem extends WatchProgressItem {
  movie: MovieSummary;
}

export interface GenrePreferences {
  genreIds: string[];
  genres: Genre[];
}

export interface RecommendationItem {
  movie: MovieSummary;
  score: number;
  reason: string;
}

export interface RecommendationResponse {
  items: RecommendationItem[];
  strategy: RecommendationStrategy;
  modelVersion: string | null;
  generatedAt: string;
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  timestamp: string;
  database: string;
}

export interface ValidationFieldError {
  field: string;
  message: string;
}

export interface ProblemDetails {
  type?: string;
  title: string;
  status: number;
  detail: string;
  instance?: string;
  traceId?: string;
  errorCode?: string;
  errors?: ValidationFieldError[];
}

export interface MediaRangeProbe {
  status: number;
  contentRange: string | null;
  contentLength: string | null;
  acceptRanges: string | null;
}

export interface MovieListParams {
  page?: number;
  limit?: number;
  q?: string;
  genre?: string;
  year?: number;
  sortBy?: 'createdAt' | 'releaseYear' | 'averageRating' | 'title' | 'popularity';
  sortOrder?: 'asc' | 'desc';
  includeHidden?: boolean;
}

export interface MovieCreateInput {
  title: string;
  slug: string;
  overview: string;
  releaseYear: number;
  durationMinutes: number;
  posterUrl: string;
  streamUrl?: string;
  director: string;
  cast: string[];
  genreIds: string[];
  tmdbId?: number;
  status?: MovieStatus;
}

export type MovieUpdateInput = Partial<MovieCreateInput>;

export type EndingTone = 'happy' | 'twist' | 'tragic' | 'open';

export interface MovieAiPlotAct {
  act: string;
  detail: string;
}

export interface MovieAiCharacter {
  name: string;
  role: string;
  arc: string;
}

export interface MovieAiStory {
  movieId: string;
  movieTitle: string;
  summary: string;
  plot: MovieAiPlotAct[];
  characters: MovieAiCharacter[];
  provider: string;
  generatedAt: string;
}

export interface MovieAiEndingScene {
  sceneNumber: number;
  heading: string;
  camera: string;
  action: string;
  dialogue: string;
  imageUrl?: string | null;
}

export interface MovieAiEnding {
  movieId: string;
  movieTitle: string;
  tone: EndingTone;
  toneLabel: string;
  variation: number;
  customPrompt: string | null;
  alternateTitle: string;
  endingText: string;
  epilogueBeat: string;
  storyboardUrl?: string | null;
  videoUrl?: string | null;
  videoSource?: string | null;
  scenes: MovieAiEndingScene[];
  flowPrompt: string;
  provider: string;
  generatedAt: string;
}
