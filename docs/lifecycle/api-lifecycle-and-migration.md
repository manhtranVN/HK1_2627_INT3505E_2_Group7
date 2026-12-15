# Quản lý Vòng đời API (API Lifecycle Plan & Migration v1 → v2)

**Dự án:** MNP — Movie Navigator Promax | **Tài liệu Mục A.3 & B (Tuần 15)**  
**Contract hiện hành:** `/api/v1` ([`openapi/openapi.yaml`](../../openapi/openapi.yaml)) · **Preview:** `/api/v2` ([`openapi/openapi-v2-preview.yaml`](../../openapi/openapi-v2-preview.yaml))

---

## 1. Chiến lược Đánh phiên bản (Versioning Strategy)

MNP kết hợp **2 tầng đánh phiên bản** nhằm tách biệt ổn định hạ tầng URL với tiến hóa chi tiết contract:

1. **URI Major Versioning (`/api/v1`, `/api/v2`):** Định tuyến trực tiếp tại [`backend/app/api/__init__.py`](../../backend/app/api/__init__.py). Chỉ tăng major (`v1` → `v2`) khi có thay đổi không tương thích ngược (**breaking change**).
2. **Semantic Versioning trên Đặc tả & Release (`MAJOR.MINOR.PATCH`):** Trường `info.version` trong OpenAPI và biến `API_VERSION` (`1.0.0`) dùng cho minor/patch releases không làm gãy consumer cũ.

---

## 2. Phân loại Thay đổi: Backward-Compatible vs Breaking Change

| Loại thay đổi | Ví dụ cụ thể trên MNP | Tương thích ngược? | Cách xử lý |
| :--- | :--- | :---: | :--- |
| **Non-breaking (Additive)** | Thêm trường optional mới trong JSON response (ví dụ `apiVersion`), thêm query param optional, thêm endpoint mới `/me/*`, mở rộng tài nguyên | **Có** | Cập nhật ngay trên `/api/v1`, giữ nguyên contract cũ |
| **Breaking Change** | Đổi cấu trúc field (`streamUrl` phẳng → `playback.streamUrl`), đổi tên/kiểu field (`averageRating` → `rating.average`), đổi cấu trúc phân trang (`meta` → `pagination.cursor`), đổi status code hoặc bắt buộc field request mới | **Không** | Bắt buộc mở tiền tố `/api/v2`, chạy song song `v1` kèm cảnh báo Deprecation |

---

## 3. Kịch bản Thực tế: Chuyển đổi `v1 → v2` trên Danh mục Phim

MNP triển khai thực tế kịch bản `v1 → v2` trên nhóm endpoints `/movies` ([`backend/app/api/movies_v2.py`](../../backend/app/api/movies_v2.py)) để kiểm chứng tác động lên consumer:

| Điểm thay đổi | `/api/v1/movies` (Ổn định) | `/api/v2/movies` (Preview) | Tác động nếu consumer v1 gọi thẳng v2 |
| :--- | :--- | :--- | :--- |
| **Phân trang danh sách** | `page` / `limit` -> object `meta` (`totalPages`, `hasNext`) | `cursor` / `limit` -> object `pagination` (`nextCursor`, `hasMore`) | Code đọc `res["meta"]["totalPages"]` gặp `KeyError` |
| **Điểm đánh giá** | Phẳng: `averageRating`, `ratingCount` | Lồng: `rating: { average, count }` | Code đọc `item["averageRating"]` gặp `KeyError` |
| **Luồng phát video (`/{id}`)** | Phẳng: `streamUrl`, `hasVideo` | Lồng: `playback: { streamUrl, hasVideo, rangeSupported }` | Trình phát đọc `detail["streamUrl"]` bị lỗi không phát được |

> **Minh họa chạy trực tiếp:** Thực thi `python tests/demo/consumer_v1_vs_v2.py` (xem [`tests/demo/consumer_v1_vs_v2.py`](../../tests/demo/consumer_v1_vs_v2.py)) để thấy `v1` hoạt động bình thường với header cảnh báo, consumer `v1` trỏ nhầm sang `v2` gặp `KeyError: 'streamUrl'`, và consumer đã migrate chạy thông suốt trên `v2`.

---

## 4. Kế hoạch Deprecation, Sunset & Thông báo Consumer

Khi chuyển đổi từ `v1` sang `v2`, nhóm áp dụng lộ trình **4 giai đoạn** (chống gãy đột ngột ở React Web và đối tác ngoài):

1. **Giai đoạn 1 — Công bố & Dual-Run (Hiện tại):** Mở song song `/api/v1` và `/api/v2`. Mọi phản hồi `GET /api/v1/movies` và `GET /api/v1/movies/{id}` trả kèm 3 header chuẩn **RFC 8594**:
   - `Deprecation: true`
   - `Sunset: Wed, 30 Jun 2027 23:59:59 GMT`
   - `Link: </api/v2/movies>; rel="successor-version"`
2. **Giai đoạn 2 — Thông báo đa kênh tới Consumer:**
   - Gắn chú thích trực tiếp trong Swagger UI (`/openapi.yaml`) và [`docs/api/developer-experience-guide.md`](../api/developer-experience-guide.md).
   - Cập nhật mục `BREAKING CHANGES` trong `CHANGELOG.md` ở mỗi Git Release Tag.
   - Giám sát Structured JSON Log theo `path` để liệt kê IP/Client còn gọi `/api/v1/movies` trước khi hết hạn Sunset.
3. **Giai đoạn 3 — Cửa sổ Migration (`>= 6 tháng` trước Sunset):** Giữ `100%` dữ liệu và tính năng tương đương giữa `v1` và `v2`; đối tác tự chuyển đổi sang `pagination.nextCursor` và `playback.streamUrl`.
4. **Giai đoạn 4 — Ngừng phục vụ `v1` (Post-Sunset):** Trả `410 Gone` theo chuẩn `application/problem+json` kèm trường `successorUrl: "/api/v2/movies"` sau khi lượng gọi `v1` giảm dưới ngưỡng an toàn.

---

## 5. Quy trình Release, Vận hành & Bảo trì Sau triển khai

* **Release Workflow:** Code hoàn thiện trên nhánh `feat/*` -> chạy bắt buộc `pytest` (`>= 95` cases), `newman`, `@redocly/cli lint` đạt `0` lỗi -> Merge PR vào `main` -> Dựng kiểm thử sạch `docker compose down -v && docker compose up -d --build` -> Gắn tag Semantic Version (`v1.0.0`) và cập nhật `CHANGELOG.md`.
* **Monitoring & Incident Response:**
  - **Sức khỏe dịch vụ:** Poll `GET /api/v1/health` (kiểm tra kết nối PostgreSQL thật, dùng trong Docker `healthcheck`).
  - **Truy vết sự cố:** Mọi lỗi từ Backend đều gắn `traceId` UUID v4 đồng bộ giữa JSON response RFC 7807 và stdout JSON log ([`backend/app/logging_middleware.py`](../../backend/app/logging_middleware.py)); không bao giờ ghi lộ mật khẩu hay JWT token.
  - **Xử lý sự cố khẩn:** Nếu lỗi xuất phát từ thay đổi migration DB hoặc endpoint mới: (1) lọc `traceId` trên `docker compose logs backend`, (2) rollback image hoặc `alembic downgrade -1`, (3) fallback tạm về SQLite mode khi khẩn cấp nếu hạ tầng DB gián đoạn.
* **Bảo trì:** Đảm bảo không làm thay đổi schema bảng dùng chung khi nâng cấp API bằng lớp Schema/DTO riêng biệt (`schemas/`), giữ tách ranh giới Repo để có thể tách microservice gợi ý AI khi lưu lượng tăng cao.
