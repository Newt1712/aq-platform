# Chỗ trống theo từng trạm có gắn với mức ô nhiễm không

> File **sinh tự động** bởi `src/aqp/profiling/missingness.py` (`aqp profile missingness`); đừng sửa tay. Cách tính và cách đọc được chốt trong `docs/problem.md` mục 2.1 trước khi chạy.

Giai đoạn chính, mạng Hà Nội, trạm-ngày. `percent` = mức PM2.5 chung của các trạm **khác** vào những ngày một trạm thiếu dữ liệu cao hơn bao nhiêu % so với những ngày trạm đó có dữ liệu, trong cùng tháng. CI 95 % bằng block bootstrap: khối 7 ngày, 2,000 lần, seed 20261127.

## 1. Độ chính xác (không dùng cách căn thật giữa chỗ trống và ngày)

Dịch vòng mẫu thiếu/có đi từ 30 đến 336 ngày rồi tính lại. `q2_5`–`q97_5` là khoảng dao động (%) của thống kê khi chỗ trống không gắn với đúng ngày của nó. Các lần dịch trùng nhau phần lớn dữ liệu, nên đây không phải từng ấy mẫu độc lập.

| variant | shifts | q2_5 | median | q97_5 |
| --- | --- | --- | --- | --- |
| main | 307 | -12.2 | 1.0 | 17.1 |
| embassy_reference | 307 | -10.7 | 1.5 | 14.0 |
| whole_period | 307 | -12.9 | -0.0 | 20.4 |
| core_targets | 307 | -13.7 | 1.1 | 17.8 |
| qc_ok | 307 | -11.9 | 1.0 | 16.1 |

## 2. Kết quả

Biên đáng kể ±10 % (phán đoán). Phán quyết đã đăng ký là dòng `main`; các dòng khác là sensitivity.

| variant | percent | ci_low | ci_high | stations | cells | missing_days | reading |
| --- | --- | --- | --- | --- | --- | --- | --- |
| main | -3.2 | -11.2 | 8.8 | 23 | 57 | 625 | inconclusive |
| embassy_reference | -1.1 | -12.4 | 16.5 | 24 | 86 | 962 | inconclusive |
| whole_period | 2.1 | -9.6 | 15.5 | 26 | 81 | 1181 | inconclusive |
| core_targets | -1.7 | -11.8 | 13.2 | 8 | 19 | 183 | inconclusive |
| qc_ok | -2.2 | -10.0 | 10.0 | 21 | 50 | 563 | inconclusive |

## 3. Mô tả kèm theo (không kiểm định)

Độ phủ của phương án chính (bảng này thêm **sau** khi đã thấy kết quả; không đổi phép tính nào). `without_reference`: ngày có dưới 3 trạm khác; `in_cells_too_small`: trạm-tháng không đủ 3 ngày mỗi loại.

| missing_station_days | without_reference | in_cells_too_small | used |
| --- | --- | --- | --- |
| 2105 | 707 | 773 | 625 |

Theo độ dài chỗ trống (ngắn: chuỗi thiếu ≤ 2 ngày liền; dài: ≥ 7 ngày):

| group | percent | cells | missing_days |
| --- | --- | --- | --- |
| short_gaps | -1.8 | 18 | 64 |
| long_gaps | -0.6 | 36 | 409 |

Theo trạm (không có CI; ít ngày nên dao động mạnh):

| location_id | percent | cells | missing_days | present_days |
| --- | --- | --- | --- | --- |
| 2161290 | -15.6 | 3 | 13 | 256 |
| 2161291 | -13.0 | 1 | 8 | 60 |
| 2161292 | -46.1 | 1 | 4 | 262 |
| 2161294 | 42.1 | 1 | 23 | 125 |
| 2161296 | -9.8 | 1 | 11 | 125 |
| 2161297 | -14.4 | 2 | 20 | 34 |
| 2161298 | -8.4 | 2 | 17 | 20 |
| 2161299 | -4.4 | 4 | 50 | 109 |
| 2161301 | -14.6 | 3 | 58 | 88 |
| 2161302 | -10.4 | 4 | 47 | 121 |
| 2161305 | -10.6 | 1 | 22 | 276 |
| 2161306 | 14.1 | 4 | 56 | 50 |
| 2161309 | -17.7 | 3 | 26 | 265 |
| 2161310 | -9.9 | 3 | 31 | 211 |
| 2161311 | -7.6 | 3 | 21 | 295 |
| 2161312 | 14.1 | 3 | 47 | 254 |
| 2161314 | 7.2 | 1 | 5 | 11 |
| 2161317 | -3.9 | 4 | 32 | 124 |
| 2161318 | 7.5 | 1 | 5 | 11 |
| 2161319 | -7.1 | 6 | 66 | 154 |
| 2161320 | 47.0 | 1 | 17 | 304 |
| 2161321 | -6.4 | 1 | 13 | 16 |
| 2161323 | -6.1 | 4 | 33 | 262 |

## 4. Giới hạn khi đọc

- **Không kiểm được** chỗ trống gắn với ô nhiễm **riêng tại trạm** bị thiếu mà các trạm khác không thấy.
- **Không gồm** ngày cả mạng mất dữ liệu: xem mục "kiểm MNAR" của `reports/q1_cycles.md`.
- **Không gồm** giờ thiếu bên trong một ngày hợp lệ.
- "Không thấy dấu hiệu" không chứng minh dữ liệu thiếu hoàn toàn ngẫu nhiên (MCAR).
- CI không gồm độ bất định của việc khớp hiệu ứng trạm và ngày.
- Chỉ trạm-tháng có cả ngày thiếu lẫn ngày có (mỗi loại ≥ 3) đóng góp; trạm thiếu trọn tháng không được xét.
