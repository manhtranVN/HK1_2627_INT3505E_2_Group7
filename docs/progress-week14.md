# Báo cáo tiến độ Tuần 14 (Technical Evaluation — Giai đoạn 1)

**Movie Navigator Promax (MNP) · INT3505E · Nhóm 7**  
**Mốc báo cáo:** 08/12/2026 · **Tổng hợp:** Nguyên

Mục tiêu Tuần 14 là hoàn thiện **100% phạm vi MVP** đã cam kết (Full-stack Backend Flask 4 lớp + PostgreSQL 15 + AI TF-IDF + Frontend React Web & Admin UI), chứng minh API design patterns & trade-offs trên mã nguồn thật, chuẩn hóa tài liệu OpenAPI/README có thể dựng lại sạch bằng Docker và hoàn tất đầy đủ kiểm thử tự động kèm coverage và nhật ký sửa lỗi.

---

## 1. Việc đã làm và bằng chứng theo thành viên

| Thành viên | Nhánh Git (Merge) | Công việc hoàn thành Tuần 14 | Bằng chứng (Commit / Code / Test / Tài liệu) |
| :--- | :--- | :--- | :--- |
| **Mạnh** | `feat/w14-frontend-mvp` (`4c8376b`) | Hoàn thiện Frontend React 19 + Vite + TypeScript kết nối trực tiếp 21/21 operations `/api/v1` và `/media/*` HTTP `206` (Trang Khám phá, Chi tiết phim + player, Auth, Gợi ý AI, Thư viện cá nhân, Admin UI CRUD + RBAC 403); đóng gói Docker Nginx proxy giữ header `Range`; viết phân tích 4 API Design Patterns & trade-offs so với Tuần 12; đối soát `openapi/openapi.yaml` (`0` lỗi Redocly lint) và sửa lỗi CRLF/Postman assertion. | Commits `5eb19ef`, `bb32349`, `492a038`, `45ce6c0`, `b7547a3`, `8dedb86`, `2b0413b`; [`frontend/`](../frontend/), [`docker-compose.yml`](../docker-compose.yml), [`api-patterns-and-tradeoffs.md`](design/api-patterns-and-tradeoffs.md), [`openapi.yaml`](../openapi/openapi.yaml). |
| **QPhong** | `feat/w14-backend-hardening-tests` (`dc4db5e`) | Bổ sung Structured Request & Error Logging JSON ghi `method`, `path`, `status`, `duration_ms`, `traceId` khớp tuyệt đối RFC 7807 response (che hoàn toàn password/JWT/Authorization header); xử lý edge cases (`415` sai `Content-Type`, URI thiếu hostname, query số nguyên chứa `_`, rating biên `0.5`/`5.5`/`NaN`, `limit` biên, tương tác phim `hidden` trả `404`, trang vượt `totalPages`); viết bộ unit/integration tests cho services & validators. | Commits `a7099fb`, `2fdcb84`, `0ec6a40`; [`logging_middleware.py`](../backend/app/logging_middleware.py), [`test_logging_and_edge_cases.py`](../tests/pytest/test_logging_and_edge_cases.py), [`test_unit_services_and_validators.py`](../tests/pytest/test_unit_services_and_validators.py). |
| **TPhong** | `feat/w14-docker-readme-slides` (`a75b4e2`) | Hoàn thiện `README.md` chuẩn hướng dẫn chạy lặp lại từ clone, `.env`, `docker compose up -d --build`, Alembic/seed và quy trình reset sạch dữ liệu mẫu (`docker compose down -v`); chuẩn hóa `.gitattributes` chống CRLF & tham số hóa `SWAGGER_PORT`; xây dựng kịch bản demo chính & phương án dự phòng offline (Flask SQLite + Vite) và điều phối deck slide kỹ thuật 7–10 trang. | Commits `ac959da`, `bcc0928`; [`README.md`](../README.md), [`.gitattributes`](../.gitattributes), [`demo-script-w14.md`](demo/demo-script-w14.md). |
| **Nguyên** | `feat/w14-ai-qa-report` *(đang chờ merge bước 4/4)* | Sửa lỗi lệch làm tròn tie-breaker trong `RecommendationService` (`4` số lẻ khớp serializer); viết 10 unit tests đánh giá AI TF-IDF (xếp hạng cosine, tie-breaker `movie.id`, lọc phim `hidden`, loại trừ phim nguồn/đã tương tác, chuyển tầng `content_based` → `genre_fallback` → `popular_fallback`, đo độ trễ); chạy regression toàn bộ `pytest` + coverage & Newman 23 requests; lập bảng tổng hợp QA/bug-fix (7 lỗi) và báo cáo Tuần 14. | Commits `0d4d4a9`, `3141b30`, `5cabbee`; [`test_unit_recommendation_service.py`](../tests/pytest/test_unit_recommendation_service.py), [`w14-pytest-coverage-report.txt`](evidence/w14-pytest-coverage-report.txt), [`w14-newman-postgres-report.txt`](evidence/w14-newman-postgres-report.txt), [`w14-qa-summary-and-bugfixes.md`](evidence/w14-qa-summary-and-bugfixes.md). |

### Tổng hợp chỉ số kỹ thuật đạt được (Technical Evaluation — Giai đoạn 1)

* **Độ phủ chức năng:** **21/21 operations** đúng hợp đồng `openapi/openapi.yaml` (`npx @redocly/cli lint` đạt **0 lỗi**) + streaming video **HTTP `206 Partial Content`** + giao diện **React Web & Admin UI** nối API thật (không mock), có mẫu response thực tế tại [`docs/demo/responses/`](demo/responses/).
* **Kiểm thử tự động & Coverage:** **95/95 `pytest` pass** (29 unit + 66 integration/E2E/security/logging) với **99% statement coverage** (`1,775/1,801` statements; `recommendation_service.py` đạt **100%**); **23/23 Newman requests (40/40 assertions) pass** trên backend thật sau merge.
* **Hiệu năng AI TF-IDF:** Độ trễ trung bình **6.0–6.3 ms** trên 12 phim mẫu và **10.8–11.4 ms** (p95 < 16 ms) trên danh mục mở rộng 52 phim.
* **Nhật ký sửa lỗi:** Đã ghi nhận và khắc phục triệt để **7 lỗi thực tế** từ tích hợp Tuần 13 sang Tuần 14 (chi tiết trong [`w14-qa-summary-and-bugfixes.md`](evidence/w14-qa-summary-and-bugfixes.md)).

---

## 2. Việc chưa xong

1. **Hoàn tất bước merge 4/4 lên `main`:** Mở PR và merge nhánh `feat/w14-ai-qa-report` vào `main` sau khi rà soát chéo.
2. **Chạy lại Newman trên Docker PostgreSQL 15 sau merge:** Máy chạy regression của Nguyên không cài Docker Desktop nên log [`w14-newman-postgres-report.txt`](evidence/w14-newman-postgres-report.txt) được thực thi trên Flask W14 + SQLite offline fallback (23/23 pass; bản chạy Docker PostgreSQL 15 trước đó đã lưu tại [`w13-newman-postgres-report.txt`](evidence/w13-newman-postgres-report.txt)). Cần chạy lại 1 lệnh `newman run` trên máy có Docker của TPhong/Mạnh khi dựng stack demo để xác nhận bản cuối trên PostgreSQL 15.
3. **Nộp tệp slide `.pptx` Tuần 14 & tổng duyệt:** Chốt bản trình chiếu 7–10 slides (TPhong chủ trì) và chạy tổng duyệt kịch bản demo trực tiếp theo [`demo-script-w14.md`](demo/demo-script-w14.md) trước buổi chấm.

---

## 3. Vấn đề cần hỗ trợ

* Xin ý kiến đánh giá của giảng viên sau buổi **Technical Evaluation (Giai đoạn 1)** về cấu trúc phân tầng, các API design patterns đã áp dụng và mức độ ưu tiên hoàn thiện cho giai đoạn bảo vệ cuối kỳ (Tuần 15) — đặc biệt giữa việc mở rộng chất lượng trải nghiệm Frontend/hiệu năng truy vấn hay bổ sung tính năng AI nâng cao.

---

## 4. Kế hoạch Tuần 15 & Phân công chịu trách nhiệm

| Thành viên | Đầu việc trọng tâm Tuần 15 (Hoàn thiện cuối kỳ & Tổng duyệt Bảo vệ) | Sản phẩm đầu ra dự kiến |
| :--- | :--- | :--- |
| **Mạnh** | Tiếp thu góp ý Tuần 14 trên Frontend React Web & Admin UI (tinh chỉnh UX, trạng thái loading/empty, responsive) và giữ đồng bộ 100% giữa UI, Backend và `openapi/openapi.yaml`. | Bản UI hoàn thiện trên `main`, OpenAPI lint `0` lỗi. |
| **QPhong** | Xử lý góp ý về Backend/Database (tối ưu truy vấn/index, kiểm tra log & bảo mật JWT/RBAC/IDOR), duy trì coverage ≥ 95% và bổ sung test cho mọi thay đổi mới. | Backend ổn định, báo cáo `pytest --cov` cập nhật. |
| **TPhong** | Chạy kiểm tra đóng gói full-stack Docker Compose từ đầu (`down -v && up -d --build`), chạy lại Newman trên Docker PostgreSQL 15, hoàn thiện slide bảo vệ cuối kỳ và kịch bản demo chính/dự phòng. | Môi trường Docker sẵn sàng demo, log Newman PostgreSQL 15, slide cuối kỳ. |
| **Nguyên** | Đánh giá tinh chỉnh chất lượng gợi ý AI trên tập dữ liệu mở rộng (và triển khai nâng cấp AI theo góp ý giảng viên nếu được duyệt), chạy full regression QA (pytest + Newman) và tổng hợp báo cáo tiến độ/tổng kết cuối kỳ. | Báo cáo đánh giá AI & regression cuối kỳ, báo cáo tổng kết nhóm. |
