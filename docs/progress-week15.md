# Báo cáo cuối kỳ và tiến độ tuần 15

Dự án MNP (Movie Navigator Promax), học phần INT3505E, Nhóm 7.  
Nhánh `main` hiện tại (`040c2bf`, ngày 15/12/2026) đã merge toàn bộ 4 nhánh tuần 15 (mốc tag `v1.0.0`) cùng bản hoàn thiện media thật và AI Story/Ending Studio.

## 1. Đối chiếu yêu cầu ban đầu với kết quả cuối cùng và hạn chế

Đối chiếu phạm vi đã chốt trong [`docs/project-brief.md`](project-brief.md) với sản phẩm hoàn thiện trên `main`:

| Hạng mục theo Project Brief | Kết quả đạt được | Hạn chế và phạm vi ngoài MVP |
| :--- | :--- | :--- |
| Khám phá và lọc phim | API `/api/v1/movies` và `/genres` hỗ trợ tìm kiếm `q`, lọc `genre` và `year`, sắp xếp và phân trang `PageMeta`. React Web nối đủ 21/21 operations. | Tìm kiếm văn bản dùng `ILIKE`/khớp chuỗi SQL cơ bản, chưa có full-text search hoặc fuzzy ranking. |
| Auth, JWT và RBAC | Đăng ký và đăng nhập dùng Bcrypt kết hợp JWT mang `sub` và `role`; phân tách quyền Guest, `user` và `admin`; trả lỗi chuẩn RFC 7807 kèm `traceId` khớp log JSON. Tuần 15 bổ sung rate limit HTTP `429` theo IP, security headers và siết CORS `production`. | Chưa có Refresh Token rotation và danh sách thu hồi JWT (`jti` blacklist) khi người dùng đổi mật khẩu hoặc đăng xuất chủ động. |
| Tương tác cá nhân `/me/*` | Đủ 8 endpoint gồm `/me/preferences/genres`, `/favorites`, `/ratings` và `/watch-progress` với `PUT` idempotent, khóa ghép chống trùng, lấy danh tính từ JWT `sub` chống IDOR và ẩn phim `hidden` bằng mã `404`. | Chưa hỗ trợ xóa tài khoản hoặc xuất lịch sử xem ra tệp riêng. |
| Gợi ý AI TF-IDF và AI Studio | `/me/recommendations` và `/movies/{id}/similar` dùng `TfidfVectorizer` và cosine similarity, tie-breaker ổn định theo `movie.id`, đủ 3 mức `content_based`, `genre_fallback` và `popular_fallback`. Tuần 15 bổ sung In-Memory Versioned TF-IDF Cache tự hủy khi Admin cập nhật, giúp tăng RPS `75,1%` ở `10` VUs và giảm AI p95 `77,8%`. Đồng thời đã tích hợp `GET /movies/{id}/ai-story` và `POST /movies/{id}/ai-ending` (tóm tắt 3 hồi, nhân vật, sinh đoạn kết thay thế 3 phân cảnh và prompt Google Flow). | Bộ nhớ đệm TF-IDF và bộ đếm rate limit lưu trong RAM theo từng worker process, chưa dùng Redis dùng chung khi chạy nhiều worker/node. Không làm collaborative filtering hay deep learning vì ngoài phạm vi MVP. Đường gọi trực tiếp Gemini API chạy khi `.env` có `GEMINI_API_KEY`; nếu thiếu key, service dùng engine tiếng Việt cục bộ. |
| Video mẫu và poster | Endpoint `/media/*` hỗ trợ `Range` trả HTTP `206 Partial Content` cho 3 video mẫu Blender CC BY 3.0; Nginx cổng `3000` giữ nguyên header `Range`. Đã thay toàn bộ stub bằng bản full `Sintel` (`14:48`, `34 MB`), `Big Buck Bunny` (`3,9 MB`), `Tears of Steel` (`1,9 MB`) và 12 poster ảnh thật `.webp` từ Blender Studio. | Chỉ phát tệp `.mp4` cục bộ cho 3 phim có video mẫu; chưa chuyển mã HLS/DASH hay hỗ trợ upload video từ Admin UI. |
| Quản trị Admin UI | Trang `/admin` cung cấp CRUD phim (tạo, sửa, xóa mềm `hidden`, khôi phục) và thêm thể loại; tài khoản `user` thường bị chặn với mã `403`. | Chưa có biểu đồ thống kê lượt xem theo phim ngoài JSON log, Prometheus `/metrics` và dashboard Grafana. |
| Chất lượng, lifecycle và DX | Hoàn thiện kiểm thử 4 tầng trên `main` (`119/119` pytest pass sau merge cuối với `98%` statement coverage; `115/115` pytest `99%` và `23/23` Newman trên Docker PostgreSQL 15 ở mốc `v1.0.0`; `19.851` request `load_test.py` `0,00%` lỗi kèm `tests/perf/locustfile.py` trên Locust `2.48.0` Web UI `:8089`). Bổ sung giám sát live bằng Prometheus (`:9090`, `/metrics` đa worker) và Grafana (`:3001`, dashboard 7 panel Golden Signals). Triển khai `/api/v2/movies` kèm RFC 8594 headers trên `v1`, `consumer_v1_vs_v2.py` và bộ tài liệu Security, Performance, Lifecycle, DX. | Chưa có Playwright E2E tự động, chưa chạy DAST (OWASP ZAP), Alertmanager/Loki production và chưa thử tải ở quy mô `> 10.000` phim hoặc chaos test ngắt kết nối DB. |

## 2. Bằng chứng chất lượng tuần 15

1. **Kiểm thử tự động và coverage ([`w15-test-report.md`](evidence/w15-test-report.md), [`w15-main-040c2bf-pytest.txt`](evidence/w15-main-040c2bf-pytest.txt)):**
   - Sau merge cuối trên `main@040c2bf` (đã tích hợp `test_ai_story_and_ending.py`): `119/119` pytest pass trong `52,32s` với tổng statement coverage đạt `98%` (`2.326` statements, `35` missed).
   - Ở mốc kiểm thử release Docker PostgreSQL 15 ([`w15-docker-release-check.txt`](evidence/w15-docker-release-check.txt)): `115/115` pytest pass (`34,53s`, `99%` coverage), Newman trên PostgreSQL 15 đạt `23/23` requests (`40/40` assertions, trung bình `54 ms`), `@redocly/cli lint openapi/openapi.yaml` đạt `0` lỗi.
2. **Đánh giá hiệu năng, Locust và tối ưu bottleneck ([`w15-performance-evidence.md`](evidence/w15-performance-evidence.md), [`locustfile.py`](../tests/perf/locustfile.py)):**
   - Kịch bản `tests/perf/load_test.py` chạy 4 mức tải (`1`, `10`, `25`, `50` VUs x `30s/mức` + `2s` warmup, `seed=42`) trên danh mục `100` phim công khai (`7.658` request Baseline và `12.193` request Optimized, tỷ lệ lỗi `0,00%`). Nhóm đồng thời bổ sung `tests/perf/locustfile.py` (Locust `2.48.0` Web UI tại `:8089`, tỷ trọng `25/20/20/15/10/10`) đã kiểm chứng `0,00%` lỗi trên Docker backend để trình diễn đồ thị tải theo thời gian thực.
   - Điểm nghẽn ở Baseline là hàm `_fit_tfidf_matrix()` dựng lại `TfidfVectorizer(ngram_range=(1, 2)).fit_transform()` theo từng HTTP request và giữ Python GIL. Sau khi thay bằng In-Memory Versioned TF-IDF Cache (`RLock` single-flight + invalidation qua Admin CRUD + DB catalog signature + TTL), thông lượng ở `10` VUs tăng từ `74,30` lên `130,09` RPS (`+75,1%`), ở `50` VUs tăng từ `67,53` lên `119,10` RPS (`+76,4%`). Độ trễ AI p95 ở `10` VUs giảm từ `387,74` xuống `86,09 ms` (`-77,8%`), ở `50` VUs giảm từ `1.592,51` xuống `810,74 ms` (`-49,1%`).
3. **Đánh giá bảo mật ([`w15-security-review.md`](security/w15-security-review.md)):**
   - Rà soát 4 lớp phòng vệ: Authentication (Bcrypt 72-byte guard, JWT HS256 chặn `alg=none`, rate limit HTTP `429` theo IP trước bước hash mật khẩu), Authorization (RBAC đối chiếu role từ DB, Anti-IDOR qua `sub`, `404` hidden masking), Input Validation (`415`, `400`, `422`, ORM chống SQLi, `Path.resolve()` chống path traversal tại `/media/*`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, CORS production allowlist) và Redaction (`[REDACTED]` mật khẩu/JWT trong log JSON gắn `X-Trace-Id`).
   - Kiểm chứng đồng thời bởi 11 kịch bản trong `tests/pytest/test_security_w15.py` và demo `429` trực tiếp qua 2 worker Gunicorn trong Docker.
4. **Quản lý vòng đời API, DX và Giám sát Prometheus/Grafana ([`api-lifecycle-and-migration.md`](lifecycle/api-lifecycle-and-migration.md), [`developer-experience-guide.md`](api/developer-experience-guide.md), [`metrics.py`](../backend/app/metrics.py)):**
   - Chạy song song `/api/v1` và `/api/v2/movies` (`openapi/openapi-v2-preview.yaml`), gắn header RFC 8594 (`Deprecation: true`, `Sunset`, `Link`) trên `/api/v1/movies` và kiểm chứng breaking change qua `tests/demo/consumer_v1_vs_v2.py` (consumer v1 đọc `streamUrl` phẳng gặp `KeyError` khi trỏ nhầm sang cấu trúc `playback.streamUrl` và `pagination.nextCursor` của v2).
   - Bổ sung hệ thống giám sát trực tiếp bằng [`backend/app/metrics.py`](../backend/app/metrics.py) (xuất `/metrics` tổng hợp đa worker Gunicorn), [`monitoring/prometheus.yml`](../monitoring/prometheus.yml) (`mnp-prometheus` cổng `9090`, scrape `5s`) và Grafana `11.3.0` (`mnp-grafana` cổng `3001`) tự nạp dashboard `MNP API Observability (Golden Signals)` theo dõi RPS, `p50`/`p95` ms, tỷ lệ lỗi `5xx` và số lần chặn `429`.

## 3. Công việc tuần 15, đóng góp Git và phân công hỏi đáp

| Thành viên | Nhánh Git tuần 15 | Nhiệm vụ chính và bằng chứng | Commits W11-15 (`main@040c2bf`) | Phần kỹ thuật phụ trách khi Q&A |
| :--- | :--- | :--- | :---: | :--- |
| Mạnh (`Manh Tran`) | `feat/w15-lifecycle-dx-v2` + media/AI Studio | Triển khai `GET /api/v2/movies`, header RFC 8594 trên `v1`, `consumer_v1_vs_v2.py`, [`api-lifecycle-and-migration.md`](lifecycle/api-lifecycle-and-migration.md), [`developer-experience-guide.md`](api/developer-experience-guide.md); hoàn thiện poster thật `.webp`, full `Sintel` MP4 (`14:48`) và AI Story/Ending Studio trên `main`. | `19` (+ `9` merges) | Versioning `v1 -> v2`, breaking change, DX Quickstart, frontend React, video HTTP `206` và AI Ending Studio. |
| Nguyên (`ngynkybyrd`) | `feat/w15-perf-test-report` | Xây dựng `tests/perf/load_test.py` đo 4 mức tải, cài Versioned TF-IDF Cache với auto-invalidation (`79efd7d`), 6 test cache (`test_tfidf_cache.py`), báo cáo [`w15-performance-evidence.md`](evidence/w15-performance-evidence.md) và [`w15-test-report.md`](evidence/w15-test-report.md). | `18` (+ `1` merge) | Load test, bottleneck GIL/TF-IDF, cache invalidation, coverage `98-99%` và phần chưa kiểm thử. |
| QPhong (`Fmong`) | `feat/w15-security-rate-limit` | Cài IP rate limit `429` trên `/auth/login` và `/auth/register`, security headers, siết CORS production, 11 test `test_security_w15.py` và báo cáo [`w15-security-review.md`](security/w15-security-review.md). | `17` (`0` merge) | Bảo mật 4 lớp, rate limiting trước Bcrypt, Anti-IDOR `sub`, path traversal `/media/*`, redaction log. |
| TPhong (`tunpogaz`) | `feat/w15-release-report-slides` | Tổng hợp [`CHANGELOG.md`](../CHANGELOG.md), cập nhật [`README.md`](../README.md), kịch bản demo [`demo-script-w15.md`](demo/demo-script-w15.md), báo cáo tuần 15, nghiệm thu Docker sạch và Newman PostgreSQL 15 ([`w15-docker-release-check.txt`](evidence/w15-docker-release-check.txt)), gắn tag `v1.0.0`. | `15` (+ `8` merges) | Quy trình Docker Compose, release `v1.0.0`, điều phối demo 10 phút và kiểm chứng E2E PostgreSQL 15. |

*Ghi chú số liệu Git:* Đếm bằng `git shortlog -sn --no-merges --since=2026-11-23 main` để loại trừ các commit bài tập khởi động đầu kỳ (`old_exercise/`).

## 4. Việc chưa xong, vấn đề cần hỗ trợ, bài học rút ra và checklist nộp bài

- **Việc chưa xong và phần mở rộng sau môn học:** Để dùng Gemini thật trên Docker thay cho `local-narrative-engine`, cần thêm `GEMINI_API_KEY` vào tệp `.env` trước khi chạy `docker compose up -d backend`. Các hạng mục ngoài phạm vi MVP gồm Redis cho rate limit/cache đa worker, Alertmanager + Loki cho log tập trung, Refresh Token rotation, Playwright E2E và DAST (OWASP ZAP) được ghi nhận làm hướng phát triển tiếp theo.
- **Vấn đề cần hỗ trợ:** Xin ý kiến giảng viên đánh giá phần phân tích đánh đổi kiến trúc Modular Monolith 4 lớp (giữ đồng bộ trong 1 container để bỏ độ trễ mạng nhưng tách module sẵn cho `v2` và AI) cũng như kịch bản chuyển đổi `v1 -> v2` có đủ rõ cho phía consumer hay chưa.
- **Bài học rút ra:** Viết và kiểm tra file OpenAPI (`@redocly/cli`) trước khi chia nhánh giúp 4 thành viên nối backend, frontend và Postman collection với ít xung đột tích hợp. Việc đo tải bằng kịch bản lặp lại được cũng giúp tìm đúng điểm nghẽn (GIL khi gọi `fit_transform()` lặp lại) và đo được mức cải thiện sau tối ưu.

### Checklist 7 sản phẩm bắt buộc (mục B)

1. **Final release:** Mã nguồn `main` (`040c2bf`, mốc tag `v1.0.0`), [`CHANGELOG.md`](../CHANGELOG.md), [`README.md`](../README.md) và [`w15-docker-release-check.txt`](evidence/w15-docker-release-check.txt).
2. **API docs:** [`openapi/openapi.yaml`](../openapi/openapi.yaml), [`openapi/openapi-v2-preview.yaml`](../openapi/openapi-v2-preview.yaml), [`docs/api/developer-experience-guide.md`](api/developer-experience-guide.md).
3. **Test report:** [`docs/evidence/w15-test-report.md`](evidence/w15-test-report.md), [`docs/evidence/w15-pytest-coverage-report.txt`](evidence/w15-pytest-coverage-report.txt), [`docs/evidence/w15-main-040c2bf-pytest.txt`](evidence/w15-main-040c2bf-pytest.txt), [`docs/evidence/w15-newman-postgres-report.txt`](evidence/w15-newman-postgres-report.txt), [`docs/security/w15-security-review.md`](security/w15-security-review.md).
4. **Performance evidence:** [`tests/perf/load_test.py`](../tests/perf/load_test.py), [`docs/evidence/w15-performance-evidence.md`](evidence/w15-performance-evidence.md).
5. **Lifecycle plan:** [`docs/lifecycle/api-lifecycle-and-migration.md`](lifecycle/api-lifecycle-and-migration.md), [`backend/app/api/movies_v2.py`](../backend/app/api/movies_v2.py), [`tests/demo/consumer_v1_vs_v2.py`](../tests/demo/consumer_v1_vs_v2.py).
6. **Báo cáo cuối kỳ:** [`docs/progress-week15.md`](progress-week15.md).
7. **Thuyết trình (8-12 slides):** Bộ slide bảo vệ Final Defense giai đoạn 2.

## 5. Minh chứng trực quan (Swagger UI, Locust và Grafana)

1. **Kiểm chứng vòng đời RFC 8594 trên Swagger UI (`/docs`):** Thực thi `GET /api/v1/movies` trả mã `200`, kèm đầy đủ header `deprecation: true`, `sunset: Wed, 30 Jun 2027 23:59:59 GMT`, `link: </api/v2/movies>; rel="successor-version"` và `x-trace-id`.

   ![Swagger UI GET /movies với header RFC 8594](evidence/images/w15-swagger-deprecation.png)

2. **Kiểm thử tải trực tiếp bằng Locust (`20` users, `0%` lỗi):** Giao diện `http://127.0.0.1:8089` chạy trực tiếp vào `http://backend:5000` đạt `76` RPS với biểu đồ `50th`/`95th percentile` ổn định.

   ![Locust Web UI đang chạy 20 users không lỗi](evidence/images/w15-locust-live.png)

3. **Giám sát thời gian thực trên Grafana (`Golden Signals`):** Bảng điều khiển `MNP API Observability` nhận dữ liệu từ Prometheus (`/metrics` đa worker) với thông lượng `20,16 req/s`, độ trễ `p95 = 22,5 ms` / `p50 = 8,0 ms` và `0` lỗi `5xx`.

   ![Grafana Golden Signals dashboard cập nhật từ Prometheus](evidence/images/w15-grafana-golden-signals.png)
