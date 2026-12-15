# Slide 6: Phần API tương tác `/me/*`

Ghi chú nội dung cho phần API tương tác `/me/*` trên Slide 6 (chưa phải kết quả demo đã chạy).

## Nội dung đưa lên slide

Đặc tả: [openapi/openapi.yaml](../../openapi/openapi.yaml), prefix `/api/v1`, JWT `sub` xác định user hiện tại.

| Method | Resource | Ý nghĩa |
|---|---|---|
| GET | `/me/favorites` | Đọc danh sách yêu thích |
| PUT / DELETE | `/me/favorites/{movieId}` | Thêm hoặc bỏ quan hệ yêu thích |
| PUT | `/me/ratings/{movieId}` | Tạo hoặc thay thế điểm đánh giá |
| PUT | `/me/watch-progress/{movieId}` | Thay thế vị trí xem tuyệt đối và trạng thái hoàn tất |
| PUT | `/me/preferences/genres` | Thay thế toàn bộ tập thể loại |

**Idempotency:** Gửi cùng `PUT` nhiều lần vẫn cho cùng trạng thái lưu trữ. Favorites chỉ giữ một quan hệ; rating thay điểm cũ; progress gửi vị trí tuyệt đối (không cộng thêm số giây); preferences thay cả tập trong một transaction.

## Ví dụ trình bày từ bản thiết kế hiện tại

- `PUT` favorite lần đầu trả `201`, lần lặp trả `200` cùng resource; không tạo trùng quan hệ.
- `PUT` rating `{"score":4.5}` trả `200`; `score=4.7` vi phạm bước `0,5`, trả `422`.
- `PUT` progress `{"positionSeconds":630,"completed":false}` trả `200`.
- Thiếu bearer token trả `401`; phim không tồn tại hoặc không được phép xem trả `404` theo từng operation.

Tên trường và mã trạng thái đã căn chỉnh theo core; các quyết định nghiệp vụ còn mở và kịch bản kiểm tra nằm trong [tài liệu bàn giao tuần 12](../handoff/qphong-week12.md).

## Q&A

`PUT` là thay thế trạng thái tài nguyên, không phải thêm một bản ghi mỗi lần gọi. `DELETE` idempotent về trạng thái cuối; không bắt buộc mọi lần gọi phải trả body hoặc status khác nhau. Mock trả example tĩnh chưa chứng minh được DB, ownership hay idempotency thực tế.
