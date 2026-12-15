# Quản lý vòng đời API (API lifecycle plan & migration v1 → v2)

Dự án: MNP (Movie Navigator Promax) | Tài liệu mục A.3 & B (Tuần 15)
Contract hiện hành: `/api/v1` ([`openapi/openapi.yaml`](../../openapi/openapi.yaml)) · Preview: `/api/v2` ([`openapi/openapi-v2-preview.yaml`](../../openapi/openapi-v2-preview.yaml))

## 1. Cơ chế đánh phiên bản (versioning)

MNP kết hợp 2 tầng đánh phiên bản để giữ ổn định hạ tầng URL trong khi vẫn cập nhật được chi tiết contract:

1. URI major versioning (`/api/v1`, `/api/v2`): định tuyến trực tiếp tại [`backend/app/api/__init__.py`](../../backend/app/api/__init__.py). Chỉ tăng major (`v1` → `v2`) khi phát sinh thay đổi không tương thích ngược (breaking change).
2. Semantic versioning trên đặc tả và release (`MAJOR.MINOR.PATCH`): trường `info.version` trong OpenAPI và biến `API_VERSION` (`1.0.0`) dùng cho các bản minor/patch không làm gãy consumer cũ.

## 2. Phân loại thay đổi: tương thích ngược và breaking change

| Loại thay đổi | Ví dụ cụ thể trên MNP | Tương thích ngược? | Cách xử lý |
| :--- | :--- | :---: | :--- |
| Non-breaking (additive) | Thêm trường optional mới trong JSON response (ví dụ `apiVersion`), thêm query param optional, thêm endpoint mới `/me/*`, mở rộng tài nguyên | Có | Cập nhật ngay trên `/api/v1`, giữ nguyên contract cũ |
| Breaking change | Đổi cấu trúc field (`streamUrl` phẳng sang `playback.streamUrl`), đổi tên hoặc kiểu field (`averageRating` sang `rating.average`), đổi cấu trúc phân trang (`meta` sang `pagination.cursor`), đổi status code hoặc bắt buộc field request mới | Không | Bắt buộc mở tiền tố `/api/v2`, chạy song song `v1` kèm cảnh báo Deprecation |

## 3. Kịch bản thực tế: chuyển đổi `v1 → v2` trên danh mục phim

MNP triển khai kịch bản `v1 → v2` trên nhóm endpoint `/movies` ([`backend/app/api/movies_v2.py`](../../backend/app/api/movies_v2.py)) để kiểm chứng tác động lên consumer:

| Điểm thay đổi | `/api/v1/movies` (ổn định) | `/api/v2/movies` (preview) | Tác động nếu consumer v1 gọi thẳng v2 |
| :--- | :--- | :--- | :--- |
| Phân trang danh sách | `page` / `limit` trả về object `meta` (`totalPages`, `hasNext`) | `cursor` / `limit` trả về object `pagination` (`nextCursor`, `hasMore`) | Code đọc `res["meta"]["totalPages"]` gặp `KeyError` |
| Điểm đánh giá | Phẳng: `averageRating`, `ratingCount` | Lồng: `rating: { average, count }` | Code đọc `item["averageRating"]` gặp `KeyError` |
| Luồng phát video (`/{id}`) | Phẳng: `streamUrl`, `hasVideo` | Lồng: `playback: { streamUrl, hasVideo, rangeSupported }` | Trình phát đọc `detail["streamUrl"]` bị lỗi không phát được |

Minh họa chạy trực tiếp: thực thi `python tests/demo/consumer_v1_vs_v2.py` (xem [`tests/demo/consumer_v1_vs_v2.py`](../../tests/demo/consumer_v1_vs_v2.py)) để kiểm chứng `v1` hoạt động bình thường với header cảnh báo, consumer `v1` trỏ nhầm sang `v2` gặp `KeyError: 'streamUrl'`, và consumer đã migrate chạy thông suốt trên `v2`.

## 4. Kế hoạch deprecation, sunset và thông báo consumer

Quá trình chuyển đổi từ `v1` sang `v2` đi theo lộ trình 4 giai đoạn để tránh gián đoạn đột ngột cho React Web và đối tác ngoài:

1. Giai đoạn 1: công bố và dual-run (hiện tại). Mở song song `/api/v1` và `/api/v2`. Mọi phản hồi `GET /api/v1/movies` và `GET /api/v1/movies/{id}` trả kèm 3 header chuẩn RFC 8594:
   - `Deprecation: true`
   - `Sunset: Wed, 30 Jun 2027 23:59:59 GMT`
   - `Link: </api/v2/movies>; rel="successor-version"`
2. Giai đoạn 2: thông báo đa kênh tới consumer.
   - Gắn chú thích trực tiếp trong Swagger UI (`/openapi.yaml`) và [`docs/api/developer-experience-guide.md`](../api/developer-experience-guide.md).
   - Cập nhật mục `BREAKING CHANGES` trong `CHANGELOG.md` ở mỗi Git Release Tag.
   - Giám sát Structured JSON Log theo `path` để liệt kê IP/Client còn gọi `/api/v1/movies` trước khi hết hạn Sunset.
3. Giai đoạn 3: cửa sổ migration (`>= 6 tháng` trước Sunset). Giữ `100%` dữ liệu và tính năng tương đương giữa `v1` và `v2` để đối tác chuyển sang `pagination.nextCursor` và `playback.streamUrl`.
4. Giai đoạn 4: ngừng phục vụ `v1` (post-sunset). Trả về `410 Gone` theo chuẩn `application/problem+json` kèm trường `successorUrl: "/api/v2/movies"` sau khi lượng gọi `v1` giảm xuống dưới ngưỡng an toàn.

## 5. Quy trình release, vận hành và bảo trì sau triển khai

- Release workflow: hoàn thiện code trên nhánh `feat/*`, chạy bắt buộc `pytest` (`>= 95` cases), `newman`, `@redocly/cli lint` đạt `0` lỗi, sau đó merge pull request vào `main`, dựng kiểm thử sạch `docker compose down -v && docker compose up -d --build`, gắn tag Semantic Version (`v1.0.0`) và cập nhật `CHANGELOG.md`.
- Monitoring và incident response:
  - Sức khỏe dịch vụ: poll `GET /api/v1/health` (kiểm tra kết nối PostgreSQL thật, dùng trong Docker `healthcheck`).
  - Truy vết sự cố: mọi lỗi từ backend đều gắn `traceId` UUID v4 đồng bộ giữa JSON response RFC 7807 và stdout JSON log ([`backend/app/logging_middleware.py`](../../backend/app/logging_middleware.py)), không ghi lộ mật khẩu hay JWT token.
  - Xử lý sự cố khẩn: nếu lỗi xuất phát từ thay đổi migration DB hoặc endpoint mới, lọc `traceId` trên `docker compose logs backend`, rollback image hoặc chạy `alembic downgrade -1`, và fallback tạm về SQLite mode khi hạ tầng DB gián đoạn.
- Bảo trì: tách lớp Schema/DTO riêng (`schemas/`) để nâng cấp API không làm thay đổi schema bảng dùng chung, đồng thời giữ tách ranh giới Repo nhằm sẵn sàng tách microservice gợi ý AI khi lưu lượng tăng cao.
