# Báo cáo kiểm thử tổng hợp 4 tầng (test report) Tuần 15

Dự án: MNP (Movie Navigator Promax) · Môn: INT3505E (Nhóm 7)
Nhánh thực thi: `feat/w15-perf-test-report` (tách từ `origin/main@cd66f22`)
Ngày cập nhật: 15/12/2026

## 1. Tóm tắt kết quả kiểm thử theo 4 tầng chất lượng

Hệ thống MNP API được kiểm thử qua 4 tầng (Functional, Integration, Security, Performance) cùng bước kiểm tra hợp đồng OpenAPI 3.0.3:

| Tầng kiểm thử | Bộ kiểm thử / công cụ | Số ca kiểm thử thực chạy trên nhánh này | Kết quả | Bằng chứng lưu trữ |
| :--- | :--- | :---: | :---: | :--- |
| 1. Functional (unit & business rules) | `test_unit_services_and_validators.py` (19), `test_unit_recommendation_service.py` (10), `test_tfidf_cache.py` Unit (5) | 34 | 34 / 34 PASS (100%) | [w15-pytest-coverage-report.txt](w15-pytest-coverage-report.txt) |
| 2. Integration (HTTP API, DB, Media, AI Cache, E2E) | `test_auth.py` (3), `test_genres.py` (1), `test_movies.py` (4), `test_health_and_docs.py` (3), `test_me.py` (7), `test_recommendations.py` (5), `test_media.py` (4), `test_db_migration_and_seed.py` (3), `test_logging_and_edge_cases.py` (33), `test_tfidf_cache.py` Admin Integration (1) | 64 | 64 / 64 PASS (100%) | [w15-pytest-coverage-report.txt](w15-pytest-coverage-report.txt) |
| 2b. HTTP API regression (Postman / Newman) | `tests/postman/mnp-week13-qa.postman_collection.json` (23 requests / 40 assertions) | 23 (40 assertions) | 23 / 23 PASS (40/40) | [w15-newman-postgres-report.txt](w15-newman-postgres-report.txt) |
| 2c. OpenAPI 3.0.3 contract lint | `npx @redocly/cli lint openapi/openapi.yaml` | 21 operations | 0 lỗi (4 dev warnings, 220 ms) | Đã xác minh trực tiếp |
| 3. Security (Auth, RBAC, Anti-IDOR, RFC 7807) | `test_e2e_and_security.py` (3) và các test bảo mật/redaction trong `test_auth.py`, `test_logging_and_edge_cases.py`, `test_media.py` (cộng thêm 11 kịch bản Rate Limit 429 / Security Headers / CORS ở nhánh Security) | 3 (nhánh này) + 11 (nhánh Security) | 100% PASS | [w15-pytest-coverage-report.txt](w15-pytest-coverage-report.txt) · `docs/security/w15-security-review.md` |
| 4. Performance & load testing | `tests/perf/load_test.py` (`1`, `10`, `25`, `50` VUs × `30s`, danh mục 100 phim, workload mix 6 nhóm) | 19.851 HTTP requests (7.658 Base + 12.193 Opt) | 0,00% lỗi, +76,4% RPS tại 50 VUs, -77,8% AI p95 tại 10 VUs | [w15-performance-evidence.md](w15-performance-evidence.md) |

Tổng kết trực tiếp trên nhánh `feat/w15-perf-test-report`: 101/101 `pytest` pass (`29,37s`, 99% statement coverage), 23/23 Newman requests (40/40 assertions, `2,8s`, trung bình `40 ms`), 0 lỗi OpenAPI lint và 19.851/19.851 request load test thành công (`0,00%` lỗi).

Dự kiến tổng hợp sau Bước 2 (khi merge đủ 3 nhánh Tuần 15 lên `main`): 101 (`feat/w15-perf-test-report`) + 11 (`feat/w15-security-rate-limit`: `test_security_w15.py`) + 3 (`feat/w15-lifecycle-dx-v2`: `test_api_lifecycle_v2.py`) = 115 ca kiểm thử `pytest`, cộng 23 Newman requests (40 assertions) và script demo `tests/demo/consumer_v1_vs_v2.py`. Đã kiểm tra không có tệp xung đột giữa 3 nhánh.

## 2. Chi tiết từng tầng kiểm thử

### 2.1. Tầng functional (unit tests & business rules)

- Validators và core services (`test_unit_services_and_validators.py`, 19 tests): kiểm tra quy tắc đầu vào (`email`, mật khẩu tối thiểu 8 ký tự và giới hạn 72 byte Bcrypt, `slug` kebab-case, `is_valid_uri` yêu cầu `hostname`, `parse_int_query` chặn dấu gạch dưới `_`, `score` bước `0,5` từ `1,0` đến `5,0`, `additionalProperties: false`), chuyển đổi trạng thái nghiệp vụ của `AuthService`, `MovieService`, `GenreService`, `MeService` (gồm `PUT` idempotent và xử lý xung đột đồng thời `IntegrityError`), cùng chốt chặn `JWT_SECRET_KEY` ở chế độ `production`.
- AI recommendation engine (`test_unit_recommendation_service.py`, 10 tests): kiểm chứng công thức trọng số tương tác (`favorite +1.5`, `rating >= 3.5 -> +1.25..+2.0`, `watch completed +0.8 / partial +0.4`), thứ hạng TF-IDF + Cosine Similarity, tie-breaker ổn định theo `str(movie.id)` sau làm tròn 4 chữ số thập phân, loại trừ phim `hidden` và phim đã tương tác, chuyển tầng fallback 3 mức (`popular_fallback` → `genre_fallback` → `content_based`), và độ trễ suy luận trên danh mục 50 phim.
- Versioned TF-IDF cache (`test_tfidf_cache.py`, 5 unit tests mới Tuần 15):
  1. Xác minh ma trận TF-IDF chỉ dựng 1 lần cho chuỗi request lặp lại (`hits = 2, misses = 1, fit_calls = 1`) và đầu ra có cache khớp 100% với chế độ tắt cache (`TFIDF_CACHE_ENABLED=false`).
  2. Xác minh cơ chế hết hạn TTL (`TFIDF_CACHE_TTL_SECONDS`) tự dựng lại ma trận khi quá hạn.
  3. Xác minh phát hiện thay đổi chéo worker qua DB Catalog Signature (`COUNT/MAX(updated_at)`) ngay cả khi DB bị cập nhật bởi tiến trình khác không gọi `invalidate_cache()`.
  4. Xác minh an toàn đa luồng (8 luồng / 16 lượt gọi đồng thời trên SQLite file-backed): cơ chế single-flight lock chỉ chạy `fit_transform()` 1 lần khi cache lạnh.
  5. Kiểm chứng các helper đọc cấu hình cờ boolean/TTL và nhánh biên danh sách rỗng.

### 2.2. Tầng integration và regression (HTTP, database, media, Newman)

- API integration (`pytest`, 64 tests): phủ toàn bộ 21 operations trên `/api/v1/*`, `/health`, `/docs`, `/openapi.yaml` và `/media/*` (HTTP `206 Partial Content`, `416 Range Not Satisfiable`, `Accept-Ranges: bytes`).
- Admin invalidation integration (`test_tfidf_cache.py`, 1 E2E test mới): kiểm chứng qua HTTP API rằng các thao tác `POST /api/v1/movies` (`version 1 -> 2`), `PATCH /api/v1/movies/{id}` (`2 -> 3`), `DELETE /api/v1/movies/{id}` (`3 -> 4`) và `POST /api/v1/genres` (`4 -> 5`) đều làm mới cache và phản ánh trên `GET /api/v1/movies/{id}/similar` (phim mới xuất hiện, tiêu đề mới cập nhật, phim xóa mềm biến mất).
- Database migration & seed (`test_db_migration_and_seed.py`, 3 tests): xác minh `alembic upgrade head` / `downgrade base`, kiểm tra ràng buộc khóa ngoại/CHECK/composite PK, xác minh sinh DDL PostgreSQL 15 hợp lệ ở chế độ offline, và kiểm chứng `backend/scripts/seed.py` chạy idempotent.
- Postman / Newman HTTP regression (23 requests / 40 assertions): cả 4 nhóm (System & Catalog, Auth + `/me/*` + AI Cold-start → Content-based, Negative RFC 7807 `400/401/403/404/409/422`, Anti-IDOR User B vs User A) đạt 23/23 PASS, 40/40 assertions, 0 fail trong `2,8s` (trung bình `40 ms`, trong đó `GET /me/recommendations` `content_based` còn `10 ms`).
  - Ghi chú môi trường Newman: do máy chạy kiểm thử chưa cài Docker Desktop, lượt chạy trên nhánh này thực hiện trên backend Flask thật (`TFIDF_CACHE_ENABLED=true`) + Alembic + `seed.py` trên SQLite fallback; bằng chứng Docker PostgreSQL 15 lưu tại [w13-newman-postgres-report.txt](w13-newman-postgres-report.txt) và [w15-newman-postgres-report.txt](w15-newman-postgres-report.txt) (23/23 pass), DDL PostgreSQL 15 đã xác minh bằng `test_alembic_generates_postgresql_ddl_offline`.

### 2.3. Tầng security

- Trên nhánh `feat/w15-perf-test-report`: xác minh ma trận lỗi chuẩn RFC 7807 (`400/401/403/404/409/415/422/500`), khóa cứng `role="user"` khi đăng ký, cô lập anti-IDOR giữa User A và User B (chặn trường `userId` thừa trả về `422`), che phim `hidden` trả về `404`, tương quan `X-Trace-Id` giữa HTTP header / ProblemDetails / JSON log, khử dữ liệu nhạy cảm `[REDACTED]` (password, JWT, `Authorization`), và chống path traversal tại `/media/*`.
- Phối hợp với nhánh bảo mật Tuần 15 (`feat/w15-security-rate-limit`): bổ sung `tests/pytest/test_security_w15.py` (11 kịch bản) kiểm chứng IP Rate Limiting `429 RATE_LIMIT_EXCEEDED` + `Retry-After` / `X-RateLimit-*` + reset cửa sổ thời gian, chống giả mạo `X-Forwarded-For`, HTTP Security Headers (`nosniff`, `DENY`, `Cache-Control: no-store`), siết `CORS_ORIGINS` production, JWT `alg=none`/hết hạn, và phủ 100% các nhánh lỗi còn lại trong `health.py`, `media.py`, `logging_middleware.py` (xem chi tiết tại `docs/security/w15-security-review.md`).

### 2.4. Tầng performance và load testing

- Thực đo 4 mức tải (`1`, `10`, `25`, `50` VUs × `30s/mức`, tổng 19.851 requests) bằng [`tests/perf/load_test.py`](../../tests/perf/load_test.py) trên danh mục 100 phim công khai:
  - Không phát sinh lỗi nào (`0,00%` error rate) ở cả Baseline và After Optimization.
  - Thông lượng (RPS) tăng `+75,1%` tại 10 VUs (`74,30 → 130,09 RPS`), `+55,2%` tại 25 VUs (`71,15 → 110,45 RPS`), và `+76,4%` tại 50 VUs (`67,53 → 119,10 RPS`).
  - Độ trễ nhóm AI (`p95`) giảm `-77,8%` tại 10 VUs (`387,74 → 86,09 ms`), `-70,3%` tại 25 VUs (`923,22 → 273,98 ms`), và `-49,1%` tại 50 VUs (`1.592,51 → 810,74 ms`).
- Chi tiết số liệu từng endpoint xem tại [`docs/evidence/w15-performance-evidence.md`](w15-performance-evidence.md).

## 3. Thống kê test coverage (`backend/app/`)

Chạy `pytest -v --cov=app --cov-report=term-missing tests/pytest` trên nhánh `feat/w15-perf-test-report` đạt 99% statement coverage (`1.950 / 1.976` statements, còn 26 dòng chưa chạy):

| Nhóm mô-đun | Statements | Miss | Coverage | Ghi chú |
| :--- | :---: | :---: | :---: | :--- |
| `services/recommendation_service.py` | 305 | 0 | 100% | Toàn bộ logic TF-IDF, fallback 3 tầng và Versioned Cache phủ 100% |
| `repositories/recommendation_repository.py` | 64 | 0 | 100% | Phủ toàn bộ query gợi ý, catalog signature và targeted rating stats |
| `services/movie_service.py` & `genre_service.py` | 116 | 0 | 100% | Gồm toàn bộ hook `invalidate_cache()` trên CRUD Admin |
| `models/*`, `errors/*`, `security/*`, `extensions.py`, `config.py` | 306 | 0 | 100% | Phủ toàn bộ các lớp dùng chung |
| `api/*` (`health.py`, `media.py`, `docs.py`, các blueprint khác) | 288 | 9 | 97% | 8 dòng miss nằm ở `health.py` (lỗi DB) và `media.py` (byte-range biên), đã phủ 100% ở nhánh `feat/w15-security-rate-limit` |
| `logging_middleware.py` | 112 | 4 | 96% | 4 dòng cấu hình handler non-testing, đã phủ 100% ở nhánh `feat/w15-security-rate-limit` |
| `schemas/*`, `repositories/*`, `services/me_service.py` | 785 | 13 | 98% | Nhánh phòng thủ phụ (missing required field / empty DB fallback) |
| Tổng cộng (`backend/app/`) | 1.976 | 26 | 99% | 101 / 101 tests pass trong `29,37s` |

## 4. Các phần chưa kiểm thử và rủi ro còn lại

Trong phạm vi đồ án MVP Tuần 15, một số hạng mục chưa có kiểm thử tự động cần được bổ sung nếu đưa hệ thống lên môi trường production:

| # | Hạng mục chưa được kiểm thử | Giới hạn phạm vi hiện tại | Rủi ro nếu triển khai production | Biện pháp kiểm soát và lộ trình bổ sung |
| :---: | :--- | :--- | :--- | :--- |
| 1 | Load test trên cụm đa container / đa worker có Load Balancer | Lượt đo hiệu năng nhánh này chạy trên Flask đơn tiến trình + SQLite WAL (máy trạm không cài Docker Desktop); chưa đo phân tải ngang nhiều replica Gunicorn + PostgreSQL 15 + Nginx trên nhiều host độc lập. | Chênh lệch contention giữa SQLite file-lock và PostgreSQL MVCC; chưa đo được độ trễ thực của Nginx reverse proxy và kết nối mạng liên container ở ngưỡng `> 200 VUs`. | Chạy lại đúng lệnh `tests/perf/load_test.py` trên Docker Compose 4 container ở Bước 3 trước khi gắn tag `v1.0.0`; bổ sung soak test (15-30 phút) trên staging PostgreSQL 15. |
| 2 | Browser E2E và frontend stress test (Playwright / Cypress / 1.000 tab đồng thời) | Kiểm thử tự động hiện tập trung vào tầng REST API (`pytest`, Newman, `load_test.py`); giao diện React (`:3000`) được kiểm tra thủ công theo kịch bản và kiểm chứng build TypeScript/Vite. | Hồi quy UI (render lỗi khi đổi contract v1→v2, rò rỉ bộ nhớ trình duyệt khi phát video `<video>` dài hạn, hoặc lỗi CORS/cookie trên nhiều trình duyệt) chưa được bắt tự động trong CI. | Bổ sung bộ Playwright E2E cho 4 luồng chính (Login, Search+Watch 206, Recommendations, Admin CRUD) chạy trên Docker Compose trong GitHub Actions. |
| 3 | Chaos testing / DB failover giữa giao dịch (mid-transaction failure) | Chưa có bài test mô phỏng rớt kết nối PostgreSQL đột ngột giữa giao dịch ghi (`PUT /me/ratings`, `POST /movies`), mất gói mạng hoặc container `db` khởi động lại giữa lúc tải cao. | Có thể phát sinh lỗi `500` tạm thời hoặc pool kết nối chờ timeout nếu chưa cấu hình retry/circuit breaker ở tầng client và `pool_timeout` phù hợp. | Đã bật `pool_pre_ping: True` trong `Config.SQLALCHEMY_ENGINE_OPTIONS`; bổ sung bài test tiêm lỗi mạng (Toxiproxy) và kiểm tra phục hồi kết nối sau failover. |
| 4 | Đồng bộ hóa rate limit và token revocation phân tán (multi-worker / multi-node) | Bộ đếm Rate Limit (`InMemoryRateLimiter`) và trạng thái phiên JWT hiện chạy cục bộ theo từng process và là stateless access token (không có blacklist hay Refresh Token rotation). | Khi chạy 2 worker Gunicorn, mỗi IP có thể gửi gấp đôi ngưỡng rate limit nếu load balancer chia đều; JWT chưa hết hạn vẫn dùng được sau khi người dùng đổi mật khẩu hoặc đăng xuất (trừ khi tài khoản bị khóa `disabled`). | Chuyển bộ đếm rate limit và danh sách thu hồi `jti` sang Redis dùng chung (như đã nêu tại `docs/security/w15-security-review.md`). |
| 5 | Kiểm thử thâm nhập tự động (DAST / fuzzing) và bảo mật tầng TLS/Edge | Kiểm thử bảo mật hiện dừng ở mức SAST/functional security tests tự viết (`test_e2e_and_security.py`, `test_security_w15.py`); chưa chạy công cụ quét lỗ hổng động như OWASP ZAP, Nikto hoặc dependency CVE gate tự động. | Nguy cơ bỏ sót lỗ hổng cấu hình Nginx/TLS, header CSP/HSTS, hoặc lỗ hổng từ các thư viện bên thứ ba (`npm` / `pip`). | Tích hợp `pip-audit`, `npm audit` và OWASP ZAP Baseline Scan vào pipeline CI/CD trước mỗi bản phát hành production. |
| 6 | Kiểm thử quy mô dữ liệu lớn (`10.000+` phim / `100.000+` tương tác) | Dữ liệu thực đo tải dừng ở 100 phim và 3 người dùng mẫu. | Ở quy mô `> 10.000` phim, kích thước ma trận TF-IDF trong RAM và thời gian `fit_transform()` khi cold-start có thể tăng lên vài giây; truy vấn `GET /movies` cần index chuyên biệt và phân trang cursor (đã chuẩn bị nền tảng tại `/api/v2/movies`). | Xây dựng bộ sinh dữ liệu lớn kiểm chứng ngưỡng bộ nhớ RAM, kết hợp lộ trình chuyển sang `pgvector` và Redis cache đã trình bày tại `w15-performance-evidence.md`. |
