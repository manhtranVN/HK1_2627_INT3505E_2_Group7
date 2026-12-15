# API as a Product & Developer Experience (DX) Guide

**Sản phẩm API:** MNP — Movie Navigator Promax (`OpenAPI 3.0.3` + Streaming HTTP `206`)  
**Tài liệu Mục A.4 & B (Tuần 15)** · **Base URL:** `http://localhost:5000/api/v1` · **Swagger UI:** `http://localhost:5000/docs`

---

## 1. Định vị Giá trị cho API Consumers & Chỉ số Thành công

MNP không chỉ là backend nội bộ cho 1 ứng dụng mà đóng vai trò **Catalog + Personalization + Streaming API** sẵn sàng tích hợp:

| Nhóm Consumer | Nhu cầu tích hợp chính | Giá trị MNP cung cấp |
| :--- | :--- | :--- |
| **1. React Web SPA (`:3000`)** | Tìm kiếm, lọc phim, phát video tua nhanh, lưu yêu thích/tiến độ, gợi ý cá nhân | Response DTO gọn theo màn hình, HTTP `206` chuẩn HTML5 `<video>`, idempotent `PUT` an toàn khi retry |
| **2. Admin Studio (`/admin`)** | Quản trị danh mục phim & thể loại an toàn | RBAC `@admin_required` rõ ràng (`403`), Soft Delete + Restore bảo toàn lịch sử tương tác |
| **3. Đối tác / Ứng dụng Thứ ba** | Nhúng danh mục phim + gợi ý nội dung theo sở thích người dùng | OpenAPI nhất quán `100%`, cold-start fallback giải thích được (`reason` tiếng Việt) + chuẩn lỗi RFC 7807 |

### Bộ Chỉ số Đánh giá Thành công (SLIs / SLOs)
- **Thời gian gọi API thành công đầu tiên (TTFC):** `< 5 phút` từ lúc clone repo nhờ Docker 1 lệnh và tài khoản seed sẵn.
- **Độ nhất quán Hợp đồng:** `0` lỗi lint trên OpenAPI, `21/21` operations khớp mã nguồn và ví dụ thực tế.
- **Độ trễ & Tính sẵn sàng:** `GET /health` đạt `99.5%+` uptime trong giờ vận hành; suy luận AI TF-IDF runtime `< 20 ms` (p95) trên danh mục MVP; tỷ lệ lỗi server `5xx < 0.1%`.

---

## 2. Quickstart 5 phút (Chạy thử từ con số 0)

### Bước 1: Khởi động Backend & Database bằng Docker
```sh
cp .env.example .env
docker compose up -d --build
curl -i http://localhost:5000/api/v1/health
```

### Bước 2: Đăng nhập lấy JWT Bearer Token
Dùng tài khoản seed sẵn `minh.nguyen@example.com` / `UserDemo123!` (hoặc tự tạo mới qua `POST /api/v1/auth/register`):
```sh
curl -s -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"minh.nguyen@example.com","password":"UserDemo123!"}'
```
Phản hồi `200 OK` trả về `accessToken`, `expiresIn` (`3600s`), `tokenType: "Bearer"` và `user`. Mọi request tới `/api/v1/me/*` hoặc `/api/v1/movies` (với quyền `admin`) đính kèm header:
```http
Authorization: Bearer <ACCESS_TOKEN>
```

---

## 3. Ví dụ Request / Response Tiêu biểu (Thành công & Lỗi)

### A. Tìm kiếm phim công khai (`GET /api/v1/movies?q=Sintel&limit=1`)
```json
{
  "items": [
    {
      "id": "30000000-0000-4000-8000-000000000001",
      "title": "Sintel",
      "slug": "sintel-2010",
      "releaseYear": 2010,
      "durationMinutes": 15,
      "averageRating": 4.5,
      "ratingCount": 1,
      "hasVideo": true,
      "status": "published"
    }
  ],
  "meta": { "page": 1, "limit": 1, "totalItems": 1, "totalPages": 1, "hasNext": false, "hasPrev": false }
}
```

### B. Streaming Video chuẩn HTTP Byte-Range (`206 Partial Content`)
```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
# HTTP/1.1 206 Partial Content | Accept-Ranges: bytes | Content-Range: bytes 0-1023/4104
```

### C. Định dạng Lỗi Thống nhất RFC 7807 (`application/problem+json`)
Mọi lỗi (`400`, `401`, `403`, `404`, `409`, `415`, `422`, `500`) trả chung một cấu trúc kèm `traceId` trùng với log server:
```json
{
  "type": "https://mnp.local/errors/validation",
  "title": "Validation Error",
  "status": 422,
  "errorCode": "VALIDATION_ERROR",
  "detail": "Dữ liệu đầu vào không hợp lệ.",
  "instance": "/api/v1/me/ratings/30000000-0000-4000-8000-000000000001",
  "traceId": "9f3c2a1e-84c0-4a8e-9b1f-1234567890ab",
  "errors": [{ "field": "score", "message": "score phải từ 1.0 đến 5.0 theo bước 0.5." }]
}
```

---

## 4. Workflow Tích hợp Đầu-Cuối cho Consumer (End-to-End Flow)

Một ứng dụng mới tích hợp gợi ý phim cá nhân hóa đi qua **5 bước chuẩn**:

```sh
BASE="http://localhost:5000/api/v1"

# 1. Đăng ký tài khoản mới cho người dùng ứng dụng
TOKEN=$(curl -s -X POST "$BASE/auth/register" -H "Content-Type: application/json" \
  -d '{"email":"partner.demo@example.com","password":"PartnerDemo123!","displayName":"Partner App"}' \
  | python -c "import sys,json; print(json.load(sys.stdin)['accessToken'])")

# 2. Lấy danh sách thể loại & chọn sở thích (giải quyết cold-start -> genre_fallback)
GENRE_ID=$(curl -s "$BASE/genres" | python -c "import sys,json; print(json.load(sys.stdin)['items'][0]['id'])")
curl -s -X PUT "$BASE/me/preferences/genres" -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d "{\"genreIds\":[\"$GENRE_ID\"]}"

# 3. Lưu yêu thích (201 Created; gọi lại trả 200 OK idempotent) & chấm điểm (kích hoạt content_based)
MOVIE_ID="30000000-0000-4000-8000-000000000001"
curl -s -X PUT "$BASE/me/favorites/$MOVIE_ID" -H "Authorization: Bearer $TOKEN"
curl -s -X PUT "$BASE/me/ratings/$MOVIE_ID" -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"score":5.0}'

# 4. Nhận gợi ý cá nhân hóa kèm lý do & điểm tương đồng
curl -s "$BASE/me/recommendations?limit=5" -H "Authorization: Bearer $TOKEN"

# 5. Mở chi tiết phim lấy streamUrl (hoặc migrate sang /api/v2/movies/{id} đọc playback.streamUrl)
curl -s "$BASE/movies/$MOVIE_ID"
```

*(Xem toàn bộ mẫu response lưu sẵn tại [`docs/demo/responses/`](../demo/responses/) và collection tự động 23 requests tại [`tests/postman/mnp-week13-qa.postman_collection.json`](../../tests/postman/mnp-week13-qa.postman_collection.json)).*

---

## 5. Đề xuất Phát triển Tiếp theo & Mô hình Cung cấp Dịch vụ (Public API Model)

1. **Mô hình cung cấp dịch vụ theo gói (Tiered Access):**
   - **Free / Community Tier:** Truy cập danh mục công khai (`GET /movies`, `/genres`, `/similar`), giới hạn `60 req/phút/IP`.
   - **Partner Pro Tier (API Key + OAuth2/JWT):** Truy cập `/me/recommendations` không giới hạn theo user, webhook khi Admin xuất bản phim mới hoặc công bố bản nâng cấp `v2`, kèm SLA phản hồi `p95 < 50 ms`.
2. **Định hướng kỹ thuật hậu Tuần 15:** Chuyển sang **API v2 chính thức** (cursor pagination trên keyset DB), tách Redis cache cho Rate Limiting & Vector Index (`pgvector`), bổ sung Refresh Token rotation và chuyển mã HLS qua CDN cho nhiều độ phân giải.
