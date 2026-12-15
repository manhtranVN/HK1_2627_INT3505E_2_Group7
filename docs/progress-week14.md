# Báo cáo tiến độ tuần 14 (Technical Evaluation, giai đoạn 1)

**Movie Navigator Promax (MNP) · INT3505E · Nhóm 7**  
**Mốc báo cáo:** 08/12/2026 · **Tổng hợp:** Nguyên

Mục tiêu tuần 14 là hoàn thiện 100% phạm vi MVP đã chốt, gồm backend Flask 4 lớp, PostgreSQL 15, gợi ý AI TF-IDF và frontend React Web/Admin UI. Nhóm đồng thời chứng minh các API design patterns cùng đánh đổi kỹ thuật trên mã nguồn thật, chuẩn hóa tài liệu OpenAPI và README để dựng lại sạch bằng Docker, và hoàn tất kiểm thử tự động kèm coverage và nhật ký sửa lỗi.

## 1. Việc đã làm và bằng chứng theo thành viên

| Thành viên | Nhánh Git (merge) | Công việc hoàn thành tuần 14 | Bằng chứng (commit / code / test / tài liệu) |
| :--- | :--- | :--- | :--- |
| **Mạnh** | `feat/w14-frontend-mvp` (`4c8376b`) | Hoàn thiện frontend React 19 + Vite + TypeScript nối trực tiếp 21/21 operations `/api/v1` và `/media/*` HTTP `206` (trang khám phá, chi tiết phim kèm trình phát video, auth, gợi ý AI, thư viện cá nhân, Admin UI CRUD và RBAC `403`). Đóng gói Docker Nginx proxy giữ header `Range`, viết phân tích 4 API design patterns và đánh đổi so với tuần 12, đối soát `openapi/openapi.yaml` (`0` lỗi Redocly lint) và sửa lỗi CRLF/Postman assertion. | Commits `5eb19ef`, `bb32349`, `492a038`, `45ce6c0`, `b7547a3`, `8dedb86`, `2b0413b`; [`frontend/`](../frontend/), [`docker-compose.yml`](../docker-compose.yml), [`api-patterns-and-tradeoffs.md`](design/api-patterns-and-tradeoffs.md), [`openapi.yaml`](../openapi/openapi.yaml). |
| **QPhong** | `feat/w14-backend-hardening-tests` (`dc4db5e`) | Bổ sung structured request và error logging JSON ghi `method`, `path`, `status`, `duration_ms`, `traceId` khớp với response RFC 7807 (che toàn bộ password, JWT và `Authorization` header). Xử lý các ca biên (`415` sai `Content-Type`, URI thiếu hostname, query số nguyên chứa `_`, rating `0,5`/`5,5`/`NaN`, `limit` biên, tương tác phim `hidden` trả `404`, trang vượt `totalPages`) và viết unit/integration tests cho services và validators. | Commits `a7099fb`, `2fdcb84`, `0ec6a40`; [`logging_middleware.py`](../backend/app/logging_middleware.py), [`test_logging_and_edge_cases.py`](../tests/pytest/test_logging_and_edge_cases.py), [`test_unit_services_and_validators.py`](../tests/pytest/test_unit_services_and_validators.py). |
| **TPhong** | `feat/w14-docker-readme-slides` (`a75b4e2`) | Hoàn thiện `README.md` hướng dẫn chạy lặp lại từ bước clone, cấu hình `.env`, `docker compose up -d --build`, Alembic/seed và quy trình reset sạch dữ liệu mẫu (`docker compose down -v`). Chuẩn hóa `.gitattributes` tránh lỗi CRLF, tham số hóa `SWAGGER_PORT`, xây dựng kịch bản demo chính, phương án dự phòng offline (Flask SQLite + Vite) và điều phối deck slide kỹ thuật 7-10 trang. | Commits `ac959da`, `bcc0928`; [`README.md`](../README.md), [`.gitattributes`](../.gitattributes), [`demo-script-w14.md`](demo/demo-script-w14.md). |
| **Nguyên** | `feat/w14-ai-qa-report` *(đã tích hợp bước 4/4)* | Sửa lỗi lệch làm tròn tie-breaker trong `RecommendationService` (4 chữ số thập phân khớp serializer). Viết 10 unit tests đánh giá AI TF-IDF (xếp hạng cosine, tie-breaker `movie.id`, lọc phim `hidden`, loại trừ phim nguồn/đã tương tác, chuyển tầng `content_based` -> `genre_fallback` -> `popular_fallback`, đo độ trễ), chạy regression `pytest` + coverage và Newman 23 requests, lập bảng QA/bug-fix (7 lỗi) và báo cáo tuần 14. | Commits `0d4d4a9`, `3141b30`, `5cabbee`; [`test_unit_recommendation_service.py`](../tests/pytest/test_unit_recommendation_service.py), [`w14-pytest-coverage-report.txt`](evidence/w14-pytest-coverage-report.txt), [`w14-newman-postgres-report.txt`](evidence/w14-newman-postgres-report.txt), [`w14-qa-summary-and-bugfixes.md`](evidence/w14-qa-summary-and-bugfixes.md). |

### Tổng hợp chỉ số kỹ thuật đạt được (Technical Evaluation, giai đoạn 1)

* **Độ phủ chức năng:** 21/21 operations đúng đặc tả `openapi/openapi.yaml` (`npx @redocly/cli lint` đạt 0 lỗi), streaming video HTTP `206 Partial Content` và giao diện React Web/Admin UI nối API thật (không mock), có mẫu response thực tế tại [`docs/demo/responses/`](demo/responses/).
* **Kiểm thử tự động và coverage:** 95/95 `pytest` pass (29 unit, 66 integration/E2E/security/logging) với 99% statement coverage (`1.775/1.801` statements; `recommendation_service.py` đạt 100%); 23/23 Newman requests (40/40 assertions) pass trên backend thật sau merge.
* **Hiệu năng AI TF-IDF:** Độ trễ trung bình 6,0-6,3 ms trên 12 phim mẫu và 10,8-11,4 ms (`p95 < 16 ms`) trên danh mục mở rộng 52 phim.
* **Nhật ký sửa lỗi:** Ghi nhận và sửa 7 lỗi thực tế từ tích hợp tuần 13 sang tuần 14 (chi tiết trong [`w14-qa-summary-and-bugfixes.md`](evidence/w14-qa-summary-and-bugfixes.md)).

## 2. Việc chưa xong

1. **Chạy lại Newman trên Docker PostgreSQL 15 sau merge:** Máy chạy regression của Nguyên không cài Docker Desktop nên log [`w14-newman-postgres-report.txt`](evidence/w14-newman-postgres-report.txt) được chạy trên Flask W14 với SQLite offline fallback (23/23 pass; bản chạy Docker PostgreSQL 15 trước đó đã lưu tại [`w13-newman-postgres-report.txt`](evidence/w13-newman-postgres-report.txt)). Cần chạy lại 1 lệnh `newman run` trên máy có Docker của TPhong hoặc Mạnh khi dựng stack demo để xác nhận bản cuối trên PostgreSQL 15.
2. **Nộp tệp slide `.pptx` tuần 14 và tổng duyệt:** Chốt bản trình chiếu 7-10 slide (TPhong chủ trì) và tổng duyệt kịch bản demo trực tiếp theo [`demo-script-w14.md`](demo/demo-script-w14.md) trước buổi chấm.

## 3. Vấn đề cần hỗ trợ

* Xin ý kiến đánh giá của giảng viên sau buổi **Technical Evaluation (giai đoạn 1)** về cấu trúc phân tầng, các API design patterns đã áp dụng và mức độ ưu tiên cho giai đoạn bảo vệ cuối kỳ (tuần 15), đặc biệt giữa việc nâng chất lượng trải nghiệm frontend/hiệu năng truy vấn hay bổ sung tính năng AI nâng cao.

## 4. Kế hoạch tuần 15 và phân công chịu trách nhiệm

| Thành viên | Đầu việc chính tuần 15 (hoàn thiện cuối kỳ và tổng duyệt bảo vệ) | Sản phẩm đầu ra dự kiến |
| :--- | :--- | :--- |
| **Mạnh** | Tiếp thu góp ý tuần 14 trên frontend React Web và Admin UI (tinh chỉnh UX, trạng thái loading/empty, responsive) và giữ đồng bộ giữa UI, backend và `openapi/openapi.yaml`. | Bản UI hoàn thiện trên `main`, OpenAPI lint `0` lỗi. |
| **QPhong** | Xử lý góp ý về backend và database (tối ưu truy vấn/index, kiểm tra log và bảo mật JWT/RBAC/IDOR), duy trì coverage >= 95% và bổ sung test cho mọi thay đổi mới. | Backend ổn định, báo cáo `pytest --cov` cập nhật. |
| **TPhong** | Kiểm tra đóng gói full-stack Docker Compose từ đầu (`down -v && up -d --build`), chạy lại Newman trên Docker PostgreSQL 15, hoàn thiện slide bảo vệ cuối kỳ và kịch bản demo chính/dự phòng. | Môi trường Docker sẵn sàng demo, log Newman PostgreSQL 15, slide cuối kỳ. |
| **Nguyên** | Đánh giá, tinh chỉnh chất lượng gợi ý AI trên tập dữ liệu mở rộng (và triển khai nâng cấp AI theo góp ý giảng viên nếu được duyệt), chạy full regression QA (`pytest` + Newman) và tổng hợp báo cáo tiến độ/tổng kết cuối kỳ. | Báo cáo đánh giá AI và regression cuối kỳ, báo cáo tổng kết nhóm. |
