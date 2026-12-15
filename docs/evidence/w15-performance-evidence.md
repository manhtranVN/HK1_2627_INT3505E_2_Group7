# Bằng chứng Đánh giá Hiệu năng & Tối ưu Bottleneck AI (Tuần 15)

**Dự án:** MNP — Movie Navigator Promax · **Môn:** INT3505E (Nhóm 7)  
**Nhánh triển khai:** `feat/w15-perf-test-report` (tách từ `origin/main@cd66f22`)  
**Phụ trách Hiệu năng & QA:** Nguyên · **Ngày thực đo:** 15/12/2026  
**Công cụ đo tái hiện được:** [`tests/perf/load_test.py`](../../tests/perf/load_test.py) *(100% thư viện chuẩn Python — không cần cài thêm công cụ ngoài)*

---

## 1. Mục tiêu & Điều kiện Thực nghiệm

Mục tiêu của đợt kiểm thử tải Tuần 15 là đo đạc định lượng hành vi của hệ thống **MNP API** dưới tải đồng thời nhiều mức (`1`, `10`, `25`, `50` Virtual Users — VUs), phát hiện nút thắt cổ chai (bottleneck) thực tế trên mô-đun gợi ý AI TF-IDF, triển khai tối ưu **In-Memory Versioned TF-IDF Cache** có cơ chế tự làm mới (auto-invalidation), và đối chiếu trực tiếp **Before vs After** trên cùng một kịch bản tải tái hiện được.

### 1.1. Môi trường phần cứng & phần mềm thực đo

| Tham số | Giá trị thực đo |
| :--- | :--- |
| **CPU / RAM máy đo** | AMD Ryzen 7 H 260 (8 nhân / 16 luồng logic), RAM 31.3 GB (`Windows 11 10.0.26300`) |
| **Runtime Python** | Python `3.14.5`, Flask `3.1.3`, SQLAlchemy `2.1.9`, scikit-learn `1.9.1`, NumPy `2.5.5` |
| **Máy chủ ứng dụng & CSDL** | Flask multi-threaded HTTP/1.1 (`backend/run.py`, `127.0.0.1:5000`) chạy trên schema đã migrate qua Alembic (`alembic upgrade head`) với **SQLite WAL fallback** (`PRAGMA journal_mode=WAL; synchronous=NORMAL; timeout=30`) |
| **Quy mô danh mục phim đo tải** | **100 phim công khai** (`10` phim seed gốc từ `backend/scripts/seed.py` + `90` phim tổng hợp nạp idempotent qua Admin API `--seed-movies 90`) + `2` phim `hidden` |
| **Mức tải & Thời lượng** | `1`, `10`, `25`, `50` VUs · **30 giây đo chính thức** + **2 giây warmup** cho mỗi mức tải (`PRNG seed = 42`) |
| **Kết nối client** | Mỗi VU duy trì kết nối `http.client.HTTPConnection` **HTTP/1.1 Keep-Alive** (tránh cạn cổng tạm `TIME_WAIT` trên Windows); đăng nhập `POST /api/v1/auth/login` **1 lần duy nhất** ở pha chuẩn bị để tái sử dụng JWT, đảm bảo tương thích tuyệt đối với Rate Limiting `429` Tuần 15 (`10 req/phút/IP`) |

> **Ghi chú minh bạch về môi trường Docker Compose:** Máy trạm chạy đo tải trên nhánh này không cài đặt Docker Desktop/WSL nên bài đo Before/After được thực hiện trực tiếp trên server Flask HTTP thật + SQLite WAL (cùng cơ chế dự phòng đã dùng ở Tuần 14). Bộ công cụ [`tests/perf/load_test.py`](../../tests/perf/load_test.py) hoàn toàn tương thích với cụm 4 container Docker Compose (`db` PostgreSQL 15 + `backend` Gunicorn `2 workers × 4 threads` + `frontend` Nginx + `swagger-ui`) — chỉ cần trỏ `--base-url http://localhost:5000` ở Bước 3 / buổi bảo vệ.

### 1.2. Workload Mix thực tế

Kịch bản trộn 6 nhóm tác vụ đặc trưng của nền tảng xem phim với tỷ trọng cố định theo kế hoạch Tuần 15 (`seed=42`):

| Tác vụ (`operation`) | Endpoint | Tỷ trọng | Xác thực | Mã HTTP kỳ vọng |
| :--- | :--- | :---: | :---: | :---: |
| `catalog_list` | `GET /api/v1/movies` (phân trang, lọc `genre`, sắp xếp `releaseYear`) | **25%** | Public | `200 OK` |
| `catalog_detail` | `GET /api/v1/movies/{movieId}` (ngẫu nhiên trong 100 phim) | **20%** | Public | `200 OK` |
| `similar_movies` | `GET /api/v1/movies/{movieId}/similar?limit=10` | **20%** | Public | `200 OK` |
| `personal_recommendations` | `GET /api/v1/me/recommendations?limit=10` | **15%** | Bearer JWT | `200 OK` |
| `watch_progress` | `PUT /api/v1/me/watch-progress/{movieId}` (cập nhật vị trí phát) | **10%** | Bearer JWT | `200 OK` |
| `media_range_206` | `GET /media/*.mp4` kèm `Range: bytes=0-65535` (3 video mẫu CC BY 3.0) | **10%** | Public | `206 Partial Content` |

*Lưu ý thiết kế kịch bản:* `PUT /api/v1/me/watch-progress/{movieId}` chỉ cập nhật trên tập phim người dùng mẫu (`minh.nguyen@example.com`) đã tương tác sẵn (`favorites`), giúp tập phim chưa xem luôn còn đủ ứng viên và giữ `GET /api/v1/me/recommendations` hoạt động ổn định ở chiến lược `content_based` (`modelVersion: "1.0.0"`) xuyên suốt 30 giây đo.

---

## 2. Phát hiện Bottleneck Thực tế (Baseline — Trước tối ưu)

Kết quả chạy Baseline trên nhánh trước khi cài cache (commit `5995f43`, tổng `7,658` request HTTP thật, `0.00%` lỗi) bộc lộ rõ nút thắt cổ chai nghiêm trọng khi danh mục tăng lên 100 phim và số người dùng đồng thời tăng từ `10` → `50` VUs:

1. **Thông lượng (Throughput) bão hòa sớm và suy giảm:** RPS đạt đỉnh `74.30 RPS` ở `10 VUs` nhưng **tụt xuống `71.15 RPS` ở `25 VUs` và `67.53 RPS` ở `50 VUs`**.
2. **Độ trễ AI tăng vọt theo cấp số nhân:** Tại `50 VUs`, `GET /movies/{id}/similar` có `p50 = 1017.80 ms`, `p95 = 1594.80 ms` và `GET /me/recommendations` có `p50 = 1033.46 ms`, `p95 = 1584.32 ms` (gấp **33 lần** so với `1 VU`).
3. **Hiệu ứng lan truyền nghẽn Python GIL (Head-of-Line / GIL Starvation):** Dù nhóm AI chỉ chiếm `35%` tổng lưu lượng, việc 2 hàm `get_similar_movies()` và `get_personal_recommendations()` đều:
   - Truy vấn `RecommendationRepository.list_published_movies_with_stats()` kèm hydrate toàn bộ `100` đối tượng ORM `Movie` + quan hệ `selectin` `Genre` trên **mỗi request**, rồi
   - Gọi `_fit_tfidf_matrix()` chạy lại `TfidfVectorizer(ngram_range=(1, 2)).fit_transform(documents)` trên CPU bằng Python thuần cho cả 100 văn bản phim trên **mỗi request**,
   đã chiếm dụng nặng Python GIL và kéo độ trễ `p95` của cả `catalog_list` (`1127.45 ms`), `catalog_detail` (`970.69 ms`) và `watch_progress` (`967.41 ms`) lên gần `1 giây`. Trong khi đó `media_range_206` vẫn giữ `p95 = 51.49 ms` vì thao tác đọc tệp I/O nhả GIL.

---

## 3. Giải pháp Tối ưu: In-Memory Versioned TF-IDF Cache

Giải pháp được triển khai trong commit `79efd7d` tại [`backend/app/services/recommendation_service.py`](../../backend/app/services/recommendation_service.py), [`backend/app/repositories/recommendation_repository.py`](../../backend/app/repositories/recommendation_repository.py), [`backend/app/services/movie_service.py`](../../backend/app/services/movie_service.py) và [`backend/app/services/genre_service.py`](../../backend/app/services/genre_service.py):

1. **Snapshot bất biến tách rời SQLAlchemy Session (`_TfidfCatalogSnapshot`):**
   - Lưu trữ ma trận thưa SciPy CSR (`tfidf_matrix`), bảng ánh xạ `index_by_id`, và danh sách phim công khai dạng dataclass bất biến (`_CachedMovie`, `_CachedGenre`) tương thích trực tiếp với `serialize_movie_summary()` — **không lưu đối tượng ORM** nên hoàn toàn tránh lỗi `DetachedInstanceError` và an toàn đa luồng.
   - Chỉ khi trả kết quả cuối (`<= limit`, thường 10 phim), hệ thống mới gọi 1 truy vấn SQL gọn `get_rating_stats_for_movies(top_ids)` để gắn `averageRating` và `ratingCount` luôn tươi mới theo thời gian thực.
2. **Bảo vệ đa luồng & chống Thundering Herd (`threading.RLock`):**
   - Toàn bộ thao tác đọc/dựng cache đi qua `_VersionedTfidfCache` được bảo vệ bằng `RLock` theo mẫu **single-flight rebuild**: khi cache lạnh hoặc vừa bị làm mới mà có 25–50 request đồng thời ập vào, chỉ **duy nhất 1 luồng** chạy `TfidfVectorizer.fit_transform()`, các luồng còn lại tái sử dụng ngay ma trận vừa dựng (đã kiểm chứng bằng unit test đa luồng trong [`tests/pytest/test_tfidf_cache.py`](../../tests/pytest/test_tfidf_cache.py)).
3. **Cơ chế Invalidation 3 lớp bảo đảm tính nhất quán dữ liệu:**
   - **Explicit Version Bump (tức thời trong tiến trình):** Gắn `RecommendationService.invalidate_cache(reason)` ngay sau `db.session.commit()` tại `MovieService.create_movie()` (`POST /movies`), `MovieService.update_movie()` (`PATCH /movies/{id}`), `MovieService.delete_movie()` (`DELETE /movies/{id}`) và `GenreService.create_genre()` (`POST /genres`).
   - **Lightweight DB Catalog Signature (tương thích đa worker Gunicorn):** Truy vấn tổng hợp 1 dòng (`SELECT COUNT(id), MAX(updated_at) FROM movies WHERE is_published = true` + `COUNT(genres)`), giúp Worker 2 phát hiện ngay khi Worker 1 thay đổi danh mục mà không phải đợi hết TTL.
   - **TTL Fallback & Cấu hình động:** Hết hạn an toàn sau `TFIDF_CACHE_TTL_SECONDS` (mặc định `300s`) và cho phép bật/tắt nhanh qua biến môi trường `TFIDF_CACHE_ENABLED=true|false` phục vụ demo Before/After trực tiếp.

---

## 4. Kết quả Thực đo Before vs After Optimization

Cả hai lượt đo đều chạy trên cùng máy, cùng danh mục `100` phim công khai, cùng thời lượng `30s/mức` (+`2s` warmup), cùng `seed=42` và đạt **`0.00%` lỗi** (`7,658` request Baseline + `12,193` request Optimized = `19,851` request thành công 100%).

### 4.1. Bảng tổng hợp theo mức Concurrent Users (`1`, `10`, `25`, `50` VUs)

| VUs | Reqs (Base → Opt) | Throughput RPS (Base → Opt) | Tăng RPS | Overall p50 (Base → Opt) | Overall p95 (Base → Opt) | Giảm p95 | AI p50 (Base → Opt) | AI p95 (Base → Opt) | Giảm AI p95 | Error % |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | 1,180 → 1,349 | 39.29 → **44.93** | **+14.4%** | 26.42 → 24.70 ms | 45.41 → **33.59 ms** | **-26.0%** | 34.20 → 26.15 ms | 47.43 → **34.18 ms** | **-27.9%** | 0.00% |
| **10** | 2,242 → 3,911 | 74.30 → **130.09** | **+75.1%** | 70.19 → 50.92 ms | 339.30 → **209.82 ms** | **-38.2%** | 278.47 → **46.66 ms** | 387.74 → **86.09 ms** | **-77.8%** | 0.00% |
| **25** | 2,157 → 3,328 | 71.15 → **110.45** | **+55.2%** | 242.40 → 154.73 ms | 790.68 → **577.24 ms** | **-27.0%** | 658.28 → **139.88 ms** | 923.22 → **273.98 ms** | **-70.3%** | 0.00% |
| **50** | 2,079 → 3,605 | 67.53 → **119.10** | **+76.4%** | 653.64 → 357.59 ms | 1380.21 → **916.91 ms** | **-33.6%** | 1027.07 → **341.76 ms** | 1592.51 → **810.74 ms** | **-49.1%** | 0.00% |

*Độ trễ cực đại (`max`) toàn hệ thống cũng giảm rõ rệt trên cả 4 mức: `1 VU` (`147.86` → `40.67 ms`), `10 VUs` (`671.41` → `435.64 ms`), `25 VUs` (`1116.74` → `964.97 ms`), `50 VUs` (`2521.61` → `1903.12 ms`).*

### 4.2. Phân rã chi tiết theo từng Endpoint ở mức `10 VUs` và `50 VUs`

#### Tại `10 VUs` (điểm tải vận hành mục tiêu — vượt mốc `130 RPS`)

| Operation | Base p50 (ms) | Opt p50 (ms) | Base p95 (ms) | Opt p95 (ms) | Mức cải thiện p95 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `similar_movies` (`GET /movies/{id}/similar`) | 274.74 | **39.28** | 390.10 | **60.00** | **-84.6%** *(nhanh gấp 6.5x)* |
| `personal_recommendations` (`GET /me/recommendations`) | 281.41 | **63.12** | 374.33 | **97.78** | **-73.9%** *(nhanh gấp 3.8x)* |
| `catalog_list` (`GET /movies`) | 73.82 | 163.63 | 137.37 | 269.22 | *(chịu tải RPS cao hơn +75%)* |
| `catalog_detail` (`GET /movies/{id}`) | 27.64 | 38.28 | 51.83 | 61.09 | Ổn định ở thông lượng gấp 1.7x |
| `watch_progress` (`PUT /me/watch-progress/{id}`) | 37.41 | 54.96 | 64.57 | 89.13 | Ổn định ở thông lượng gấp 1.8x |
| `media_range_206` (`GET /media/*`) | 27.37 | 35.43 | 47.88 | 53.13 | Ổn định (< 55 ms) |

#### Tại `50 VUs` (điểm tải stress cao nhất — `+76.4%` thông lượng)

| Operation | Reqs (Base → Opt) | Base p50 (ms) | Opt p50 (ms) | Base p95 (ms) | Opt p95 (ms) | Mức cải thiện p50 / p95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `similar_movies` | 420 → 695 | 1017.80 | **326.34** | 1594.80 | **741.96** | **-67.9% / -53.5%** |
| `personal_recommendations` | 306 → 538 | 1033.46 | **360.95** | 1584.32 | **854.20** | **-65.1% / -46.1%** |
| `catalog_detail` | 444 → 756 | 512.04 | **324.18** | 970.69 | **675.72** | **-36.7% / -30.4%** |
| `watch_progress` | 204 → 337 | 520.71 | **342.07** | 967.41 | **734.21** | **-34.3% / -24.1%** |
| `catalog_list` | 515 → 925 | 617.85 | 652.65 | 1127.45 | 1118.58 | Giữ p95 trong khi phục vụ **+79.6%** request |
| `media_range_206` | 190 → 354 | 27.28 | 50.99 | 51.49 | 92.24 | Phục vụ **+86.3%** request (< 95 ms) |

---

## 5. Phân tích Bottleneck kế tiếp & Hướng mở rộng (> 10,000 phim)

Sau khi loại bỏ thành công nút thắt cổ chai `TfidfVectorizer.fit_transform()` trên nhóm AI:

1. **Nút thắt mới lộ diện ở `25–50 VUs`:** Quan sát bảng `50 VUs` sau tối ưu cho thấy `catalog_list` (`GET /api/v1/movies`, `p95 = 1118.58 ms`) trở thành tác vụ chậm nhất, vượt qua cả 2 endpoint AI (`741.96 ms` và `854.20 ms`). Nguyên nhân gồm hai yếu tố:
   - Trên môi trường fallback đơn tiến trình Flask + SQLite, mọi luồng vẫn chia sẻ 1 tiến trình Python GIL và khóa ghi đơn của SQLite khi có `10%` lưu lượng `PUT /me/watch-progress`. Khi triển khai trên Docker Compose (`gunicorn --workers 2 --threads 4` + PostgreSQL 15 MVCC), hiện tượng nghẽn tiến trình đơn này sẽ giảm đáng kể.
   - Truy vấn `MovieRepository.list_paginated()` thực hiện `COUNT(*)` + `LEFT OUTER JOIN` tính trung bình `ratings` + `selectin` tải `genres` cho 20 phim trên mỗi trang; ở lưu lượng lớn cần bổ sung cột `avg_rating` / `rating_count` phi chuẩn hóa cập nhật theo trigger hoặc cache ngắn hạn theo query key.
2. **Định hướng kiến trúc khi mở rộng > 10,000 phim & đa node:**
   - **Shared Cache & Pub/Sub Invalidation (Redis):** Khi chạy nhiều replica backend phía sau Load Balancer, chuyển phiên bản cache (`catalog_version`) và phản hồi trang danh mục phổ biến sang Redis thay cho bộ nhớ RAM cục bộ từng worker.
   - **Vector Search chuyên dụng (`pgvector` / FAISS):** Ở quy mô `> 10,000` phim, kích thước ma trận TF-IDF thưa và chi phí nhân tích vô hướng toàn danh mục sẽ tăng tuyến tính $O(N)$. Nên chuyển sang embedding dày (hoặc SVD/dense projection) lưu trên PostgreSQL **`pgvector`** với chỉ mục **HNSW / IVFFlat** để giữ độ trễ tìm kiếm lân cận ở mức $O(\log N)$ dưới `20 ms`.
   - **Tách luồng Media ra Object Storage + CDN:** Chuyển tệp `.mp4` sang S3/Cloud Storage + CDN hỗ trợ HLS/DASH để giảm tải I/O và băng thông trực tiếp cho container backend.

---

## 6. Lệnh Tái hiện Trực tiếp tại Buổi Bảo vệ

Chạy từ thư mục gốc repository trên stack Docker Compose (`http://localhost:5000`) hoặc backend cục bộ:

```sh
# 1. Chạy nhanh 1 mức tải demo tại lớp (25 VUs trong 30 giây — khớp demo-script-w15.md)
python3 tests/perf/load_test.py --users 25 --duration 30

# 2. Chạy đầy đủ 4 mức tải với danh mục mở rộng 100 phim và lưu báo cáo JSON
python3 tests/perf/load_test.py --users 1,10,25,50 --duration 30 --seed-movies 90 --label optimized --output-json /tmp/perf_optimized.json

# 3. Đối chiếu trực tiếp Before vs After bằng cờ --compare
python3 tests/perf/load_test.py --compare /tmp/perf_baseline.json /tmp/perf_optimized.json
```
