# Hướng dẫn trải nghiệm lập trình viên (DX) và API sản phẩm

Sản phẩm API: MNP, Movie Navigator Promax (`OpenAPI 3.0.3` + Streaming HTTP `206`)
Tài liệu mục A.4 & B (Tuần 15) · Base URL: `http://localhost:5000/api/v1` · Swagger UI: `http://localhost:5000/docs`

## 1. Định vị giá trị cho API consumer và chỉ số thành công

MNP là hệ thống Catalog, Personalization và Streaming API phục vụ nhiều nhóm tích hợp:

| Nhóm consumer | Nhu cầu tích hợp chính | Thành phần MNP cung cấp |
| :--- | :--- | :--- |
| 1. React Web SPA (`:3000`) | Tìm kiếm, lọc phim, phát video tua nhanh, lưu yêu thích/tiến độ, gợi ý cá nhân | Response DTO gọn theo màn hình, HTTP `206` chuẩn HTML5 `<video>`, `PUT` idempotent an toàn khi retry |
| 2. Admin Studio (`/admin`) | Quản trị danh mục phim và thể loại | Phân quyền RBAC `@admin_required` (`403`), xóa mềm và khôi phục dữ liệu không làm mất lịch sử tương tác |
| 3. Đối tác / ứng dụng thứ ba | Nhúng danh mục phim và gợi ý nội dung theo sở thích người dùng | OpenAPI khớp `100%` với mã nguồn, cold-start fallback giải thích được (`reason` tiếng Việt) và chuẩn lỗi RFC 7807 |

### Bộ chỉ số đánh giá thành công (SLIs / SLOs)

- Thời gian gọi API thành công đầu tiên (TTFC): `< 5 phút` từ lúc clone repo nhờ chạy Docker bằng một lệnh và tài khoản seed sẵn.
- Độ nhất quán hợp đồng: `0` lỗi lint trên OpenAPI, `21/21` operations khớp mã nguồn và ví dụ thực tế.
- Độ trễ và tính sẵn sàng: `GET /health` đạt `99,5%+` uptime trong giờ vận hành; suy luận AI TF-IDF runtime `< 20 ms` (p95) trên danh mục MVP; tỷ lệ lỗi server `5xx < 0,1%`.

## 2. Chạy thử nhanh trong 5 phút

### Bước 1: Khởi động backend và database bằng Docker

```sh
cp .env.example .env
docker compose up -d --build
curl -i http://localhost:5000/api/v1/health
```

### Bước 2: Đăng nhập lấy JWT Bearer token

Sử dụng tài khoản seed sẵn `minh.nguyen@example.com` / `UserDemo123!` hoặc tạo mới qua `POST /api/v1/auth/register`:

```sh
curl -s -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"minh.nguyen@example.com","password":"UserDemo123!"}'
```

Response `200 OK` trả về `accessToken`, `expiresIn` (`3600s`), `tokenType: "Bearer"` và `user`. Mọi request tới `/api/v1/me/*` hoặc `/api/v1/movies` (với quyền `admin`) cần đính kèm header:

```http
Authorization: Bearer <ACCESS_TOKEN>
```

## 3. Ví dụ request và response tiêu biểu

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

### B. Streaming video chuẩn HTTP byte-range (`206 Partial Content`)

```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
# HTTP/1.1 206 Partial Content | Accept-Ranges: bytes | Content-Range: bytes 0-1023/4104
```

### C. Định dạng lỗi thống nhất RFC 7807 (`application/problem+json`)

Mọi mã lỗi (`400`, `401`, `403`, `404`, `409`, `415`, `422`, `500`) đều dùng chung một cấu trúc kèm `traceId` trùng với log server:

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

## 4. Luồng tích hợp end-to-end cho consumer

Một ứng dụng mới tích hợp gợi ý phim cá nhân hóa thực hiện 5 bước sau:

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

Các mẫu response lưu sẵn nằm tại [`docs/demo/responses/`](../demo/responses/) và collection tự động 23 requests nằm tại [`tests/postman/mnp-week13-qa.postman_collection.json`](../../tests/postman/mnp-week13-qa.postman_collection.json).

## 5. Đề xuất phát triển tiếp theo và mô hình cung cấp dịch vụ

1. Mô hình cung cấp dịch vụ theo gói (tiered access):
   - Free / Community Tier: truy cập danh mục công khai (`GET /movies`, `/genres`, `/similar`), giới hạn `60 req/phút/IP`.
   - Partner Pro Tier (API Key + OAuth2/JWT): truy cập `/me/recommendations` không giới hạn theo user, nhận webhook khi Admin xuất bản phim mới hoặc công bố bản nâng cấp `v2`, kèm SLA phản hồi `p95 < 50 ms`.
2. Định hướng kỹ thuật sau Tuần 15: chuyển sang API v2 chính thức (cursor pagination trên keyset DB), tách Redis cache cho Rate Limiting và Vector Index (`pgvector`), bổ sung Refresh Token rotation và chuyển mã HLS qua CDN cho nhiều độ phân giải.
