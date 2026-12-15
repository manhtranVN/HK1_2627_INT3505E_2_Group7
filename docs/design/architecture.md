# Kiến trúc hệ thống MNP (Movie Navigator Promax)

Tài liệu đặc tả kiến trúc kỹ thuật và thiết kế dịch vụ cho dự án MNP (Movie Navigator Promax).

## 1. Tổng quan kiến trúc

Hệ thống Movie Navigator Promax áp dụng kiến trúc **Modular Monolith** kết hợp thiết kế **API-First**, tách biệt rõ ràng giữa client, backend service và tầng lưu trữ dữ liệu.

![Mô hình kiến trúc phần mềm](./architecture.png)

## 2. Phân tầng nội bộ backend

Bên trong mỗi module của Flask backend, mã nguồn tuân theo mô hình phân tách 3 lớp **Resource/Controller -> Service -> Repository/Data Access**, kết hợp tầng **Schema/Serialization** để tránh lộ cấu trúc cơ sở dữ liệu qua API công khai:

![Mô hình phân tầng nội bộ](./backend-layer.png)

## 3. Ranh giới và trách nhiệm của các module

| Module | Phạm vi endpoint | Trách nhiệm chính | Ràng buộc nghiệp vụ |
| --- | --- | --- | --- |
| **Auth & Identity** | `/auth/register`, `/auth/login`, `/auth/me` | Quản lý tài khoản, mã hóa mật khẩu Bcrypt, cấp phát và xác thực JWT Bearer Token. | Không trả `passwordHash` ra ngoài. Phân tách 3 vai trò: `Guest`, `user`, `admin`. |
| **Catalog & Admin** | `/movies`, `/movies/{id}`, `/genres` | Tra cứu danh mục, tìm kiếm theo `q`, lọc theo `genre` và `year`, phân trang `PageMeta`, thêm/sửa/ẩn phim. | Định danh bằng UUID v4. Phim `status: hidden` trả về `404 Not Found` với `Guest` và `user`. Xóa phim là Soft Delete (`204 No Content`). |
| **User Interactions** | `/me/favorites/*`, `/me/ratings/*`, `/me/watch-progress/*`, `/me/preferences/*` | Lưu tương tác cá nhân của người dùng đã đăng nhập: phim yêu thích, đánh giá sao từ 0,5 đến 5,0, vị trí video đang xem dở. | **Idempotency:** gọi lặp `PUT` cùng tài nguyên không tạo thêm bản ghi. Lấy `userId` từ claim `sub` trong JWT để chống IDOR. |
| **AI Recommendation** | `/me/recommendations`, `/movies/{id}/similar` | Tính danh sách phim gợi ý cá nhân hóa dựa trên nội dung và phim tương tự. | Suy luận từ ma trận TF-IDF và vector thể loại/mô tả. Khi người dùng mới hoặc AI gặp sự cố, hệ thống chuyển sang trả top phim phổ biến kèm `strategy: "popular_fallback"`. |

## 4. Kiến trúc lưu trữ dữ liệu và video media

### 4.1. Cơ sở dữ liệu quan hệ

* **Khóa chính UUID v4:** Các bảng nghiệp vụ (`users`, `movies`, `genres`) dùng UUID v4 ngẫu nhiên làm khóa chính để không lộ quy mô dữ liệu và tránh tấn công đoán ID tuần tự.
* **Toàn vẹn quan hệ:**
  * Bảng nối nhiều-nhiều `movie_genres` có ràng buộc khóa ngoại `CASCADE` và khóa chính ghép `(movie_id, genre_id)`.
  * Các bảng tương tác `favorites`, `ratings`, `watch_progress` có ràng buộc `UNIQUE(user_id, movie_id)`.
* **Chỉ mục:** Đánh chỉ mục B-Tree trên `(status, release_year)`, `(title)` và các khóa ngoại để tăng tốc truy vấn lọc danh mục phim.

### 4.2. Lưu trữ và phát video media

* **Nguyên tắc thiết kế:** Không lưu dữ liệu nhị phân của video vào PostgreSQL.
* **Nơi lưu trữ:** Các tệp video `.mp4` đặt trong thư mục máy chủ tĩnh (`static/videos/`) hoặc Object Storage/CDN.
* **Cơ chế phát:** Hỗ trợ **HTTP Byte-Range Requests**:
  * Khi client gửi header `Range: bytes=0-1048575`, server trả về mã `206 Partial Content` kèm `Content-Range: bytes 0-1048575/52428800`.
  * Trình phát video trên React nhờ đó tua nhanh và phát từng đoạn mà không phải tải toàn bộ tệp về bộ nhớ.
* **Phạm vi MVP:** Giới hạn ở 2 đến 3 video mã nguồn mở. Giao diện chỉ bật nút phát cho các phim có video thực tế.

## 5. Luồng dữ liệu người dùng end-to-end

Sơ đồ tuần tự minh họa luồng nghiệp vụ từ phía client consumer:

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant React as React Web App
    participant Flask as Flask REST API (/api/v1)
    participant DB as PostgreSQL
    participant Media as Media Static Server
    participant AI as AI Engine (Vector Cache)

    %% 1. Authentication
    Note over User, React: 1. Đăng ký & Đăng nhập
    User->>React: Nhập email & mật khẩu
    React->>Flask: POST /api/v1/auth/login
    Flask->>DB: Query user by email & verify Bcrypt
    DB-->>Flask: User record (role: user, id: UUID)
    Flask-->>React: 200 OK + JWT Access Token

    %% 2. Browse Catalog
    Note over User, React: 2. Khám phá Danh mục
    User->>React: Mở trang chủ / Lọc phim
    React->>Flask: GET /api/v1/movies?genre=action&page=1&limit=20
    Flask->>DB: Query movies (status = published) with PageMeta
    DB-->>Flask: Danh sách 20 phim + PageMeta
    Flask-->>React: 200 OK { items: [...], meta: {...} }
    React-->>User: Hiển thị lưới poster phim

    %% 3. Play Video & Track Progress
    Note over User, React: 3. Xem phim & Cập nhật tiến độ
    User->>React: Chọn phim & bấm Xem
    React->>Flask: GET /api/v1/movies/{id}
    Flask-->>React: 200 OK { title, streamUrl, genres, ... }
    React->>Media: GET streamUrl (Header Range: bytes=0-...)
    Media-->>React: 206 Partial Content (Video chunk)
    React-->>User: Phát video trên Video Player
  
    loop Mỗi 10-30 giây khi xem
        React->>Flask: PUT /api/v1/me/watch-progress/{id} (positionSeconds: 120)
        Note right of Flask: Lấy userId từ JWT claim 'sub'
        Flask->>DB: Upsert watch_progress (user_id, movie_id, 120s)
        Flask-->>React: 200 OK
    end

    %% 4. Interaction & Recommendation
    Note over User, React: 4. Đánh giá & Nhận gợi ý
    User->>React: Đánh giá phim 5 sao & Yêu thích
    React->>Flask: PUT /api/v1/me/ratings/{id} { score: 5.0 }
    Flask->>DB: Upsert rating record
    Flask-->>React: 200 OK
  
    User->>React: Mở mục "Gợi ý dành cho bạn"
    React->>Flask: GET /api/v1/me/recommendations
    Flask->>DB: Lấy danh sách thể loại & phim user thích
    Flask->>AI: Tính Cosine Similarity với vector phim
    AI-->>Flask: Top-K movie_ids + scores + reasons
    Flask->>DB: Truy vấn metadata của Top-K phim
    Flask-->>React: 200 OK { items: [...], strategy: "content_based", modelVersion: "1.0" }
    React-->>User: Hiển thị hàng phim cá nhân hóa
```

## 6. Khả năng tách thành microservices

Dù triển khai dưới dạng **Modular Monolith** trong giai đoạn đồ án, hệ thống đã cô lập ranh giới dữ liệu giữa các module để có thể tách thành 2 microservices độc lập khi cần:

1. **Core API Service:** Quản lý user, catalog, interactions và phát hành JWT token.
2. **Recommendation Microservice:** Lưu trữ mô hình AI và ma trận vector riêng, giao tiếp với Core API qua HTTP REST nội bộ hoặc Message Queue kèm cơ chế đồng bộ snapshot dữ liệu và Circuit Breaker / Fallback tự động.
