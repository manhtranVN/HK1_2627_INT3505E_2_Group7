# Clip cái kết thay thế cho API `/api/v1/movies/<movieId>/ai-ending`

Thư mục này chứa các clip MP4 preview cho tính năng **AI tạo cái kết thay thế**, được phục vụ trực tiếp qua endpoint `/media/endings/<filename>` với HTTP Byte-Range (`206 Partial Content`).

## Quy ước đặt tên (hỗ trợ thay bằng clip Google Flow / Veo)

1. Clip riêng theo từng sắc thái cái kết (ưu tiên cao nhất):
   - `<movie-slug>-<tone>.mp4`, với `<tone>` là `happy`, `twist`, `tragic` hoặc `open`.
   - Ví dụ: `sintel-2010-happy.mp4`, `sintel-2010-twist.mp4`, `sintel-2010-tragic.mp4`, `sintel-2010-open.mp4`.
2. Clip dự phòng chung theo phim (khi không có file riêng theo `<tone>`):
   - `<movie-slug>-ending.mp4` (ví dụ: `big-buck-bunny-2008-ending.mp4`, `tears-of-steel-2012-ending.mp4`).

Nếu xuất clip mới từ **Google Flow / Veo** theo prompt hiển thị trên giao diện và lưu đè vào đúng tên tệp theo quy ước trên (định dạng H.264/AAC MP4 `+faststart`), backend sẽ tự động phát hiện và phát trực tiếp clip đó trong trình duyệt mà không cần sửa code.
