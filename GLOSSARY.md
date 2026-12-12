# spruceOS PyUI

Giao diện menu PyUI trên máy chơi game cầm tay (OTA update, updater, theme theo máy).

## Language

**Ô fill**:
Ô vuông đã tải trong thanh tiến trình, màu nhấn của theme.
_Avoid_: ô sáng, ô đặc, ô trắng

**Ô track**:
Ô vuông chưa tải trong thanh tiến trình, cùng hue với ô fill nhưng pha tối để luôn phân biệt được.
_Avoid_: ô nền, ô mờ, ô xám

**progress reading**:
Một lần báo tiến độ của một công việc, gắn với **loading screen** đang được cập nhật.
_Avoid_: progress update, progress event

**loading screen**:
Màn hình đang hiển thị tiến độ của một công việc, ví dụ tải OTA hoặc tối ưu art.
_Avoid_: surface, progress surface

**progress renderer**:
Nơi duy nhất chuyển một **progress reading** thành nội dung hiển thị trên **loading screen**.
_Avoid_: seam, draw helper

**loading frame**:
Một ảnh chỉ báo trong bộ ảnh đi kèm **loading screen**, được chọn theo percent của **progress reading**.
_Avoid_: ảnh 87%, icon cây, frame indicator

**font fallback**:
Cơ chế vẽ ký tự mà font theme thiếu bằng font dự phòng cùng cỡ lúc render, để không còn ô vuông.
_Avoid_: font thay thế, font dự phòng sai cỡ

**font graft**:
Thao tác chèn outline glyph từ font nguồn vào file font theme lúc đóng gói, tạo bản dẫn xuất mang glyph đó.
_Avoid_: patch font, vá font, chèn glyph

**font nguồn**:
Font cung cấp outline cho thao tác font graft; nó không bị sửa và không phải font theme nhận glyph.
_Avoid_: donor, font gốc

**tofu**:
Ô vuông □ hiện thay cho ký tự khi font đang dùng thiếu glyph đó.
_Avoid_: ô lỗi, ký tự rác

**run**:
Đoạn ký tự liên tiếp trong một chuỗi được vẽ bằng cùng một font (primary hoặc fallback).
_Avoid_: đoạn chữ, chunk

**symbol font**:
Font giao diện dùng chủ đích cho glyph nút và phím, khác với font theme dùng cho chữ thường.
_Avoid_: font icon, font thay thế

**symbol run**:
Đoạn ký tự được vẽ bằng symbol font, trong khi phần còn lại của cùng dòng vẫn theo font purpose của dòng đó.
_Avoid_: đoạn glyph, ký tự đặc biệt

**character key**:
Phím trên bàn phím ảo dùng để chèn ký tự vào chuỗi đang nhập.
_Avoid_: phím chữ, phím ký tự thường

**modifier key**:
Phím trên bàn phím ảo dùng để đổi tầng hoặc trạng thái bàn phím (ví dụ Shift, Caps).
_Avoid_: phím chuyển, phím trạng thái

**action key**:
Phím trên bàn phím ảo dùng để thực hiện thao tác điều khiển (ví dụ Backspace, Submit, Space, Cancel).
_Avoid_: phím chức năng, phím lệnh

**entry bar**:
Thanh phía trên lưới phím hiển thị chuỗi đang nhập trên bàn phím ảo.
_Avoid_: ô nhập, thanh nhập liệu

**hint bar**:
Hàng gợi ý nút điều khiển nằm dưới lưới phím, chỉ để đọc chứ không bấm được.
_Avoid_: legend, thanh phím tắt, chú thích phím

**hex layout**:
Bố cục bàn phím ảo thu gọn chỉ gồm các ký tự hex, dùng khi nhập mã màu.
_Avoid_: hex mode, bàn phím hex

**masking mode**:
Cách hiển thị chuỗi đang nhập bằng ký tự `*` thay vì ký tự thật.
_Avoid_: password mode, chế độ mật khẩu

**space row**:
Hàng cuối của bàn phím ảo gồm toàn phím cách, dùng để chèn dấu cách.
_Avoid_: empty row, hàng trống, hàng thứ sáu trống

**artwork**:
Ảnh hiển thị cho một game trong danh sách game.
_Avoid_: embedded icon

**embedded icon**:
Ảnh icon đóng gói bên trong file game Java, vốn là icon riêng của game đó.
_Avoid_: artwork

**J2ME game**:
Một game `.jar` mà PyUI trình bày thuộc hệ J2ME.

**console**:
Một thư mục hệ máy trong `Emu/` (ví dụ FC, GBA), thứ mã nguồn gọi là `GameSystem`.
_Avoid_: system, hệ máy

**platform**:
Model máy chơi game cụ thể (Brick, A30, Flip), quyết định file cấu hình RetroArch dùng chung `retroarch-<PLATFORM>.cfg`.
_Avoid_: device, máy

**achievements**:
Tính năng thành tựu của RetroAchievements, bật tắt theo **achievements mode** và có thể bị **console override** tắt riêng cho một console.
_Avoid_: cheevos, RA

**achievements mode**:
Chế độ achievements toàn máy: `Disabled`, `Casual`/`Softcore`, `Hardcore` hoặc `Manual`.
_Avoid_: cheevos mode, chế độ RA

**console override**:
Thiết lập achievements của riêng một console; nó chỉ tắt được, không bật vượt qua **achievements mode**.
_Avoid_: per-system setting, per-console mode
