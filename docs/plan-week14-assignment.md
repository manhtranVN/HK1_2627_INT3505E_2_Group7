# Phân công công việc tuần 14: Hoàn thiện chức năng (Technical Evaluation, giai đoạn 1)

**Dự án:** MNP (Movie Navigator Promax) · **Môn học:** INT3505E (Nhóm 7)  
**Mốc đánh giá:** Tuần 14 (Technical Evaluation, giai đoạn 1 theo đề cương)  
**Stack:** React + Vite + TypeScript (`/frontend`, port `3000`), Flask 4 lớp (`/api/v1`, port `5000`), PostgreSQL 15, Alembic, JWT + Bcrypt, scikit-learn TF-IDF, Docker Compose, Pytest và Postman/Newman

## 1. Mục tiêu và điều kiện hoàn thành mốc tuần 14

Mục tiêu của tuần 14 là hoàn thành 100% phạm vi MVP đã chốt (full-stack backend, database, AI và frontend React Web/Admin UI), đánh giá chất lượng thiết kế và triển khai, hoàn thiện tài liệu OpenAPI/README, đồng thời tổng hợp đầy đủ bằng chứng kiểm thử (unit/integration/API tests, coverage, danh sách lỗi đã sửa).

**Điều kiện hoàn thành mốc (mục D đề bài):**
- MVP đáp ứng các yêu cầu đã chốt và chạy lặp lại được (`docker compose up -d --build` hoặc khôi phục sạch từ đầu với dữ liệu mẫu).
- Đặc tả API (`openapi/openapi.yaml`), mã nguồn backend/frontend và tài liệu nhất quán với nhau.
- Các luồng quan trọng đều có automated tests kèm kết quả chạy, có đo coverage và danh sách lỗi đã sửa.
- Nhóm giải thích được kiến trúc, các API design patterns đã triển khai và những đánh đổi kỹ thuật; bất kỳ thành viên nào cũng trả lời được khi giảng viên hỏi.

| Thành viên | Vai trò chính (tuần 14, Technical Evaluation) | Nhánh Git |
| :--- | :--- | :--- |
| **Mạnh** | Frontend React Web & Admin UI lead, API design patterns và đối soát OpenAPI | `feat/w14-frontend-mvp` |
| **QPhong** | Củng cố backend (structured logging, ca biên), unit/integration tests và coverage | `feat/w14-backend-hardening-tests` |
| **TPhong** | Đóng gói Docker full-stack, README hoàn chỉnh, demo dự phòng và slide kỹ thuật (7-10 slides) | `feat/w14-docker-readme-slides` |
| **Nguyên** | Đánh giá AI TF-IDF, regression Newman/QA, danh sách lỗi đã sửa và báo cáo tuần 14 (1-2 trang) | `feat/w14-ai-qa-report` |

## 2. Phân công chi tiết theo yêu cầu mục A, B, C, E

### A. Mạnh: Frontend React Web, Admin UI, API Design Patterns và đối soát OpenAPI (`feat/w14-frontend-mvp`)

1. **Hoàn thiện frontend React + Vite + TypeScript (`frontend/`):**
   - Nối trực tiếp vào backend thật qua `/api/v1` và `/media/*` (qua Vite proxy hoặc Nginx reverse proxy, không dùng dữ liệu mock JSON).
   - **React Web (Guest và User):**
     - Trang khám phá (`/`): Hero banner phim nổi bật, hàng "Xem tiếp" khi đã đăng nhập, tìm kiếm theo từ khóa (`q`), lọc theo thể loại (`genre`), năm phát hành (`year`), sắp xếp (`sortBy`, `sortOrder`) và phân trang theo `PageMeta` (`GET /movies`, `GET /genres`).
     - Trang chi tiết phim (`/movies/:id`): Phát video trực tiếp qua HTML5 `<video>` nối `/media/*` kèm nút kiểm tra HTTP Byte-Range `206 Partial Content`; đồng bộ tiến độ xem (`PUT /me/watch-progress/{id}`), đánh dấu yêu thích (`PUT`/`DELETE /me/favorites/{id}`, thể hiện rõ `201 Created` và `200 OK` idempotent), chấm điểm từ `1,0` đến `5,0` bước `0,5` (`PUT /me/ratings/{id}`) và danh sách phim tương tự (`GET /movies/{id}/similar`).
     - Trang xác thực (`/login`, `/register`): Đăng ký/đăng nhập lấy JWT (`POST /auth/register`, `POST /auth/login`), nạp hồ sơ (`GET /auth/me`), nút điền nhanh tài khoản demo (Admin/User) và hiển thị chi tiết lỗi chuẩn RFC 7807 (`status`, `errorCode`, `errors[]`, `traceId`).
     - Trang gợi ý AI (`/recommendations`): Gọi `GET /me/recommendations`, hiển thị badge chiến lược (`content_based` / `genre_fallback` / `popular_fallback`), `modelVersion`, `score`, `reason` và bộ chọn thể loại ngay trên trang (`PUT /me/preferences/genres`) để demo chuyển đổi cold-start trực tiếp.
     - Trang thư viện cá nhân (`/library`): Quản lý phim yêu thích (`GET /me/favorites`), danh sách xem tiếp (`GET /me/watch-progress`) và sở thích thể loại (`GET`/`PUT /me/preferences/genres`).
   - **Admin UI (`/admin`):**
     - Bảo vệ theo vai trò `admin`; nếu tài khoản `user` thường vào trang, cho phép bấm thử gọi API quản trị để minh họa trực tiếp phản hồi `403 Forbidden` chuẩn RFC 7807.
     - CRUD danh mục phim (`GET /movies?includeHidden=true`, `POST /movies`, `PATCH /movies/{id}`, xóa mềm `DELETE /movies/{id}` và khôi phục `status: published`) và thể loại (`POST /genres`).
2. **Đóng gói Docker frontend:** Tạo `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/.env.example` và tích hợp service `frontend` (port `3000`) vào `docker-compose.yml`.
3. **Phân tích API design patterns và đánh đổi (`docs/design/api-patterns-and-tradeoffs.md`):**
   - Phân tích tối thiểu 3 API design patterns đã áp dụng cùng lý do kỹ thuật: Idempotent `PUT` với khóa ghép (`/me/favorites/{id}`, `/me/ratings/{id}`, `/me/watch-progress/{id}`, `/me/preferences/genres`), xác định quyền sở hữu từ JWT `sub` (Anti-IDOR) và ẩn phim `hidden` bằng mã `404`, cùng cấu trúc lỗi chung RFC 7807 `application/problem+json`, tách DTO serializer và chuỗi fallback AI.
   - Trình bày các thay đổi và đánh đổi so với thiết kế tuần 12 (Modular Monolith 4 lớp trên Flask thay vì tách microservice AI; phục vụ video mẫu qua HTTP `206` với `streamUrl` tương đối/tuyệt đối thay cho transcoding HLS).
4. **Đối soát OpenAPI (`openapi/openapi.yaml`):** Cập nhật ví dụ request/response khớp với code thực tế, xác nhận `npx @redocly/cli lint openapi/openapi.yaml` đạt `0` lỗi.

### B. QPhong: Củng cố backend (logging, ca biên), unit/integration tests và coverage (`feat/w14-backend-hardening-tests`)

1. **Structured logging và quan sát hệ thống (`backend/app/`):**
   - Bổ sung middleware `before_request` và `after_request` ghi log cấu trúc (`method`, `path`, `status`, `duration_ms`, `traceId` / `request_id`), không ghi `password`, `Authorization` header hay JWT token vào log.
   - Đồng bộ `traceId` trong phản hồi lỗi RFC 7807 với log server để truy vết khi kiểm tra trực tiếp.
2. **Kiểm tra và xử lý các ca biên:**
   - Kiểm tra các biên dữ liệu: danh mục rỗng/trang vượt `totalPages`, đánh giá/yêu thích/lưu tiến độ lên phim `hidden` (trả `404`), JSON body sai kiểu hoặc thiếu `Content-Type: application/json`, giá trị biên `score` (`0,5`, `5,5`, `NaN`) và `limit` biên (`0`, `1`, `50`, `100`).
3. **Unit tests cho business logic và đo coverage:**
   - Bổ sung unit test cho `AuthService`, `MovieService`, `MeService` và module `schemas/validators.py` (tách biệt nghiệp vụ và validation).
   - Chạy `pytest --cov=app --cov-report=term-missing` trên toàn bộ test suite, lưu báo cáo tại `docs/evidence/w14-pytest-coverage-report.txt`.

### C. TPhong: Triển khai full-stack, README hoàn chỉnh, demo dự phòng và slide kỹ thuật (`feat/w14-docker-readme-slides`)

1. **Hoàn thiện `README.md` theo mục A.4:**
   - Hướng dẫn từng bước và chạy thử lại từ đầu: clone repo, cấu hình `.env` từ `.env.example`, khởi động stack Docker full-stack (`db` + `backend` + `frontend` + `swagger-ui`), chạy Alembic migration, kiểm tra seed dữ liệu mẫu, chạy `pytest`, `newman` và mở frontend (`http://localhost:3000`).
   - Ghi rõ lệnh reset và khôi phục dữ liệu mẫu sạch (`docker compose down -v && docker compose up -d --build`) để đáp ứng yêu cầu dữ liệu mẫu khôi phục được.
2. **Môi trường demo và phương án dự phòng (`docs/demo/demo-script-w14.md`):**
   - Kịch bản chạy thử toàn bộ use case end-to-end trên frontend, Swagger UI và cURL Range `206`.
   - **Phương án dự phòng khi mất mạng hoặc lỗi Docker:** Hướng dẫn chạy Flask local với SQLite (`DATABASE_URL=sqlite:///...`), Vite dev/preview (`http://localhost:3000`) và gói log/ảnh chụp offline trong `docs/evidence/` để buổi chấm diễn ra suôn sẻ.
3. **Bộ slide thuyết trình kỹ thuật tuần 14 (7-10 slides, khuyến nghị 9 slides):**
   - Nhấn mạnh kết quả kỹ thuật theo mục B: (1) Bìa và mục tiêu MVP, (2) Hoàn thiện chức năng 21/21 ops và frontend React Web/Admin UI, (3) Kiến trúc hệ thống và phân tách 4 lớp, (4) API design patterns và lý do kỹ thuật, (5) Thiết kế dữ liệu và bảo mật (JWT/RBAC/IDOR/RFC 7807), (6) Đánh đổi và thay đổi so với tuần 12, (7) Hệ thống gợi ý TF-IDF và 3 tầng fallback, (8) Tổng hợp kiểm thử (unit/integration/API, coverage, bug fixes), (9) Kịch bản demo trực tiếp và môi trường tái hiện.

### D. Nguyên: Đánh giá AI TF-IDF, regression QA, bug-fix log và báo cáo tuần 14 (`feat/w14-ai-qa-report`)

1. **Unit tests và đánh giá mô-đun AI (`RecommendationService`):**
   - Bổ sung unit tests kiểm chứng thứ hạng TF-IDF + cosine similarity, tie-breaking ổn định theo `movie.id`, loại trừ phim `hidden`, loại trừ phim nguồn/đã xem ở `/similar` và `/recommendations`, chuyển tầng fallback (`content_based` -> `genre_fallback` -> `popular_fallback`) và thời gian phản hồi.
2. **Regression testing và danh sách lỗi đã sửa (`docs/evidence/w14-qa-summary-and-bugfixes.md`):**
   - Chạy lại toàn bộ `newman run tests/postman/mnp-week13-qa.postman_collection.json -e tests/postman/mnp-local.postman_environment.json` trên Docker PostgreSQL 15 sau khi tích hợp các nhánh tuần 14; lưu báo cáo mới vào `docs/evidence/w14-newman-postgres-report.txt`.
   - Tổng hợp bảng gồm tổng số test cases (pytest unit + integration + Newman), tỷ lệ pass/fail, phần trăm coverage (từ QPhong) và danh sách lỗi thực tế đã phát hiện, khắc phục (như CRLF `entrypoint.sh` trên Windows, sai trường assertion `GenrePreferences` trong Postman, `TestingConfig.MEDIA_BASE_URL` và các lỗi phát sinh ở tuần 14).
3. **Báo cáo tiến độ tuần 14 (`docs/progress-week14.md`, 1-2 trang theo mục E):**
   - Cấu trúc bắt buộc: (1) Việc đã làm kèm bằng chứng cụ thể (commit/PR, code, API response, test report), (2) Việc chưa xong (nếu còn), (3) Vấn đề cần hỗ trợ, (4) Kế hoạch tuần 15, (5) Bảng phân công thành viên chịu trách nhiệm.

## 3. Checklist sản phẩm bắt buộc phải nộp (mục B đề bài)

| Sản phẩm | Yêu cầu cụ thể theo đề bài tuần 14 | Phụ trách chính | Tệp / Vị trí dự kiến |
| :--- | :--- | :--- | :--- |
| **MVP hoàn chỉnh** | Toàn bộ nghiệp vụ chính (21 ops + Media 206 + Frontend Web & Admin UI) hoạt động | Mạnh (FE), Cả nhóm (BE) | `frontend/`, `backend/` |
| **Codebase** | Đã tích hợp module trên `main`, structured logging và xử lý lỗi chính RFC 7807 | Mạnh, QPhong | `backend/app/`, `frontend/src/` |
| **OpenAPI và README** | Đặc tả API khớp với code, ví dụ và hướng dẫn chạy lại/khôi phục DB | Mạnh (OpenAPI), TPhong (README) | `openapi/openapi.yaml`, `README.md` |
| **Kiểm thử** | Unit/integration/API tests, coverage, danh sách lỗi đã sửa và test report | QPhong, Nguyên | `tests/`, `docs/evidence/` |
| **Môi trường demo** | Service ổn định qua Docker và phương án demo dự phòng | TPhong, Mạnh | `docker-compose.yml`, `docs/demo/` |
| **Thuyết trình** | 7-10 slide nhấn mạnh kết quả kỹ thuật và API design patterns | TPhong (chủ trì) + cả nhóm | File `.pptx` tuần 14 |
| **Báo cáo tiến độ** | 1-2 trang đúng mẫu mục E kèm link bằng chứng và người phụ trách | Nguyên | `docs/progress-week14.md` |

## 4. Kịch bản demo chấm điểm trực tiếp (mục C đề bài)

1. **Use case hoàn chỉnh trên UI thật (`http://localhost:3000`):** Khách tìm kiếm/lọc phim trên React Web -> mở chi tiết *Sintel* -> kiểm tra phát video HTTP `206` -> đăng nhập user -> lưu tiến độ xem, đánh dấu yêu thích (`201` rồi `200` idempotent), chấm `5,0` sao -> chọn sở thích và xem `GET /me/recommendations` cập nhật từ `popular_fallback` -> `genre_fallback` -> `content_based` -> chuyển sang `/admin` bằng tài khoản admin tạo/ẩn phim và kiểm chứng phim ẩn trả `404` ở phía user.
2. **Minh họa API design pattern đã triển khai:** Chỉ ra trực tiếp trong code và response thật gồm idempotent `PUT`, danh tính rút từ JWT `sub` chống IDOR và RFC 7807 `application/problem+json` kèm `traceId`.
3. **Request thành công và request lỗi:** Demo `200`/`201`/`206` và chuỗi lỗi `401` (thiếu JWT), `403` (user thường gọi API Admin trên `/admin`), `422` (điểm rating `4,7` hoặc form thiếu trường) cùng `traceId` khớp log server.
4. **Chạy một phần automated test suite tại chỗ:** Chạy nhanh `python -m pytest -v tests/pytest` và `newman run ...` hoặc kiểm tra bất kỳ endpoint nào giảng viên yêu cầu trực tiếp trên Swagger UI (`http://localhost:5000/docs`).

## 5. Lộ trình tích hợp đề xuất lên `main`

1. `feat/w14-frontend-mvp` (Mạnh): dựng xong `frontend/`, `docker-compose.yml`, tài liệu API design patterns và OpenAPI.
2. `feat/w14-backend-hardening-tests` (QPhong): bổ sung structured logging, edge-case unit tests và báo cáo coverage.
3. `feat/w14-docker-readme-slides` (TPhong): hoàn thiện `README.md`, script demo dự phòng và slide 7-10 trang.
4. `feat/w14-ai-qa-report` (Nguyên): chạy regression toàn bộ sau khi merge 3 nhánh trên, chốt danh sách bug-fix và `docs/progress-week14.md`.
