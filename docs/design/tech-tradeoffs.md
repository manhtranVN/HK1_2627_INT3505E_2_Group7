# Phân tích lựa chọn công nghệ và đánh đổi kiến trúc

## 1. Đánh đổi 1: Modular Monolith và Microservices

### 1.1. Bối cảnh và bài toán

Dự án yêu cầu hệ thống có tính module hóa cao, hợp đồng API rõ ràng và khả năng kiểm thử độc lập.

### 1.2. So sánh các phương án

| Tiêu chí đánh giá | Phương án A: Microservices phân tán | Phương án B: Modular Monolith (được chọn) |
| --- | --- | --- |
| Độ phức tạp hạ tầng | Rất cao: cần API Gateway, Service Discovery, Message Broker, Distributed Tracing. | Thấp đến trung bình: đóng gói trong 1 dịch vụ web Flask, quản lý bằng 1 Docker container. |
| Giao tiếp mạng và độ trễ | Giao tiếp qua mạng (HTTP REST hoặc gRPC) giữa các service làm tăng độ trễ và rủi ro lỗi mạng từng phần. | Thấp: giao tiếp qua lời gọi hàm nội bộ giữa các module, không phát sinh chi phí mạng. |
| Tính nhất quán dữ liệu | Phức tạp: mỗi service có DB riêng, cần triển khai Saga Pattern hoặc Two-Phase Commit khi ghi dữ liệu. | Nhất quán: dùng chung 1 cơ sở dữ liệu PostgreSQL với các bảng và ranh giới phân định rõ. |
| Chi phí triển khai và debug | Khó debug lỗi liên service; môi trường kiểm thử cục bộ nặng trên máy cá nhân. | Nhanh và dễ kiểm soát: đặt breakpoint debug trực tiếp, chạy trọn bộ bằng `docker compose up`. |
| Khả năng tách dịch vụ sau này | Đã tách sẵn. | Thuận tiện: mã nguồn tuân thủ ranh giới Controller - Service - Repository, có thể tách module `AI Recommender` thành service riêng khi cần. |

### 1.3. Quyết định và đánh đổi

* **Quyết định:** Chọn **Modular Monolith** cho giai đoạn MVP.
* **Đánh đổi:** Tất cả các module (`Auth`, `Catalog`, `Interactions`, `AI`) triển khai và mở rộng cùng một khối.
* **Biện pháp kiểm soát:** Các module không truy vấn trực tiếp bảng dữ liệu của module khác mà phải đi qua Service Interface nội bộ. Nếu yêu cầu mở rộng cần 2 service độc lập giao tiếp qua mạng, module `AI Recommender` sẽ được tách trước.

## 2. Đánh đổi 2: Tách video media khỏi cơ sở dữ liệu

### 2.1. Bối cảnh và bài toán

Nền tảng MNP cho phép người dùng xem phim trực tuyến, cần chọn cách lưu trữ tệp video demo (định dạng `.mp4`, kích thước khoảng 50 MB đến 300 MB/phim).

### 2.2. So sánh các phương án

| Tiêu chí | Lưu nhị phân trực tiếp trong PostgreSQL | Lưu video trên media server / file storage (được chọn) |
| --- | --- | --- |
| Hiệu năng I/O database | Kém: bộ nhớ RAM và cache buffer của PostgreSQL bị chiếm bởi dữ liệu video nhị phân, làm chậm truy vấn nghiệp vụ. | Tốt: PostgreSQL chỉ lưu đường dẫn tham chiếu; việc đọc/truyền video do web server tĩnh hoặc storage xử lý. |
| Kích thước và sao lưu DB | Nặng: bản sao lưu `pg_dump` phình to nhiều gigabyte, thời gian phục hồi kéo dài. | Nhẹ: bản dump DB chỉ gồm vài megabyte dữ liệu quan hệ, sao lưu nhanh. |
| Hỗ trợ HTTP Range Requests | Phức tạp: backend phải tự đọc từng dải byte từ cột BLOB để cắt đoạn theo header `Range: bytes=start-end`. | Tích hợp sẵn: máy chủ tĩnh (Nginx/Flask static) hỗ trợ sẵn mã trạng thái `206 Partial Content`, giúp trình duyệt tua video ngay. |

### 2.3. Quyết định và đánh đổi

* **Quyết định:** Tách tệp video ra khỏi database, đặt trong thư mục lưu trữ media riêng (`static/media/` hoặc Object Storage/CDN).
* **Phạm vi MVP:** Giới hạn ở 2 đến 3 video mã nguồn mở theo giấy phép Creative Commons. Chỉ các phim có tệp video tương ứng mới hiển thị nút xem; các phim còn lại dùng cho khám phá danh mục và gợi ý AI.

## 3. Đánh đổi 3: Thuật toán AI gợi ý phim

### 3.1. Bối cảnh và bài toán

Hệ thống cần gợi ý phim cá nhân hóa dựa trên sở thích thể loại, danh sách phim yêu thích và lịch sử đánh giá sao.

### 3.2. So sánh các phương án

| Tiêu chí | Deep Learning / Collaborative Filtering | Content-Based (được chọn cho MVP) |
| --- | --- | --- |
| Vấn đề cold-start (người dùng hoặc phim mới) | Kém: cần ma trận tương tác đủ lớn (người dùng phải đánh giá nhiều phim) mô hình mới học hiệu quả. | Tốt: gợi ý dựa trên thuộc tính nội dung phim (thể loại, mô tả, đạo diễn), người dùng chỉ cần chọn thể loại yêu thích là đã có kết quả. |
| Tài nguyên tính toán và huấn luyện | Tốn GPU, thời gian train lâu, khó chạy nhẹ trên máy cá nhân hoặc server chấm bài. | Nhẹ: `scikit-learn` tính ma trận TF-IDF trong vài mili-giây đến vài giây trên CPU thông thường. |
| Tính giải thích (explainability) | Hộp đen (black-box): khó giải thích trực tiếp lý do gợi ý. | Minh bạch (white-box): dễ sinh lý do cụ thể theo dữ liệu thực tế (ví dụ: *"Khớp thể loại Khoa học viễn tưởng"* hoặc *"Tương tự phim Inception đã đánh giá 5 sao"*). |

### 3.3. Quyết định và cơ chế dự phòng

* **Quyết định:** Dùng **TF-IDF + Cosine Similarity** của `scikit-learn` làm mô hình nền cho MVP.
* **Cơ chế dự phòng:** Khi người dùng chưa có tương tác nào hoặc mô-đun AI gặp lỗi tính toán, hệ thống tự chuyển sang cơ chế dự phòng với `strategy: "popular_fallback"`, trả về các phim có điểm đánh giá trung bình cao và nhiều lượt tương tác.

## 4. Đánh đổi 4: Lựa chọn tech stack và công cụ triển khai

### 4.1. Backend framework: Flask và FastAPI

Chọn **Flask** vì tính linh hoạt cao, cấu trúc gọn, không ép buộc ORM hay cơ chế validation cố định. Nhờ vậy nhóm kiểm soát chi tiết từng header HTTP, định dạng lỗi RFC 7807 (`application/problem+json`) và ranh giới các tầng theo chuẩn REST API, phù hợp với nền tảng Python sẵn có.

### 4.2. Cơ sở dữ liệu: PostgreSQL và MongoDB

Chọn **PostgreSQL 15** vì:

* Mối quan hệ giữa người dùng và phim (yêu thích, đánh giá, tiến độ xem) mang tính quan hệ nhiều-nhiều.
* PostgreSQL hỗ trợ trực tiếp các ràng buộc toàn vẹn như `UNIQUE(user_id, movie_id)` và khóa ngoại `ON DELETE CASCADE`.
* Có sẵn đường nâng cấp lên extension `pgvector` nếu sau này cần chuyển sang Semantic Search / Vector Embedding.

### 4.3. Công cụ mocking: Stoplight Prism và mock server thủ công

Chọn **Stoplight Prism + Swagger UI** theo hướng **API-First**: không cần viết mã mock thủ công. Prism đọc trực tiếp `openapi/openapi.yaml`, đối chiếu schema và `examples` để trả phản hồi mẫu, đồng thời tự trả lỗi 422/400 nếu request sai kiểu dữ liệu hoặc thiếu trường bắt buộc.

### 4.4. Kiểm thử chịu tải: Locust và Apache JMeter

Chọn **Locust** vì kịch bản kiểm thử viết bằng Python (`locustfile.py`), dễ đưa vào kho mã Git và cho phép giả lập đồng thời nhiều người dùng ảo để đo RPS, độ trễ p95 và tỷ lệ lỗi trên giao diện web.

## 5. Bảng tổng hợp đánh đổi kỹ thuật

Tổng hợp các quyết định kỹ thuật chính và hệ quả tương ứng:

| Quyết định kỹ thuật | Phương án lựa chọn | Đánh đổi chấp nhận | Lợi ích đạt được |
| --- | --- | --- | --- |
| Kiến trúc dịch vụ | Modular Monolith | Phải scale toàn bộ ứng dụng cùng nhau. | Triển khai nhanh, không có lỗi mạng nội bộ, quản lý transaction ACID đơn giản. |
| Lưu trữ video | Media storage độc lập | Cần đồng bộ đường dẫn URL giữa tệp tĩnh và DB. | DB nhẹ, sao lưu nhanh, hỗ trợ HTTP Range stream ổn định. |
| Thuật toán gợi ý | Content-based (TF-IDF) | Không nắm bắt được xu hướng cộng đồng như Collaborative Filtering. | Xử lý tốt cold-start cho phim mới, giải thích được lý do gợi ý, tốn ít RAM/CPU. |
| Định danh dữ liệu | UUID v4 | URL dài hơn, tốn thêm vài byte lưu chỉ mục trong DB. | Không lộ tổng số lượng bản ghi, tránh tấn công đoán ID tuần tự. |
| Định dạng lỗi | RFC 7807 ProblemDetails | Cần viết serializer chuẩn hóa mọi exception. | Client xử lý lỗi thống nhất tại một điểm chung trên frontend. |
