# KẾ HOẠCH PHÂN CÔNG TUẦN 15 — BẢO ĐẢM CHẤT LƯỢNG & BẢO VỆ DỰ ÁN (FINAL DEFENSE – GIAI ĐOẠN 2)

**Dự án:** MNP — Movie Navigator Promax | **Môn học:** INT3505E (Nhóm 7)  
**Mốc đánh giá:** Tuần 15 — Final Defense (Giai đoạn 2) | **Cơ sở mã nguồn hiện tại:** `main` (`cd66f22`, đã tích hợp đủ 4 nhánh Tuần 14)  
**Mục tiêu cốt lõi:** Chứng minh chất lượng API về kiểm thử, bảo mật, hiệu năng và quản lý vòng đời; hoàn thiện tài liệu biến API thành một sản phẩm hoàn chỉnh cho developer sử dụng; tổng kết minh bạch đóng góp cá nhân. **Không chỉ lặp lại demo Tuần 14**, mà dành phần lớn thời gian cho bằng chứng chất lượng và tình huống live có thể tái hiện.

---

## 1. Phân chia Vai trò Tổng quát (4 Thành viên)

| Thành viên | Trọng tâm chính (Mục A & B Tuần 15) | Nhánh Git đề xuất | Sản phẩm Bắt buộc sở hữu chính |
| :--- | :--- | :--- | :--- |
| **QPhong** | **Security Review, Rate Limiting (`429`) & Security Headers** (Mục A.2) | `feat/w15-security-rate-limit` | Security Automated Tests, `w15-security-review.md` |
| **Nguyên** | **Performance / Load Testing, Tối ưu Bottleneck AI Cache & Test Report Tổng hợp** (Mục A.1) | `feat/w15-perf-test-report` | Load test runner (`k6`/Python), `w15-performance-evidence.md`, `w15-test-report.md` |
| **Mạnh** | **Quản lý Vòng đời API (`v1 -> v2`), Breaking-Change Demo & API as a Product / DX** (Mục A.3, A.4) | `feat/w15-lifecycle-dx-v2` | `api-lifecycle-and-migration.md`, `developer-experience-guide.md`, endpoint `/api/v2` + Deprecation headers |
| **TPhong** | **Final Release (`v1.0.0`), Tổng kết Đóng góp Cá nhân, Demo Giai đoạn 2 & Slide Bảo vệ (8–12 slides)** (Mục A.5, B, C, E) | `feat/w15-release-report-slides` | Tag release `v1.0.0`, `CHANGELOG.md`, `demo-script-w15.md`, Báo cáo cuối kỳ (1–2 trang), Deck 8–12 slides |

> **Lưu ý Git trước khi bắt đầu:** Nhánh `origin/main` hiện đã có thêm 3 commit mới nhất đến `cd66f22` (`docs(w14): add Docker full-stack verification evidence`). Tất cả thành viên cần chạy `git fetch origin` và tách nhánh mới từ `origin/main` (tránh code đè trên nhánh Tuần 14 cũ).

---

## 2. Nhiệm vụ Chi tiết Từng Thành viên

### A. QPhong — Security Review, Rate Limiting & Security Tests (`feat/w15-security-rate-limit`)

1. **Triển khai Rate Limiting & Security HTTP Headers (`backend/app/`):**
   - Bổ sung middleware/decorator giới hạn tần suất request (**Rate Limiting**) trên các endpoint nhạy cảm: `POST /api/v1/auth/login`, `POST /api/v1/auth/register` (ví dụ ngưỡng mặc định `10 req/phút/IP`, có thể cấu hình qua `.env`: `RATE_LIMIT_ENABLED`, `RATE_LIMIT_AUTH_MAX`, `RATE_LIMIT_WINDOW_SECONDS`), kèm header `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After` và trả chuẩn **RFC 7807 `429 Too Many Requests`** (`errorCode: RATE_LIMIT_EXCEEDED`, đồng bộ `traceId` trong `logging_middleware.py`).
   - Bổ sung **Security Response Headers** trên response Flask/Nginx (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) và tách cấu hình `CORS_ORIGINS` chặt chẽ hơn cho production so với `*` ở dev.
2. **Bổ sung Security & Untested-Edge Automated Tests (`tests/pytest/test_security_w15.py`):**
   - Kiểm chứng kích hoạt `429` khi gọi vượt ngưỡng `/auth/login` và reset sau khi hết cửa sổ thời gian; đảm bảo các route `/health` hoặc read catalog thông thường không bị chặn nhầm.
   - Bổ sung test phủ thêm các nhánh chưa được kiểm thử ở Tuần 14 trong `health.py`, `media.py`, `logging_middleware.py` và minh họa đủ kịch bản tấn công: JWT giả/hết hạn (`401`), leo quyền đăng ký `role=admin`, user thường gọi `/admin` (`403`), Anti-IDOR chéo User A/B, path traversal `/media/..` (`404`), payload JSON dị dạng (`415`, `400`, `422`), `userId` thừa (`422`).
3. **Báo cáo Security Review (`docs/security/w15-security-review.md`):**
   - Đánh giá chi tiết 4 lớp bảo mật: Authentication (JWT HS256 + Bcrypt 72-byte guard), Authorization (RBAC + Anti-IDOR từ `sub` + `404` hidden masking), Input Validation (`validators.py`, `additionalProperties: false`), và Bảo vệ thông tin nhạy cảm (`sanitize_log_payload()` `[REDACTED]`, không lộ `password_hash`/`video_path`).
   - Tổng hợp **Bảng Rủi ro còn lại & Khuyến nghị** (VD: Rate limit in-memory chưa đồng bộ nếu chạy nhiều worker gunicorn -> cần Redis; chưa có Refresh Token rotation & Token blacklist/revocation khi user đổi mật khẩu/logout).

---

### B. Nguyên — Performance / Load Testing, Cải tiến Bottleneck & Test Report Tổng hợp (`feat/w15-perf-test-report`)

1. **Xây dựng Bộ Load Test Có Điều kiện Thực nghiệm Rõ ràng (`tests/perf/`):**
   - Viết kịch bản load test tái hiện được (bằng Python `concurrent.futures` / `locust` hoặc `k6` — ưu tiên script Python chạy không cần cài tool nặng để mọi máy trong nhóm và giảng viên đều chạy thử trực tiếp được tại lớp).
   - Thiết lập điều kiện thử nghiệm minh bạch: môi trường Docker Compose 4 containers (`db`, `backend`, `frontend`, `swagger-ui`), kịch bản tải đa mức **Concurrent Users (`1`, `10`, `25`, `50` VUs)**, thời lượng **30s mỗi mức**, **Workload mix** thực tế: `45% GET /movies` + `GET /movies/{id}`, `20% GET /movies/{id}/similar`, `15% GET /me/recommendations`, `10% PUT /me/watch-progress/{id}`, `10% GET /media/* (Range: bytes=0-65535)`.
2. **Tìm Bottleneck Thực tế & Cải tiến (`backend/app/services/recommendation_service.py`):**
   - **Đo Baseline (trước tối ưu):** Khi danh mục mở rộng (seed hoặc script tạo thêm 60–100 phim trong DB test tải) và 25–50 người dùng gọi đồng thời `/similar` + `/me/recommendations`, hàm `_fit_tfidf_matrix()` hiện tại dựng lại toàn bộ `TfidfVectorizer(ngram_range=(1, 2)).fit_transform()` trên mỗi HTTP request, làm tăng CPU và latency `p95`.
   - **Giải pháp cải tiến thực tế:** Bổ sung **In-Memory Versioned TF-IDF Cache** (cache ma trận TF-IDF + danh sách phim published kèm `catalog_version` hoặc `ttl_seconds`, tự động **invalidate** ngay khi Admin gọi `POST/PATCH/DELETE /movies` hoặc `POST /genres`).
   - **Đo lại After Optimization (sau tối ưu)** trên cùng workload và cấu hình Docker để chứng minh hiệu quả cải thiện **`p50`, `p95`, `Throughput (req/s)` và `Error rate`**.
3. **Hai Tài liệu Đầu ra Chuyên sâu (`docs/evidence/`):**
   - **`docs/evidence/w15-performance-evidence.md`:** Ghi đầy đủ cấu hình phần cứng/Docker, thông số workload, bảng số liệu Before vs After (`p50`, `p95`, `max`, `RPS`, `error %`), phân tích bottleneck TF-IDF + kết nối DB và hướng mở rộng (`pgvector` / Redis cache khi > 10k phim).
   - **`docs/evidence/w15-test-report.md`:** Tổng hợp 4 tầng kiểm thử (**Functional**, **Integration**, **Security**, **Performance**): tổng số test pytest + Newman (cập nhật log Newman trên Docker PostgreSQL 15 sau merge cuối), % statement coverage, và **mục riêng phân tích trung thực những phần chưa được kiểm thử** (multi-container load balancer, browser stress test 1000 tab cùng lúc, DB failover mid-transaction, token revocation).

---

### C. Mạnh — Quản lý Vòng đời API (`v1 -> v2`), Breaking-Change Demo & API as a Product / DX (`feat/w15-lifecycle-dx-v2`)

1. **Kịch bản Thực thi Thay đổi Vòng đời `v1 -> v2` có thể Demo Trực tiếp (`backend/` & `openapi/`):**
   - Triển khai thực tế một kịch bản nâng cấp phiên bản để chứng minh trực tiếp cho Mục C (*"minh họa một thay đổi API ảnh hưởng tới consumer"*):
     - Giữ nguyên toàn bộ 21 endpoints `/api/v1/*` hoạt động bình thường nhằm bảo đảm **backward compatibility**, nhưng riêng `GET /api/v1/movies` (hoặc `/api/v1/me/recommendations`) phát thêm header chuẩn thông báo vòng đời **RFC 8594 / Deprecation**:
       `Deprecation: true`, `Sunset: Wed, 30 Jun 2027 23:59:59 GMT`, `Link: </api/v2/movies>; rel="successor-version"`.
     - Bổ sung endpoint **`GET /api/v2/movies`** (và mô tả tương ứng trong `openapi/openapi-v2-preview.yaml` + `openapi/openapi.yaml` không gây lỗi Redocly) thay đổi cấu trúc phản hồi (breaking change có chủ đích): đóng gói trường phát video thành object `playback: { streamUrl, rangeSupported }` thay cho `streamUrl` phẳng ở root + đổi metadata phân trang từ `PageMeta` sang `cursor / nextCursor / hasMore` (hoặc bổ sung `apiVersion: "2.0.0"`).
     - Viết script minh họa **`tests/demo/consumer_v1_vs_v2.py`** (và hiển thị cảnh báo tương thích hoặc card Demo Lifecycle trên Frontend/CLI) cho thấy: một consumer v1 cũ đọc trực tiếp `item["streamUrl"]` sẽ gặp lỗi `KeyError` khi trỏ sang `v2` nếu không đọc header `Deprecation`/`Sunset` và migrate đúng hợp đồng v2!
2. **Tài liệu Quản lý Vòng đời API (`docs/lifecycle/api-lifecycle-and-migration.md`):**
   - Chiến lược đánh số phiên bản (**URI Versioning `/api/v1` -> `/api/v2` + Semantic Versioning `1.0.0`** trên OpenAPI/artifact).
   - Tiêu chí phân loại **Non-breaking (Backward-compatible)** vs **Breaking changes**.
   - Quy trình chuyển đổi `v1 -> v2`: Giai đoạn Dual-run song song -> Phát header `Deprecation`/`Sunset` -> Kênh thông báo consumer (Changelog, Developer Portal, Email/Webhook) -> Tắt `v1` (`410 Gone`).
   - Quy trình **Release (Git Tag + CI Gate), Vận hành/Monitoring (`traceId` + `/health` + p95), Khắc phục sự cố (Incident Runbook) & Bảo trì sau triển khai**.
3. **Tài liệu API as a Product & Developer Experience (`docs/api/developer-experience-guide.md` + `README.md`):**
   - **Giá trị cho Consumer & Success Metrics (SLIs/SLOs):** 3 nhóm consumer (React Web, Admin Studio, Đối tác/Ứng dụng thứ 3), giá trị cốt lõi (tìm kiếm + phát `206` + AI cá nhân hóa có giải thích), và bộ KPI đo lường thành công sản phẩm API (`TTFC < 5 phút`, `Availability >= 99.5%`, `p95 < 100 ms`, `5xx < 0.5%`).
   - **Quickstart Guide 5 phút:** Cài đặt, lấy JWT qua `POST /auth/login`, đính kèm `Authorization: Bearer <token>`, bảng tra cứu nhanh 21 operations, ví dụ Request/Response thành công & lỗi RFC 7807.
   - **1 Workflow Tích hợp Hoàn chỉnh (`curl` + Python/JS snippet):** *Register -> Login -> Set Genre Preferences -> Ghi Watch Progress/Rating -> Gọi AI Recommendations -> Stream HTTP 206*.
   - **Đề xuất hướng phát triển & Mô hình cung cấp dịch vụ (Public API Tiers):** Gói Free/Community (Catalog + Similar, `60 req/phút`), gói Partner Pro (Personal AI + Webhooks + SLA riêng), hướng nâng cấp lên Vector DB + HLS CDN.

---

### D. TPhong — Final Release, Tổng kết Đóng góp, Demo Giai đoạn 2 & Slide Bảo vệ (`feat/w15-release-report-slides`)

1. **Đóng gói `Final release` (`CHANGELOG.md`, `README.md` & Git Tag `v1.0.0`):**
   - Tạo **`CHANGELOG.md`** tổng hợp tiến hóa từ Tuần 11 -> Tuần 15 (`v0.1` OpenAPI -> `v0.9` MVP W13 -> `v1.0.0` Final Release W15).
   - Sau khi 3 nhánh trên merge sạch vào `main`, kiểm tra cài đặt từ đầu `docker compose down -v && docker compose up -d --build`, gắn **Git tag `v1.0.0`** (và tạo GitHub Release kèm ghi chú cài đặt + link bằng chứng).
2. **Kịch bản Demo Bảo vệ Giai đoạn 2 (`docs/demo/demo-script-w15.md`):**
   - Không lặp lại dài dòng demo Tuần 14 mà gói gọn theo đúng **Mục C**:
     - **Phút 0–2:** Demo nhanh luồng nghiệp vụ ổn định trên Frontend `:3000` (tìm kiếm -> phát `206` -> gợi ý AI -> Admin).
     - **Phút 2–4:** Trình bày báo cáo Automated Tests (`pytest`, Newman, Coverage) và chạy live phần kiểm thử.
     - **Phút 4–7:** Chạy **Live Performance Scenario** (`tests/perf/load_test.py` trước/sau cache) và **Live Security Scenario** (test Rate Limit `429`, Anti-IDOR `422`/`404` & `403` khớp `traceId` log JSON).
     - **Phút 7–9:** Chạy **Live API Lifecycle Scenario** (`GET /api/v1/movies` có `Deprecation` & `Sunset` headers -> chạy consumer v1 đối chiếu breaking change trên `/api/v2/movies`).
3. **Báo cáo Cuối kỳ & Tiến độ Tuần 15 (`docs/final-report-w15.md` + `docs/progress-week15.md`):**
   - Bản **1–2 trang theo chuẩn Mục E** đồng thời bao quát đủ **Mục A.5 & B (Báo cáo cuối kỳ)**:
     - Bảng so sánh Yêu cầu ban đầu / MVP Tuần 12 vs Kết quả thực tế Tuần 15 & Các hạn chế còn lại.
     - Thống kê lịch sử thay đổi, **Git contributions (`commits`, `branches`, `PRs`, `code reviews`, `issues/bug-fixes`) theo từng cá nhân (`Mạnh`, `QPhong`, `TPhong`, `Nguyên`)** kèm bảng phân công hỏi đáp trực tiếp khi bảo vệ.
     - Việc đã làm kèm bằng chứng, việc chưa xong (nếu có), vấn đề cần hỗ trợ, bài học rút ra.
4. **Bộ Slide Thuyết trình Bảo vệ Cuối kỳ (`8–12 slides`, khuyến nghị `11 slides`):**
   - Cơ cấu đề xuất: (1) Bìa Final Defense, (2) So sánh MVP Cam kết vs Kết quả Cuối & Kiến trúc tổng thể, (3) Tổng kết Automated Tests & Coverage (kèm phần chưa kiểm thử), (4) Đánh giá Hiệu năng: Workload, `p50/p95`, Bottleneck AI Cache & Kết quả Tối ưu, (5) Security Review: Auth/Anti-IDOR/Validation, (6) Rate Limiting (`429`), Logging (`traceId`) & Bảng Rủi ro/Khuyến nghị, (7) Quản lý Vòng đời API: Versioning & Kịch bản `v1 -> v2`, (8) Quy trình Release, Monitoring & Khắc phục Sự cố, (9) API as a Product, DX Quickstart & Mô hình Dịch vụ, (10) Lịch sử Phát triển, Đóng góp Kỹ thuật & Bài học Rút ra, (11) Kịch bản Demo Chất lượng & Tổng kết Bảo vệ.

---

## 3. Checklist 7 Sản phẩm Bắt buộc Phải Nộp (Mục B đề bài)

| # | Sản phẩm bắt buộc | Yêu cầu cụ thể theo đề bài Tuần 15 | Phụ trách chính | Tệp / Vị trí nộp |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **Final release** | Mã nguồn gắn release/tag (`v1.0.0`), `CHANGELOG.md`, hướng dẫn cài đặt sạch | TPhong (+ Cả nhóm) | Git Tag `v1.0.0`, `README.md`, `CHANGELOG.md` |
| 2 | **API docs** | OpenAPI 3.0.3 + v2 preview, Quickstart 5 phút, ví dụ request/response, Auth & Workflow tích hợp | Mạnh | `openapi/`, `docs/api/developer-experience-guide.md` |
| 3 | **Test report** | Functional, Integration, Security & Performance kèm phân tích phần chưa kiểm thử | Nguyên (tổng hợp), QPhong (Security) | `docs/evidence/w15-test-report.md`, `docs/security/w15-security-review.md` |
| 4 | **Performance evidence** | Workload, cấu hình, số concurrent users, `p50/p95`, RPS, error rate, bottleneck & cải tiến | Nguyên | `tests/perf/`, `docs/evidence/w15-performance-evidence.md` |
| 5 | **Lifecycle plan** | Versioning, backward compatibility vs breaking changes, deprecation, migration `v1 -> v2`, ops | Mạnh | `docs/lifecycle/api-lifecycle-and-migration.md`, `/api/v2/movies` |
| 6 | **Báo cáo cuối kỳ** | 1–2 trang (Mục E + A.5): Tổng kết kỹ thuật, hạn chế, bài học & đóng góp Git/PR/review cá nhân | TPhong (+ Cả nhóm xác nhận) | `docs/progress-week15.md` / `docs/final-report-w15.md` |
| 7 | **Thuyết trình** | **8–12 slides** phục vụ bảo vệ Final Defense (tập trung chất lượng, không lặp lại Tuần 14) | TPhong chủ trì + Mạnh hỗ trợ `ppt-master` | File `.pptx` Tuần 15 |

---

## 4. Thứ tự Thực hiện & Merge lên `main` (Đề xuất Timeline 5–6 ngày)

1. **Ngày 1–2 (Code & Đo kiểm cốt lõi — song song 3 nhánh BE/Docs):**
   - QPhong triển khai Rate Limit `429` + Security headers + `test_security_w15.py` (`feat/w15-security-rate-limit`).
   - Mạnh triển khai `/api/v2/movies` + RFC 8594 headers trên `/api/v1/movies` + Lifecycle & DX docs (`feat/w15-lifecycle-dx-v2`).
   - Nguyên viết `tests/perf/load_test.py` đo Baseline hiệu năng trước khi tối ưu (`feat/w15-perf-test-report`).
2. **Ngày 3 (Tối ưu AI Cache & Chốt nhánh Code lên `main`):**
   - Merge nhánh QPhong & Mạnh trước để có bản code hoàn chỉnh -> Nguyên đo lại Performance **sau tối ưu TF-IDF Cache** trên đúng stack tổng hợp -> xuất `w15-performance-evidence.md`, `w15-test-report.md` và log Newman PostgreSQL 15 cuối cùng -> merge nhánh Nguyên lên `main`.
3. **Ngày 4–5 (Release Tag, Báo cáo Cuối kỳ & Slide 8–12 trang):**
   - TPhong kiểm tra `docker compose down -v && up -d --build` sạch 100%, gắn tag `v1.0.0`, viết `CHANGELOG.md`, `demo-script-w15.md`, `final-report-w15.md` và chốt bộ Slide 11 trang.
4. **Trước buổi bảo vệ (Tổng duyệt 10 phút theo Mục C):**
   - Mỗi thành viên chạy thử trực tiếp phần mình phụ trách (QPhong: `429` + `403/404` security trace; Nguyên: `load_test.py` + `pytest`; Mạnh: `v1 -> v2` breaking change & Developer Quickstart; TPhong: điều phối luồng chính & fallback).
