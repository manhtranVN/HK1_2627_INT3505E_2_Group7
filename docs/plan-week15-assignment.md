# Kế hoạch phân công tuần 15: Đảm bảo chất lượng và bảo vệ dự án (Final Defense, giai đoạn 2)

**Dự án:** MNP (Movie Navigator Promax) | **Môn học:** INT3505E (Nhóm 7)  
**Mốc đánh giá:** Tuần 15, Final Defense (giai đoạn 2) | **Mã nguồn nền:** `main` (`cd66f22`, đã tích hợp đủ 4 nhánh tuần 14)  
**Mục tiêu chính:** Chứng minh chất lượng API về kiểm thử, bảo mật, hiệu năng và quản lý vòng đời; hoàn thiện tài liệu để developer sử dụng được API như một sản phẩm hoàn chỉnh; tổng kết minh bạch đóng góp cá nhân. Thay vì lặp lại demo tuần 14, buổi bảo vệ dành phần lớn thời gian cho bằng chứng chất lượng và các tình huống chạy trực tiếp có thể tái hiện.

## 1. Phân chia vai trò tổng quát (4 thành viên)

| Thành viên | Trọng tâm chính (mục A và B tuần 15) | Nhánh Git đề xuất | Sản phẩm bắt buộc sở hữu chính |
| :--- | :--- | :--- | :--- |
| **QPhong** | Security review, rate limiting (`429`) và security headers (mục A.2) | `feat/w15-security-rate-limit` | Security automated tests, `w15-security-review.md` |
| **Nguyên** | Performance/load testing, tối ưu bottleneck AI cache và test report tổng hợp (mục A.1) | `feat/w15-perf-test-report` | Load test runner (`k6`/Python), `w15-performance-evidence.md`, `w15-test-report.md` |
| **Mạnh** | Quản lý vòng đời API (`v1 -> v2`), demo breaking change và API as a Product / DX (mục A.3, A.4) | `feat/w15-lifecycle-dx-v2` | `api-lifecycle-and-migration.md`, `developer-experience-guide.md`, endpoint `/api/v2` + Deprecation headers |
| **TPhong** | Final release (`v1.0.0`), tổng kết đóng góp cá nhân, demo giai đoạn 2 và slide bảo vệ (8-12 slides) (mục A.5, B, C, E) | `feat/w15-release-report-slides` | Tag release `v1.0.0`, `CHANGELOG.md`, `demo-script-w15.md`, báo cáo cuối kỳ (1-2 trang), deck 8-12 slides |

> **Lưu ý Git trước khi bắt đầu:** Nhánh `origin/main` hiện đã có thêm 3 commit mới nhất đến `cd66f22` (`docs(w14): add Docker full-stack verification evidence`). Tất cả thành viên cần chạy `git fetch origin` và tách nhánh mới từ `origin/main` để tránh code đè lên nhánh tuần 14 cũ.

## 2. Nhiệm vụ chi tiết từng thành viên

### A. QPhong: Security review, rate limiting và security tests (`feat/w15-security-rate-limit`)

1. **Triển khai rate limiting và security HTTP headers (`backend/app/`):**
   - Bổ sung middleware/decorator giới hạn tần suất request trên các endpoint nhạy cảm: `POST /api/v1/auth/login`, `POST /api/v1/auth/register` (ngưỡng mặc định `10 req/phút/IP`, cấu hình qua `.env`: `RATE_LIMIT_ENABLED`, `RATE_LIMIT_AUTH_MAX`, `RATE_LIMIT_WINDOW_SECONDS`), kèm header `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After` và trả chuẩn RFC 7807 `429 Too Many Requests` (`errorCode: RATE_LIMIT_EXCEEDED`, đồng bộ `traceId` trong `logging_middleware.py`).
   - Bổ sung security response headers trên Flask/Nginx (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) và tách cấu hình `CORS_ORIGINS` chặt hơn cho môi trường production so với `*` ở dev.
2. **Bổ sung security và untested-edge automated tests (`tests/pytest/test_security_w15.py`):**
   - Kiểm chứng kích hoạt `429` khi gọi vượt ngưỡng `/auth/login` và reset sau khi hết cửa sổ thời gian; kiểm tra các route `/health` hoặc read catalog thông thường không bị chặn nhầm.
   - Bổ sung test phủ thêm các nhánh chưa kiểm thử ở tuần 14 trong `health.py`, `media.py`, `logging_middleware.py` và minh họa đủ kịch bản tấn công: JWT giả/hết hạn (`401`), leo quyền đăng ký `role=admin`, user thường gọi `/admin` (`403`), Anti-IDOR chéo User A/B, path traversal `/media/..` (`404`), payload JSON dị dạng (`415`, `400`, `422`), `userId` thừa (`422`).
3. **Báo cáo Security Review (`docs/security/w15-security-review.md`):**
   - Đánh giá chi tiết 4 lớp bảo mật: Authentication (JWT HS256 + Bcrypt 72-byte guard), Authorization (RBAC + Anti-IDOR từ `sub` + `404` hidden masking), Input Validation (`validators.py`, `additionalProperties: false`) và bảo vệ thông tin nhạy cảm (`sanitize_log_payload()` `[REDACTED]`, không lộ `password_hash`/`video_path`).
   - Tổng hợp bảng rủi ro còn lại và khuyến nghị (ví dụ: rate limit in-memory chưa đồng bộ nếu chạy nhiều worker Gunicorn nên cần Redis; chưa có Refresh Token rotation và token blacklist/revocation khi user đổi mật khẩu hoặc logout).

### B. Nguyên: Performance/load testing, cải tiến bottleneck và test report tổng hợp (`feat/w15-perf-test-report`)

1. **Xây dựng bộ load test có điều kiện thực nghiệm rõ ràng (`tests/perf/`):**
   - Viết kịch bản load test tái hiện được bằng Python (`concurrent.futures` / `locust` hoặc `k6`, ưu tiên script Python chạy không cần cài tool nặng để mọi máy trong nhóm và giảng viên đều chạy thử trực tiếp được tại lớp).
   - Thiết lập điều kiện thử nghiệm minh bạch: môi trường Docker Compose 4 containers (`db`, `backend`, `frontend`, `swagger-ui`), kịch bản tải đa mức Concurrent Users (`1`, `10`, `25`, `50` VUs), thời lượng `30s` mỗi mức, workload mix thực tế: `45% GET /movies` + `GET /movies/{id}`, `20% GET /movies/{id}/similar`, `15% GET /me/recommendations`, `10% PUT /me/watch-progress/{id}`, `10% GET /media/* (Range: bytes=0-65535)`.
2. **Tìm bottleneck thực tế và cải tiến (`backend/app/services/recommendation_service.py`):**
   - **Đo Baseline (trước tối ưu):** Khi danh mục mở rộng (seed hoặc script tạo thêm 60-100 phim trong DB test tải) và 25-50 người dùng gọi đồng thời `/similar` cùng `/me/recommendations`, hàm `_fit_tfidf_matrix()` hiện tại dựng lại toàn bộ `TfidfVectorizer(ngram_range=(1, 2)).fit_transform()` trên mỗi HTTP request, làm tăng CPU và latency `p95`.
   - **Giải pháp cải tiến:** Bổ sung In-Memory Versioned TF-IDF Cache (cache ma trận TF-IDF và danh sách phim published kèm `catalog_version` hoặc `ttl_seconds`, tự động invalidate ngay khi Admin gọi `POST/PATCH/DELETE /movies` hoặc `POST /genres`).
   - **Đo lại sau tối ưu** trên cùng workload và cấu hình Docker để chứng minh mức cải thiện `p50`, `p95`, `Throughput (req/s)` và `Error rate`.
3. **Hai tài liệu đầu ra chuyên sâu (`docs/evidence/`):**
   - **`docs/evidence/w15-performance-evidence.md`:** Ghi đầy đủ cấu hình phần cứng/Docker, thông số workload, bảng số liệu Before và After (`p50`, `p95`, `max`, `RPS`, `error %`), phân tích bottleneck TF-IDF + kết nối DB và hướng mở rộng (`pgvector` / Redis cache khi `> 10.000` phim).
   - **`docs/evidence/w15-test-report.md`:** Tổng hợp 4 tầng kiểm thử (Functional, Integration, Security, Performance): tổng số test pytest + Newman (cập nhật log Newman trên Docker PostgreSQL 15 sau merge cuối), phần trăm statement coverage và mục riêng phân tích trung thực những phần chưa kiểm thử (multi-container load balancer, browser stress test 1.000 tab cùng lúc, DB failover mid-transaction, token revocation).

### C. Mạnh: Quản lý vòng đời API (`v1 -> v2`), breaking-change demo và API as a Product / DX (`feat/w15-lifecycle-dx-v2`)

1. **Kịch bản thực thi thay đổi vòng đời `v1 -> v2` để demo trực tiếp (`backend/` và `openapi/`):**
   - Triển khai thực tế một kịch bản nâng cấp phiên bản cho mục C (*minh họa một thay đổi API ảnh hưởng tới consumer*):
     - Giữ nguyên toàn bộ 21 endpoints `/api/v1/*` hoạt động bình thường để duy trì backward compatibility, nhưng riêng `GET /api/v1/movies` (hoặc `/api/v1/me/recommendations`) phát thêm header chuẩn thông báo vòng đời RFC 8594 / Deprecation: `Deprecation: true`, `Sunset: Wed, 30 Jun 2027 23:59:59 GMT`, `Link: </api/v2/movies>; rel="successor-version"`.
     - Bổ sung endpoint `GET /api/v2/movies` (và mô tả tương ứng trong `openapi/openapi-v2-preview.yaml` + `openapi/openapi.yaml` không gây lỗi Redocly) thay đổi cấu trúc phản hồi (breaking change có chủ đích): đóng gói trường phát video thành object `playback: { streamUrl, rangeSupported }` thay cho `streamUrl` phẳng ở root và đổi metadata phân trang từ `PageMeta` sang `cursor / nextCursor / hasMore` (hoặc bổ sung `apiVersion: "2.0.0"`).
     - Viết script minh họa `tests/demo/consumer_v1_vs_v2.py` (kèm cảnh báo tương thích hoặc card Demo Lifecycle trên frontend/CLI) cho thấy một consumer v1 cũ đọc trực tiếp `item["streamUrl"]` sẽ gặp lỗi `KeyError` khi trỏ sang `v2` nếu không đọc header `Deprecation`/`Sunset` và migrate đúng theo đặc tả v2.
2. **Tài liệu quản lý vòng đời API (`docs/lifecycle/api-lifecycle-and-migration.md`):**
   - Quy ước đánh số phiên bản (URI versioning `/api/v1` -> `/api/v2` và Semantic Versioning `1.0.0` trên OpenAPI/artifact).
   - Tiêu chí phân loại non-breaking (backward-compatible) và breaking changes.
   - Quy trình chuyển đổi `v1 -> v2`: giai đoạn dual-run song song -> phát header `Deprecation`/`Sunset` -> kênh thông báo consumer (changelog, developer portal, email/webhook) -> tắt `v1` (`410 Gone`).
   - Quy trình release (Git tag + CI gate), vận hành/monitoring (`traceId` + `/health` + p95), khắc phục sự cố (incident runbook) và bảo trì sau triển khai.
3. **Tài liệu API as a Product và Developer Experience (`docs/api/developer-experience-guide.md` + `README.md`):**
   - **Giá trị cho consumer và success metrics (SLIs/SLOs):** 3 nhóm consumer (React Web, Admin Studio, đối tác/ứng dụng bên thứ ba), giá trị chính (tìm kiếm, phát `206` và AI cá nhân hóa có giải thích), cùng bộ KPI đo lường sản phẩm API (`TTFC < 5 phút`, `Availability >= 99,5%`, `p95 < 100 ms`, `5xx < 0,5%`).
   - **Quickstart guide 5 phút:** Cài đặt, lấy JWT qua `POST /auth/login`, đính kèm `Authorization: Bearer <token>`, bảng tra cứu nhanh 21 operations, ví dụ request/response thành công và lỗi RFC 7807.
   - **1 workflow tích hợp hoàn chỉnh (`curl` + Python/JS snippet):** Register -> Login -> Set Genre Preferences -> Ghi Watch Progress/Rating -> Gọi AI Recommendations -> Stream HTTP 206.
   - **Đề xuất hướng phát triển và mô hình cung cấp dịch vụ (Public API Tiers):** Gói Free/Community (Catalog + Similar, `60 req/phút`), gói Partner Pro (Personal AI + Webhooks + SLA riêng), hướng nâng cấp lên Vector DB và HLS CDN.

### D. TPhong: Final release, tổng kết đóng góp, demo giai đoạn 2 và slide bảo vệ (`feat/w15-release-report-slides`)

1. **Đóng gói final release (`CHANGELOG.md`, `README.md` và Git tag `v1.0.0`):**
   - Tạo `CHANGELOG.md` tổng hợp tiến hóa từ tuần 11 -> tuần 15 (`v0.1` OpenAPI -> `v0.9` MVP W13 -> `v1.0.0` Final Release W15).
   - Sau khi 3 nhánh trên merge sạch vào `main`, kiểm tra cài đặt từ đầu bằng `docker compose down -v && docker compose up -d --build`, gắn Git tag `v1.0.0` và tạo GitHub Release kèm ghi chú cài đặt cùng link bằng chứng.
2. **Kịch bản demo bảo vệ giai đoạn 2 (`docs/demo/demo-script-w15.md`):**
   - Gói gọn theo mục C thay vì lặp lại demo tuần 14:
     - **Phút 0-2:** Demo nhanh luồng nghiệp vụ ổn định trên frontend `:3000` (tìm kiếm -> phát `206` -> gợi ý AI -> Admin).
     - **Phút 2-4:** Trình bày báo cáo automated tests (`pytest`, Newman, coverage) và chạy trực tiếp phần kiểm thử.
     - **Phút 4-7:** Chạy kịch bản hiệu năng trực tiếp (`tests/perf/load_test.py` trước/sau cache) và kịch bản bảo mật (test rate limit `429`, Anti-IDOR `422`/`404` và `403` khớp `traceId` log JSON).
     - **Phút 7-9:** Chạy kịch bản vòng đời API (`GET /api/v1/movies` có `Deprecation` & `Sunset` headers -> chạy consumer v1 đối chiếu breaking change trên `/api/v2/movies`).
3. **Báo cáo cuối kỳ và tiến độ tuần 15 (`docs/final-report-w15.md` + `docs/progress-week15.md`):**
   - Bản 1-2 trang theo chuẩn mục E đồng thời bao quát đủ mục A.5 và B (báo cáo cuối kỳ):
     - Bảng so sánh yêu cầu ban đầu / MVP tuần 12 với kết quả thực tế tuần 15 và các hạn chế còn lại.
     - Thống kê lịch sử thay đổi, đóng góp Git (`commits`, `branches`, `PRs`, `code reviews`, `issues/bug-fixes`) theo từng cá nhân (`Mạnh`, `QPhong`, `TPhong`, `Nguyên`) kèm bảng phân công hỏi đáp khi bảo vệ.
     - Việc đã làm kèm bằng chứng, việc chưa xong (nếu có), vấn đề cần hỗ trợ, bài học rút ra.
4. **Bộ slide thuyết trình bảo vệ cuối kỳ (8-12 slides, khuyến nghị 11 slides):**
   - Cơ cấu đề xuất: (1) Bìa Final Defense, (2) So sánh MVP đã chốt với kết quả cuối và kiến trúc tổng thể, (3) Tổng kết automated tests và coverage (kèm phần chưa kiểm thử), (4) Đánh giá hiệu năng: workload, `p50/p95`, bottleneck AI cache và kết quả tối ưu, (5) Security review: Auth/Anti-IDOR/Validation, (6) Rate limiting (`429`), logging (`traceId`) và bảng rủi ro/khuyến nghị, (7) Quản lý vòng đời API: versioning và kịch bản `v1 -> v2`, (8) Quy trình release, monitoring và khắc phục sự cố, (9) API as a Product, DX quickstart và mô hình dịch vụ, (10) Lịch sử phát triển, đóng góp kỹ thuật và bài học rút ra, (11) Kịch bản demo chất lượng và tổng kết bảo vệ.

## 3. Checklist 7 sản phẩm bắt buộc phải nộp (mục B đề bài)

| # | Sản phẩm bắt buộc | Yêu cầu cụ thể theo đề bài tuần 15 | Phụ trách chính | Tệp / Vị trí nộp |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **Final release** | Mã nguồn gắn release/tag (`v1.0.0`), `CHANGELOG.md`, hướng dẫn cài đặt sạch | TPhong (+ cả nhóm) | Git Tag `v1.0.0`, `README.md`, `CHANGELOG.md` |
| 2 | **API docs** | OpenAPI 3.0.3 + v2 preview, Quickstart 5 phút, ví dụ request/response, Auth và workflow tích hợp | Mạnh | `openapi/`, `docs/api/developer-experience-guide.md` |
| 3 | **Test report** | Functional, Integration, Security và Performance kèm phân tích phần chưa kiểm thử | Nguyên (tổng hợp), QPhong (Security) | `docs/evidence/w15-test-report.md`, `docs/security/w15-security-review.md` |
| 4 | **Performance evidence** | Workload, cấu hình, số concurrent users, `p50/p95`, RPS, error rate, bottleneck và cải tiến | Nguyên | `tests/perf/`, `docs/evidence/w15-performance-evidence.md` |
| 5 | **Lifecycle plan** | Versioning, backward compatibility vs breaking changes, deprecation, migration `v1 -> v2`, vận hành | Mạnh | `docs/lifecycle/api-lifecycle-and-migration.md`, `/api/v2/movies` |
| 6 | **Báo cáo cuối kỳ** | 1-2 trang (mục E + A.5): tổng kết kỹ thuật, hạn chế, bài học và đóng góp Git/PR/review cá nhân | TPhong (+ cả nhóm xác nhận) | `docs/progress-week15.md` / `docs/final-report-w15.md` |
| 7 | **Thuyết trình** | 8-12 slides phục vụ bảo vệ Final Defense (tập trung chất lượng, không lặp lại tuần 14) | TPhong chủ trì + Mạnh hỗ trợ `ppt-master` | File `.pptx` tuần 15 |

## 4. Thứ tự thực hiện và merge lên `main` (đề xuất lịch 5-6 ngày)

1. **Ngày 1-2 (code và đo kiểm chính, song song 3 nhánh backend/docs):**
   - QPhong triển khai rate limit `429` + security headers + `test_security_w15.py` (`feat/w15-security-rate-limit`).
   - Mạnh triển khai `/api/v2/movies` + RFC 8594 headers trên `/api/v1/movies` + tài liệu Lifecycle và DX (`feat/w15-lifecycle-dx-v2`).
   - Nguyên viết `tests/perf/load_test.py` đo Baseline hiệu năng trước khi tối ưu (`feat/w15-perf-test-report`).
2. **Ngày 3 (tối ưu AI cache và chốt nhánh code lên `main`):**
   - Merge nhánh QPhong và Mạnh trước để có bản code hoàn chỉnh -> Nguyên đo lại performance sau tối ưu TF-IDF Cache trên stack tổng hợp -> xuất `w15-performance-evidence.md`, `w15-test-report.md` và log Newman PostgreSQL 15 cuối cùng -> merge nhánh Nguyên lên `main`.
3. **Ngày 4-5 (release tag, báo cáo cuối kỳ và slide 8-12 trang):**
   - TPhong kiểm tra `docker compose down -v && up -d --build` sạch từ đầu, gắn tag `v1.0.0`, viết `CHANGELOG.md`, `demo-script-w15.md`, `final-report-w15.md` và chốt bộ slide 11 trang.
4. **Trước buổi bảo vệ (tổng duyệt 10 phút theo mục C):**
   - Mỗi thành viên chạy thử trực tiếp phần mình phụ trách (QPhong: `429` + `403/404` security trace; Nguyên: `load_test.py` + `pytest`; Mạnh: `v1 -> v2` breaking change và Developer Quickstart; TPhong: điều phối luồng chính và fallback).
