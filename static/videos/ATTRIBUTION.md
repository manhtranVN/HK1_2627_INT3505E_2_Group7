# Ghi công nguồn Video Demo

Các video mẫu phục vụ kiểm thử phát trực tuyến qua HTTP Byte-Range trong dự án MNP sử dụng tài nguyên mở từ **Blender Foundation** theo giấy phép **Creative Commons Attribution 3.0**:

- **Big Buck Bunny** — Blender Foundation, `https://peach.blender.org`, giấy phép CC BY 3.0.
- **Sintel** — Blender Foundation, `https://durian.blender.org`, giấy phép CC BY 3.0.
- **Tears of Steel** — Blender Foundation, `https://mango.blender.org`, giấy phép CC BY 3.0.

Các tệp `.mp4` trong thư mục này mặc định là tệp mẫu MP4 dung lượng nhẹ để giữ repository gọn nhẹ và kiểm thử giao thức `206 Partial Content`. Để tải bản video đầy đủ phục vụ trình chiếu trên trình duyệt, chạy lệnh:

```sh
python backend/scripts/fetch_sample_videos.py
```
