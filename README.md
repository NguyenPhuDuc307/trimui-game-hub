# Game Hub cho TrimUI Brick Pro

Game Hub là launcher tiếng Việt cho StockOS. Bạn có thể duyệt game, chọn hệ máy, đánh dấu yêu thích, mở ứng dụng và chạy các port đã cài trên thẻ.

<a name="install"></a>

## Cài lên máy khác

1. Dùng **TrimUI Brick Pro (TG4040), màn hình 1024 × 768**, với thẻ SD đã chạy được StockOS. Bản này cần môi trường trên thẻ có `System/etc/ex_config`, Python 3.9 trở lên và các thư viện SDL2, SDL2_image, SDL2_ttf tương thích. Máy dùng để kiểm tra có Python 3.11.8. Các mẫu TrimUI và hệ điều hành khác chưa được kiểm tra.
2. Tải và giải nén [**GameHub-1.0.1-StockOS.zip**](https://github.com/NguyenPhuDuc307/trimui-game-hub/releases/download/v1.0.1/GameHub-1.0.1-StockOS.zip) trên máy tính. Tắt máy chơi game trước khi tháo thẻ, rồi cắm thẻ vào đầu đọc.
3. Mở thư mục **Apps** ở gốc thẻ. Chép thư mục **GameHub** từ thư mục **Apps** vừa giải nén vào đó. Kiểm tra trên thẻ có đúng đường dẫn `Apps/GameHub/config.json` và `Apps/GameHub/launch.sh`. Khi cập nhật bản cũ, chép đè các tệp cùng tên để giữ danh sách yêu thích và cài đặt riêng.
4. Tháo thẻ an toàn, lắp lại và bật máy. Vào **Apps → Game Hub**. Mở tab **Tất cả**, chọn một game đang có trên thẻ rồi nhấn **A** để thử.

Game Hub đọc cấu hình hệ máy từ `Emus/*/config.json`, game từ `Roms/` và port từ `Ports/*/config.json`. Máy nhận dùng bộ giả lập, game và ảnh bìa của chính thẻ đó.

## Phím điều khiển

| Phím | Thao tác |
| --- | --- |
| D-pad hoặc cần analog | Di chuyển |
| L1 / R1 | Đổi tab |
| SELECT | Mở hoặc đóng lưới của tab hiện tại. Tab Ứng dụng đã hiển thị dạng lưới. |
| A / B | Mở mục đang chọn / quay lại |
| X | Thêm hoặc bỏ yêu thích khi duyệt game ở màn hình chính |
| Y | Mở đồng hồ AOD với màn hình ở độ sáng thấp nhất và LED trang trí tắt. Nhấn Y hoặc B để trở lại độ sáng và trạng thái LED trước đó. |
| Giữ START 1,5 giây | Thoát Game Hub về StockOS |

Trong launcher, vào **Ứng dụng → Cài đặt Game Hub → Hướng dẫn** để xem lại các phím.

## Tự mở khi bật máy (tùy chọn)

Sau khi mở thử thành công từ Apps, chép `Optional/gamehub-autostart.sh` từ gói cài vào `System/starts/` trên thẻ của Brick Pro. Khi bật máy lần sau, StockOS sẽ chuyển từ menu chính sang Game Hub. Để khôi phục cách khởi động cũ, xóa riêng `System/starts/gamehub-autostart.sh` rồi khởi động lại.

## Khắc phục và gỡ cài đặt

- **Không thấy Game Hub trong Apps.** Kiểm tra thư mục có bị lồng thành `Apps/Apps/GameHub` hoặc `Apps/GameHub/GameHub` khi giải nén hay không.
- **Bấm mở rồi quay lại menu.** Xem `Apps/GameHub/hub.log` trên thẻ. Nếu thiếu `python3`, thư viện SDL hoặc chưa có `System/etc/ex_config`, kiểm tra lại bộ tệp SD StockOS dành cho đúng mẫu máy. Nếu báo không tìm thấy tay cầm, bản này cần thiết bị đầu vào mang tên `TRIMUI Player1`.
- **Thư viện trống.** Thử mở cùng game từ StockOS, rồi kiểm tra `rompath`, `extlist` và `launch` trong cấu hình hệ máy.
- **Gỡ Game Hub.** Xóa hook tự khởi động nếu đã bật. Nếu muốn giữ dữ liệu để cài lại, sao lưu `favorites.json`, `recent.json` và `preferences.json` trong `Apps/GameHub/` trước khi xóa thư mục này. Game và save nằm ngoài thư mục launcher.

## Mã nguồn và giấy phép

Giải nén gói **source**, mở terminal trong thư mục có `package.py` và chạy `python3 package.py`. Hai gói ZIP và tệp SHA-256 được tạo trong `dist/`. Trên macOS có thể kiểm tra các gói trong cùng thư mục bằng `shasum -a 256 -c SHA256SUMS.txt`.

Mã Python, shell script và ảnh giao diện đi kèm được phát hành theo [giấy phép MIT](LICENSE). Font Roboto Regular 2.137, © 2011 Google Inc., dùng [giấy phép Apache 2.0](licenses/Roboto-Apache-2.0.txt). Biểu tượng hệ máy và ảnh bìa mà launcher đọc từ thẻ thuộc về chủ sở hữu tương ứng.
