# Game Hub

<img src="icon.png" alt="Game Hub" width="64" height="64">

Game Hub là trình khởi chạy trò chơi và ứng dụng dành cho TrimUI Brick Pro chạy StockOS. Giao diện tiếng Việt cho phép duyệt thư viện theo hệ máy, truy cập trò chơi gần đây và quản lý danh sách yêu thích. Game Hub sử dụng trình giả lập, trò chơi và ảnh bìa đã có trên thẻ SD.

## Yêu cầu hệ thống

| Thành phần | Yêu cầu |
| --- | --- |
| Thiết bị đã kiểm thử | TrimUI Brick Pro (TG4040), màn hình 1024 × 768 |
| Hệ điều hành | StockOS với bộ tệp hệ thống trên thẻ SD, bao gồm `System/etc/ex_config` |
| Môi trường chạy | Python 3.9 trở lên, SDL2, SDL2_image và SDL2_ttf. Phiên bản Python đã kiểm thử là 3.11.8. |

<a name="install"></a>

## Cài đặt

1. Tải gói [GameHub-1.2.0-StockOS.zip](https://github.com/NguyenPhuDuc307/trimui-game-hub/releases/download/v1.2.0/GameHub-1.2.0-StockOS.zip) và giải nén trên máy tính.
2. Tắt TrimUI, tháo thẻ SD và kết nối thẻ với máy tính.
3. Trong thư mục vừa giải nén, mở `Apps` rồi chép thư mục `GameHub` vào thư mục `Apps` ở gốc thẻ. Đường dẫn sau khi chép phải là `Apps/GameHub/config.json`.
4. Ngắt kết nối thẻ an toàn, lắp lại thẻ và khởi động TrimUI. Chọn **Apps → Game Hub**. Để kiểm tra thư viện, mở tab **Tất cả**, chọn một trò chơi và nhấn **A**.

### Cập nhật

Thoát Game Hub bằng cách giữ **START** trong 1,5 giây. Thực hiện lại các bước cài đặt và chỉ chép đè các tệp có trong gói mới. Nếu trình quản lý tệp yêu cầu chọn cách xử lý thư mục, chọn **hợp nhất** để giữ các tệp dữ liệu hiện có.

### Khởi động cùng StockOS

Sau khi xác nhận Game Hub mở được từ menu **Apps**, chép `Optional/gamehub-autostart.sh` từ gói cài đặt vào `System/starts/` trên thẻ SD. Từ lần khởi động tiếp theo, StockOS sẽ tự mở Game Hub. Để tắt tùy chọn này, xóa `System/starts/gamehub-autostart.sh`.

## Sử dụng

| Phím | Chức năng |
| --- | --- |
| D-pad hoặc cần analog | Di chuyển vùng chọn |
| L1 / R1 | Trong tab **Hệ máy**, chuyển sang hệ trước hoặc sau |
| ↑ rồi ← / → | Chọn tab. Nhấn ↓ hoặc A để duyệt nội dung. Trong lưới ứng dụng, nhấn ↑ từ hàng đầu. |
| SELECT | Mở hoặc đóng lưới lựa chọn của tab hiện tại. Tab **Ứng dụng** luôn dùng bố cục lưới. |
| A | Mở mục đang chọn |
| B | Đóng menu hoặc đồng hồ. Ở màn chính, về **Gần đây**. |
| X | Thêm hoặc bỏ trò chơi đang chọn khỏi danh sách yêu thích trên màn hình chính |
| Y | Bật hoặc tắt chế độ đồng hồ (AOD) |
| Giữ START 1,5 giây | Thoát Game Hub về StockOS |

Trong **Ứng dụng → Cài đặt Game Hub**, chọn **Mặt đồng hồ AOD** để đổi mặt đồng hồ. Ở mặt **Xưởng gỗ mùa xuân**, người thợ mang gỗ và thang ra sửa từng chữ số mỗi khi đổi phút. Các thanh cùng kích thước có thể xoay 90° để dùng lại. Gỗ dư được mang về nhà.

Chọn **Xem thử đổi phút**, dùng trái/phải để chọn một trong ba lượt đổi giờ rồi nhấn **A**. Trong lúc xem, **SELECT** tạm dừng hoặc tiếp tục, **A** phát lại và **B** quay về Cài đặt.

Gói phát hành dùng đồ họa mặc định. Các cảnh mùa hạ, thu và đông xuất hiện khi có ảnh cảnh tương ứng trong thư mục ứng dụng. Nếu cập nhật máy đã có bộ cảnh riêng, giữ lại các tệp `farm-*-local.png` khi hợp nhất thư mục.

Khi AOD hoạt động, Game Hub giữ máy thức, đặt độ sáng màn hình theo mục **Độ sáng AOD** trong cài đặt (Thấp nhất, Thấp, Vừa, Cao hoặc Theo máy; mặc định Thấp nhất) và tắt LED trang trí. Khi thoát AOD, ứng dụng khôi phục độ sáng và trạng thái LED trước đó.

### Mặt AOD Chứng khoán

Mặt **Chứng khoán** là một màn hình do máy chủ VNLab Stock dựng: Game Hub chỉ tải đường dẫn kênh rồi vẽ đúng những gì máy chủ gửi về (mặc định gồm VN-Index và VN30, tài sản và lãi/lỗ hôm nay, các mã đang giữ, danh sách theo dõi và trạng thái AI tự giao dịch). Vì bố cục và nội dung nằm ở máy chủ, khi cần đổi giao diện chỉ sửa ở máy chủ, không phải chép lại Game Hub. Máy chủ cũng quyết định chu kỳ tải lại (mặc định 30 giây trong phiên, 2 phút ngoài phiên).

1. Trong Stock, mở **Cài đặt → MCP cho AI bên ngoài** và tạo một token (bắt đầu bằng `vst_`).
2. Trên TrimUI, mở **Ứng dụng → Cài đặt Game Hub → Kênh chứng khoán**, nhấn **A** và nhập đường dẫn kênh dạng `https://<máy chủ Stock>/api/aod/screen?key=vst_...`. Dùng **A** để nhập ký tự, **X** để xoá, **L1/R1** để đổi chữ hoa, **SELECT** để lưu. Nếu chỉ nhập địa chỉ máy chủ, Game Hub tự dùng `/api/aod/screen`.
3. Bật Wi-Fi, chọn **Mặt đồng hồ AOD → Chứng khoán**, rồi nhấn **Y** để mở AOD.

Đường dẫn được lưu trong `Apps/GameHub/stock.json`; bạn cũng có thể chép `stock.example.json` thành `stock.json` trên máy tính và sửa trường `url` để khỏi gõ bằng tay cầm. Đường dẫn chứa khoá đọc dữ liệu tài khoản Stock của bạn, không chia sẻ tệp này. Có thể tách khoá ra trường `token` (gửi qua header thay vì nằm trong đường dẫn). Nếu màn hình báo không xác thực được chứng chỉ máy chủ, thêm trường `cafile` trỏ tới tệp chứng chỉ gốc (PEM) trên thẻ, ví dụ `"cafile": "/mnt/SDCARD/Apps/GameHub/cacert.pem"`.

## Khắc phục sự cố

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| Game Hub không xuất hiện trong **Apps** | Kiểm tra `config.json` và `launch.sh` nằm trực tiếp trong `Apps/GameHub/`. |
| Mở ứng dụng rồi lập tức quay về StockOS | Kiểm tra `System/etc/ex_config` trên thẻ. Nếu đã có `Apps/GameHub/hub.log`, xem thông báo lỗi Python, thư viện SDL hoặc thiết bị điều khiển. Game Hub nhận tay cầm qua tên `TRIMUI Player1`. |
| Thiếu trò chơi hoặc hệ máy | Thử mở trò chơi từ StockOS. Đối chiếu vị trí ROM trong `Roms/` với `rompath`, phần mở rộng với `extlist` và đường dẫn trình giả lập với `launch` trong `Emus/<hệ máy>/config.json`. |
| Thiếu trò chơi ở tab **Ports** | Kiểm tra cấu hình `Ports/<tên port>/config.json` và tệp khởi chạy mà trường `launch` trỏ tới. |

## Gỡ cài đặt

1. Xóa `System/starts/gamehub-autostart.sh` nếu đã bật chế độ khởi động cùng StockOS.
2. Để sử dụng lại dữ liệu cá nhân khi cài lại, sao lưu `favorites.json` (yêu thích), `recent.json` (lịch sử) và `preferences.json` (cài đặt) từ `Apps/GameHub/`.
3. Xóa thư mục `Apps/GameHub/`. Trò chơi và dữ liệu lưu của trình giả lập nằm ngoài thư mục này.

## Đóng gói từ mã nguồn

Tại thư mục gốc của dự án, chạy:

```sh
python3 package.py
```

Thư mục `dist/` chứa gói cài đặt StockOS, gói mã nguồn và tệp `SHA256SUMS.txt`. Để kiểm tra các gói trên macOS, chạy:

```sh
cd dist
shasum -a 256 -c SHA256SUMS.txt
```

## Giấy phép

Mã nguồn, biểu tượng Game Hub và hình ảnh giao diện đi kèm được phát hành theo [giấy phép MIT](LICENSE). Phông chữ Roboto Regular 2.137 (© 2011 Google Inc.) sử dụng [giấy phép Apache 2.0](licenses/Roboto-Apache-2.0.txt). Biểu tượng hệ máy và ảnh bìa đọc từ thẻ SD thuộc về chủ sở hữu tương ứng.
