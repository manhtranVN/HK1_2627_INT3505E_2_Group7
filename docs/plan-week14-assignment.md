# PHÂN CÔNG CÔNG VIỆC TUẦN 14 — HOÀN THIỆN CHỨC NĂNG (TECHNICAL EVALUATION – GIAI ĐOẠN 1)

**Dự án:** MNP — Movie Navigator Promax · **Môn học:** INT3505E (Nhóm 7)  
**Mốc đánh giá:** Tuần 14 (Technical Evaluation – Giai đoạn 1 theo đề cương)  
**Stack:** React + Vite + TypeScript (`/frontend`, port `3000`), Flask 4 lớp (`/api/v1`, port `5000`), PostgreSQL 15, Alembic, JWT + Bcrypt, scikit-learn TF-IDF, Docker Compose, Pytest & Postman/Newman

---

## 1. Mục tiêu & Điều kiện hoàn thành mốc Tuần 14

Mục tiêu của Tuần 14 là **hoàn thành 100% phạm vi MVP đã cam kết** (full-stack Backend + Database + AI + **Frontend React Web & Admin UI**), đánh giá chất lượng thiết kế/triển khai, hoàn thiện tài liệu OpenAPI/README, và tổng hợp đầy đủ bằng chứng kiểm thử (unit/integration/API tests, coverage, danh sách lỗi đã sửa).

**Điều kiện hoàn thành mốc (Mục D đề bài):**
- MVP đáp ứng các yêu cầu đã chốt và **có thể chạy lặp lại** (`docker compose up -d --build` hoặc khôi phục sạch từ đầu với dữ liệu mẫu).
- API contract (`openapi/openapi.yaml`), code Backend/Frontend và tài liệu nhất quán `100%`.
- Các luồng quan trọng đều có automated tests kèm bằng chứng kết quả, có đo coverage và danh sách lỗi đã sửa.
- Nhóm giải thích được kiến trúc, **API design patterns** thực sự đã triển khai và các quyết định/trade-offs kỹ thuật; bất kỳ thành viên nào cũng có thể trả lời khi giảng viên hỏi.

| Thành viên | Vai trò chính (Tuần 14 — Technical Evaluation) | Nhánh Git |
| :--- | :--- | :--- |
| **Mạnh** | **Frontend React Web & Admin UI Lead**, API Design Patterns & OpenAPI Consistency | `feat/w14-frontend-mvp` |
| **QPhong** | Backend Hardening (Structured Logging, Edge Cases) & Unit/Integration Tests + Coverage | `feat/w14-backend-hardening-tests` |
| **TPhong** | Full-Stack Docker, README Hoàn chỉnh, Demo Dự phòng & Slide Kỹ thuật (7–10 slides) | `feat/w14-docker-readme-slides` |
| **Nguyên** | Đánh giá AI TF-IDF, Regression Newman/QA, Danh sách lỗi đã sửa & Báo cáo Tuần 14 (1–2 trang) | `feat/w14-ai-qa-report` |

---

## 2. Phân công chi tiết theo yêu cầu Mục A, B, C, E

### A. Mạnh — Frontend React Web & Admin UI + API Design Patterns & OpenAPI Consistency (`feat/w14-frontend-mvp`)

1. **Hoàn thiện Frontend React + Vite + TypeScript (`frontend/`):**
   - Kết nối trực tiếp vào Backend thật qua `/api/v1` và `/media/*` (qua Vite proxy / Nginx reverse proxy, không dùng dữ liệu mock JSON).
   - **React Web (Guest & User):**
     - Trang Khám phá (`/`): Hero banner phim nổi bật, hàng "Xem tiếp" khi đã đăng nhập, tìm kiếm theo từ khóa (`q`), lọc theo thể loại (`genre`), năm phát hành (`year`), sắp xếp (`sortBy`, `sortOrder`), phân trang đầy đủ theo `PageMeta` (`GET /movies`, `GET /genres`).
     - Trang Chi tiết phim (`/movies/:id`): Phát video trực tiếp qua HTML5 `<video>` nối `/media/*` + nút kiểm tra HTTP Byte-Range `206 Partial Content`; đồng bộ tiến độ xem (`PUT /me/watch-progress/{id}`), đánh dấu yêu thích (`PUT`/`DELETE /me/favorites/{id}`, thể hiện rõ `201 Created` vs `200 OK` idempotent), chấm điểm `1.0–5.0` bước `0.5` (`PUT /me/ratings/{id}`) và danh sách phim tương tự (`GET /movies/{id}/similar`).
     - Trang Xác thực (`/login`, `/register`): Đăng ký/đăng nhập lấy JWT (`POST /auth/register`, `POST /auth/login`), nạp hồ sơ (`GET /auth/me`), nút điền nhanh tài khoản demo (Admin/User) và hiển thị chi tiết lỗi chuẩn RFC 7807 (`status`, `errorCode`, `errors[]`, `traceId`).
     - Trang Gợi ý AI (`/recommendations`): Gọi `GET /me/recommendations`, hiển thị badge chiến lược (`content_based` / `genre_fallback` / `popular_fallback`), `modelVersion`, `score`, `reason` và bộ chọn thể loại ngay trên trang (`PUT /me/preferences/genres`) để demo chuyển đổi cold-start trực tiếp.
     - Trang Thư viện cá nhân (`/library`): Quản lý Phim yêu thích (`GET /me/favorites`), Xem tiếp (`GET /me/watch-progress`) và Sở thích thể loại (`GET`/`PUT /me/preferences/genres`).
   - **Admin UI (`/admin`):**
     - Bảo vệ theo vai trò `admin`; nếu tài khoản `user` thường vào trang, cho phép bấm thử gọi API quản trị để minh họa trực tiếp phản hồi `403 Forbidden` chuẩn RFC 7807.
     - CRUD Danh mục Phim (`GET /movies?includeHidden=true`, `POST /movies`, `PATCH /movies/{id}`, Soft Delete `DELETE /movies/{id}` + khôi phục `status: published`) và Thể loại (`POST /genres`).
2. **Đóng gói Docker Frontend:** Tạo `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/.env.example` và tích hợp service `frontend` (port `3000`) vào `docker-compose.yml`.
3. **Phân tích API Design Patterns & Trade-offs (`docs/design/api-patterns-and-tradeoffs.md`):**
   - Phân tích rõ tối thiểu 3 API design patterns đã áp dụng cùng lý do kỹ thuật: (1) **Idempotent PUT & Composite Key** (`/me/favorites/{id}`, `/me/ratings/{id}`, `/me/watch-progress/{id}`, `/me/preferences/genres`), (2) **JWT Sub-derived Ownership (Anti-IDOR)** & **Hidden Resource Masking (`404`)**, (3) **RFC 7807 `application/problem+json` Global Error Envelope** & **DTO Serializer Separation** + **Graceful AI Fallback Chain**.
   - Trình bày các thay đổi & trade-offs so với thiết kế Tuần 12 (Modular Monolith 4 lớp trên Flask thay vì tách microservice AI; phục vụ video mẫu qua HTTP `206` có `streamUrl` tương đối/tuyệt đối thay cho transcoding HLS).
4. **Đối soát OpenAPI (`openapi/openapi.yaml`):** Cập nhật ví dụ request/response khớp 100% implementation thực tế, xác nhận `npx @redocly/cli lint openapi/openapi.yaml` đạt `0` lỗi.

---

### B. QPhong — Backend Hardening (Logging, Edge Cases) & Unit/Integration Tests + Coverage (`feat/w14-backend-hardening-tests`)

1. **Structured Logging & Quan sát hệ thống (`backend/app/`):**
   - Bổ sung middleware `before_request` / `after_request` ghi log cấu trúc cơ bản (`method`, `path`, `status`, `duration_ms`, `traceId` / `request_id`), tuyệt đối không ghi `password`, `Authorization` header hay JWT token vào log.
   - Đảm bảo `traceId` trong phản hồi lỗi RFC 7807 khớp với log server để dễ truy vết khi giảng viên kiểm tra trực tiếp.
2. **Kiểm tra & Xử lý Edge Cases:**
   - Kiểm tra các biên dữ liệu còn lại: danh mục rỗng/trang vượt `totalPages`, đánh giá/yêu thích/lưu tiến độ lên phim `hidden` (phải trả `404`), JSON body sai kiểu/thiếu `Content-Type: application/json`, giá trị biên `score` (`0.5`, `5.5`, `NaN`), `limit` biên (`0`, `1`, `50`, `100`).
3. **Unit Tests cho Business Logic & Đo Coverage:**
   - Bổ sung unit test cho `AuthService`, `MovieService`, `MeService` và module `schemas/validators.py` (tách biệt nghiệp vụ và validation).
   - Chạy `pytest --cov=app --cov-report=term-missing` trên toàn bộ test suite, xuất báo cáo lưu tại `docs/evidence/w14-pytest-coverage-report.txt`.

---

### C. TPhong — Full-Stack Deployment, README Hoàn chỉnh, Demo Dự phòng & Slide Kỹ thuật (`feat/w14-docker-readme-slides`)

1. **Hoàn thiện `README.md` chuẩn đánh giá Mục A.4:**
   - Hướng dẫn từng bước đầy đủ và chạy thử lại từ đầu: clone repo, cấu hình `.env` từ `.env.example`, khởi động stack Docker full-stack (`db` + `backend` + `frontend` + `swagger-ui`), chạy Alembic migration & kiểm tra seed dữ liệu mẫu, chạy `pytest`, `newman` và mở Frontend (`http://localhost:3000`).
   - Ghi rõ lệnh reset & khôi phục dữ liệu mẫu sạch (`docker compose down -v && docker compose up -d --build`) phục vụ điều kiện "dữ liệu mẫu có thể khôi phục".
2. **Môi trường Demo & Phương án Demo Dự phòng (`docs/demo/demo-script-w14.md`):**
   - Kịch bản chạy thử toàn bộ use case end-to-end trên Frontend + Swagger UI + cURL Range `206`.
   - **Phương án dự phòng khi mất mạng / lỗi Docker:** hướng dẫn chạy Flask local với SQLite (`DATABASE_URL=sqlite:///...`) + Vite dev/preview (`http://localhost:3000`) + gói log/ảnh chụp offline trong `docs/evidence/` để đảm bảo buổi chấm luôn diễn ra thông suốt.
3. **Bộ Slide Thuyết trình Kỹ thuật Tuần 14 (7–10 slides, khuyến nghị 9 slides):**
   - Nhấn mạnh kết quả kỹ thuật theo đúng Mục B: (1) Bìa & Mục tiêu MVP, (2) Hoàn thiện chức năng 21/21 ops + Frontend React Web/Admin UI, (3) Kiến trúc hệ thống & phân tách 4 lớp, (4) API Design Patterns & lý do kỹ thuật, (5) Thiết kế dữ liệu & bảo mật (JWT/RBAC/IDOR/RFC 7807), (6) Trade-offs & thay đổi so với Tuần 12, (7) Hệ thống gợi ý TF-IDF & 3 tầng fallback, (8) Tổng hợp kiểm thử (Unit/Integration/API, Coverage, Bug fixes), (9) Kịch bản Demo trực tiếp & môi trường tái hiện.

---

### D. Nguyên — Đánh giá AI TF-IDF, Regression QA, Bug-Fix Log & Báo cáo Tuần 14 (`feat/w14-ai-qa-report`)

1. **Unit Tests & Đánh giá mô-đun AI (`RecommendationService`):**
   - Bổ sung unit tests kiểm chứng thứ hạng TF-IDF + cosine similarity, tie-breaking ổn định theo `movie.id`, loại trừ phim `hidden`, loại trừ phim nguồn/đã xem ở `/similar` và `/recommendations`, chuyển tầng fallback (`content_based` → `genre_fallback` → `popular_fallback`) và thời gian phản hồi.
2. **Regression Testing & Danh sách lỗi đã sửa (`docs/evidence/w14-qa-summary-and-bugfixes.md`):**
   - Chạy lại toàn bộ `newman run tests/postman/mnp-week13-qa.postman_collection.json -e tests/postman/mnp-local.postman_environment.json` trên Docker PostgreSQL 15 sau khi tích hợp các nhánh Tuần 14; lưu báo cáo mới vào `docs/evidence/w14-newman-postgres-report.txt`.
   - Tổng hợp bảng: tổng số test cases (pytest unit + integration + Newman), tỷ lệ pass/fail, % coverage (từ QPhong) và **danh sách lỗi thực tế đã phát hiện & đã sửa** (ví dụ: CRLF `entrypoint.sh` trên Windows, sai trường assertion `GenrePreferences` trong Postman, `TestingConfig.MEDIA_BASE_URL`, các lỗi phát hiện thêm ở Tuần 14).
3. **Báo cáo tiến độ Tuần 14 (`docs/progress-week14.md`, 1–2 trang theo Mục E):**
   - Cấu trúc bắt buộc: (1) Việc đã làm kèm bằng chứng cụ thể (commit/PR, code, API response, test report), (2) Việc chưa xong (nếu còn), (3) Vấn đề cần hỗ trợ, (4) Kế hoạch Tuần 15, (5) Bảng phân công thành viên chịu trách nhiệm.

---

## 3. Checklist Sản phẩm bắt buộc phải nộp (Mục B đề bài)

| Sản phẩm | Yêu cầu cụ thể theo đề bài Tuần 14 | Phụ trách chính | Tệp / Vị trí dự kiến |
| :--- | :--- | :--- | :--- |
| **MVP hoàn chỉnh** | Toàn bộ nghiệp vụ cốt lõi (21 ops + Media 206 + Frontend Web & Admin UI) hoạt động | Mạnh (FE), Cả nhóm (BE) | `frontend/`, `backend/` |
| **Codebase** | Đã tích hợp module trên `main`, structured logging & xử lý lỗi chính RFC 7807 | Mạnh, QPhong | `backend/app/`, `frontend/src/` |
| **OpenAPI và README** | API contract khớp implementation, ví dụ & hướng dẫn chạy lại/khôi phục DB | Mạnh (OpenAPI), TPhong (README) | `openapi/openapi.yaml`, `README.md` |
| **Kiểm thử** | Unit/integration/API tests, coverage, danh sách lỗi đã sửa & test report | QPhong, Nguyên | `tests/`, `docs/evidence/` |
| **Môi trường demo** | Service ổn định qua Docker + phương án demo dự phòng | TPhong, Mạnh | `docker-compose.yml`, `docs/demo/` |
| **Thuyết trình** | 7–10 slide nhấn mạnh kết quả kỹ thuật & API design patterns | TPhong (chủ trì) + cả nhóm | File `.pptx` Tuần 14 |
| **Báo cáo tiến độ** | 1–2 trang đúng mẫu Mục E kèm link bằng chứng & phụ trách | Nguyên | `docs/progress-week14.md` |

---

## 4. Kịch bản Demo chấm điểm trực tiếp (Mục C đề bài)

1. **Use case hoàn chỉnh trên UI thật (`http://localhost:3000`):** Khách tìm kiếm/lọc phim trên React Web → mở chi tiết *Sintel* → kiểm tra phát video HTTP `206` → đăng nhập user → lưu tiến độ xem, đánh dấu yêu thích (`201` rồi `200` idempotent), chấm `5.0` sao → chọn sở thích & xem `GET /me/recommendations` cập nhật chiến lược `popular_fallback` → `genre_fallback` → `content_based` → chuyển sang `/admin` bằng tài khoản admin tạo/ẩn phim và kiểm chứng phim ẩn trả `404` ở phía user.
2. **Minh họa API Design Pattern thực sự đã triển khai:** Chỉ ra trực tiếp trong code & response thật: Idempotent `PUT`, danh tính rút từ JWT `sub` chống IDOR, và RFC 7807 `application/problem+json` kèm `traceId`.
3. **Request thành công & request lỗi:** Demo `200`/`201`/`206` và chuỗi lỗi `401` (thiếu JWT), `403` (user thường gọi API Admin trên `/admin`), `422` (điểm rating `4.7` hoặc form thiếu trường) cùng `traceId` khớp log server.
4. **Chạy một phần Automated Test Suite tại chỗ:** Chạy nhanh `python -m pytest -v tests/pytest` và `newman run ...` hoặc chỉ định bất kỳ endpoint nào giảng viên yêu cầu kiểm tra trực tiếp trên Swagger UI (`http://localhost:5000/docs`).

---

## 5. Lộ trình tích hợp đề xuất lên `main`

1. `feat/w14-frontend-mvp` (Mạnh) — dựng xong `frontend/`, `docker-compose.yml`, tài liệu API Design Patterns & OpenAPI.
2. `feat/w14-backend-hardening-tests` (QPhong) — bổ sung structured logging, edge-case unit tests & báo cáo coverage.
3. `feat/w14-docker-readme-slides` (TPhong) — hoàn thiện `README.md`, script demo dự phòng & slide 7–10 trang.
4. `feat/w14-ai-qa-report` (Nguyên) — chạy regression toàn bộ sau khi merge 3 nhánh trên, chốt danh sách bug-fix & `docs/progress-week14.md`.
