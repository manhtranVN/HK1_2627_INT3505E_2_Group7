# Báo cáo cuối kỳ và tiến độ Tuần 15

Dự án MNP, Movie Navigator Promax, môn INT3505E, Nhóm 7. Tổng hợp: TPhong.  
Phiên bản phát hành mục tiêu `v1.0.0`, cập nhật số liệu thực đo sau khi hợp nhất Bước 2 từ ba nhánh Tuần 15 của nhóm.

## 1. So sánh yêu cầu ban đầu với kết quả cuối cùng và hạn chế

Đối chiếu phạm vi đã chốt trong [`docs/project-brief.md`](project-brief.md) với sản phẩm sau Tuần 15:

| Hạng mục theo Project Brief | Kết quả đạt được | Hạn chế và phạm vi ngoài MVP |
| :--- | :--- | :--- |
| Khám phá và lọc phim | API `/api/v1/movies` và `/genres` hỗ trợ tìm kiếm `q`, lọc `genre` và `year`, sắp xếp và phân trang `PageMeta`. React Web tích hợp đủ 21 trên 21 operations. | Tìm kiếm văn bản mới dùng khớp chuỗi SQL cơ bản, chưa có full-text search hay fuzzy ranking. |
| Auth, JWT và RBAC | Đăng ký và đăng nhập dùng Bcrypt kết hợp JWT mang `sub` và `role`, phân quyền Guest, user và admin, trả lỗi RFC 7807 kèm `traceId` khớp log JSON. Tuần 15 bổ sung rate limit 429 và security headers sau Bước 2. | Chưa có Refresh Token và danh sách thu hồi JWT khi người dùng đổi mật khẩu hoặc đăng xuất chủ động. |
| Tương tác cá nhân `/me/*` | Đủ 8 endpoint gồm `/me/preferences/genres`, `/favorites`, `/ratings` và `/watch-progress` với `PUT` idempotent, khóa ghép chống trùng, kiểm quyền qua JWT `sub` chống IDOR và ẩn phim `hidden` bằng mã 404. | Chưa hỗ trợ xóa tài khoản hoặc xuất lịch sử xem ra tệp riêng. |
| Gợi ý AI TF-IDF | `/me/recommendations` và `/movies/{id}/similar` dùng `TfidfVectorizer` và cosine similarity, tie-breaker ổn định theo `movie.id`, có đủ 3 tầng `content_based`, `genre_fallback` và `popular_fallback`. Tuần 15 tối ưu In-Memory Versioned Cache sau Bước 2. | Bộ nhớ đệm TF-IDF và bộ đếm rate limit lưu trong RAM theo từng worker process, chưa dùng Redis dùng chung khi chạy nhiều worker. Không làm collaborative filtering và deep learning vì nằm ngoài MVP. |
| Phát video mẫu | Endpoint `/media/*` hỗ trợ `Range` trả HTTP 206 Partial Content cho 3 video mẫu Blender CC BY 3.0. Nginx proxy cổng 3000 giữ nguyên header `Range`. | Chỉ phát các tệp `.mp4` mẫu cục bộ, không chuyển mã HLS hay DASH theo độ phân giải. |
| Quản trị Admin UI | Trang `/admin` cung cấp CRUD phim gồm tạo, sửa, soft-delete `hidden`, khôi phục và thêm thể loại. User thường truy cập bị chặn bằng mã 403. | Chưa có bảng thống kê lượt xem trực quan trên giao diện quản trị ngoài log và API kiểm tra. |
| Chất lượng, Lifecycle và DX | Chờ cập nhật số liệu từ Bước 2: tổng số `pytest` đạt chuẩn, tỷ lệ coverage, Newman 23 requests trên PostgreSQL 15, chỉ số p50 và p95 trước và sau tối ưu, API `/api/v2/movies` kèm RFC 8594 headers và các tài liệu Security, Performance, Lifecycle, DX. | Chờ bổ sung các mục chưa kiểm thử hoặc giới hạn từ `w15-test-report.md` và `w15-security-review.md`. |

## 2. Công việc Tuần 15 theo thành viên

| Thành viên | Nhánh Git | Nhiệm vụ chính Tuần 15 | Bằng chứng |
| :--- | :--- | :--- | :--- |
| QPhong | `feat/w15-security-rate-limit` | Rate limiting 429 trên `/auth/login` và `/auth/register`, security headers `nosniff` và `DENY`, rà soát CORS, viết `test_security_w15.py` và báo cáo Security Review 4 lớp. | Chờ cập nhật commit, file test và `docs/security/w15-security-review.md` sau Bước 2. |
| Nguyên | `feat/w15-perf-test-report` | Kịch bản load test `tests/perf/load_test.py` ở các mức 1, 10, 25 và 50 CCU, tối ưu In-Memory Versioned TF-IDF Cache và auto-invalidation, đo trước và sau tối ưu, tổng hợp Test Report và chạy Newman PostgreSQL 15. | Chờ cập nhật commit, chỉ số p50/p95, `w15-performance-evidence.md` và `w15-test-report.md` sau Bước 2. |
| Mạnh | `feat/w15-lifecycle-dx-v2` | Triển khai `GET /api/v2/movies`, gắn header RFC 8594 trên v1, viết script `tests/demo/consumer_v1_vs_v2.py`, soạn tài liệu API Lifecycle và Developer Experience Guide. | Chờ cập nhật commit, mã nguồn v2, `docs/lifecycle/` và `docs/api/` sau Bước 2. |
| TPhong | `feat/w15-release-report-slides` | Tổng hợp `CHANGELOG.md` từ Tuần 11 đến Tuần 15, viết kịch bản bảo vệ [`demo-script-w15.md`](demo/demo-script-w15.md) và báo cáo cuối kỳ, cập nhật `README.md`, nghiệm thu Docker sạch và gắn tag `v1.0.0`. | [`CHANGELOG.md`](../CHANGELOG.md), [`demo-script-w15.md`](demo/demo-script-w15.md), [`progress-week15.md`](progress-week15.md). Commit cuối và tag `v1.0.0` chốt ở Bước 3. |

## 3. Tổng kết đóng góp Git từ Tuần 11 đến Tuần 15

Số liệu nền dưới đây đo từ `git log` trên `main` tại `cd66f22`, tính từ lúc khởi tạo đồ án MNP ngày 23/11/2026 đến hết Tuần 14, không tính bài tập tuần đầu trong `old_exercise/`. Phần Tuần 15 sẽ cộng thêm ở Bước 3.

| Thành viên | Tài khoản Git | Commits Tuần 11 đến 14 | Commits Tuần 15 | Tổng commits | Merge và PR | Code review và sửa lỗi tiêu biểu |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| Mạnh | `Manh Tran` | 14 | Chờ Bước 2 | Chờ Bước 3 | 6 merges | Review và merge Tuần 12 và 13; sửa `TestingConfig.MEDIA_BASE_URL`, tách JWT khỏi request công khai trên Frontend, sửa Postman `GenrePreferences` và `entrypoint.sh` CRLF. |
| Nguyên | `ngynkybyrd` | 13 | Chờ Bước 2 | Chờ Bước 3 | 1 merge | Review và regression QA Tuần 13 và 14; sửa lỗi làm tròn tie-breaker 4 số lẻ trong `RecommendationService` tại commit `0d4d4a9` và viết báo cáo Tuần 12 đến 14. |
| QPhong | `Fmong` | 11 | Chờ Bước 2 | Chờ Bước 3 | 0 merges | Bổ sung xử lý 415, kiểm tra hostname trong `is_valid_uri`, chặn dấu gạch dưới trong `parse_int_query` tại commit `2fdcb84`; hoàn thiện logging và edge cases. |
| TPhong | `tunpogaz` | 10 | Chờ Bước 2 | Chờ Bước 3 | 3 merges | Hợp nhất và nghiệm thu Tuần 14 qua các commit `4c8376b`, `dc4db5e` và `a75b4e2`; sửa CRLF qua `.gitattributes` và `Dockerfile`, tham số hóa `SWAGGER_PORT` tại commit `ac959da`. |

## 4. Bước hoàn tất phát hành v1.0.0

Sau khi các nhánh `feat/w15-security-rate-limit`, `feat/w15-lifecycle-dx-v2` và `feat/w15-perf-test-report` hoàn thành Bước 2 và hợp nhất vào `main`, TPhong cập nhật toàn bộ số liệu thực tế, bổ sung đường dẫn tài liệu vào `README.md`, nghiệm thu dựng sạch `docker compose down -v && docker compose up -d --build`, chạy lại Newman trên PostgreSQL 15 và gắn Git tag `v1.0.0` trước buổi tổng duyệt 10 phút theo [`docs/demo/demo-script-w15.md`](demo/demo-script-w15.md).
