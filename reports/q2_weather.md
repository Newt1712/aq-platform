# Q2: thời tiết gắn với bao nhiêu biến động của PM2.5

> File **sinh tự động** bởi `src/aqp/analysis/q2_weather.py` (`aqp analysis q2`); đừng sửa tay. Cách tính được chốt trong `docs/problem.md` mục 2.1 trước khi chạy.

Giai đoạn chính 01/02/2024 – 31/01/2025, đơn vị là một ngày của thành phố. CI 95 % bằng block bootstrap: khối 7 ngày lịch, 2,000 lần, seed 20261127.

## 1. Nhóm xấu so với nhóm tốt, gộp trong mùa

`percent` = nhóm xấu cao hơn nhóm tốt bao nhiêu %: trung bình log của tỷ lệ hai trung vị trong từng mùa, mỗi mùa trọng số bằng nhau. **primary**: xấu = gió và lớp biên đều ≤ trung vị của mùa, tốt = cả hai trên trung vị. **secondary**: xấu = ngày mưa < 1 mm, tốt = ngày mưa ≥ 1 mm. Phán quyết đã đăng ký là dòng `hanoi_network` · `primary` · `main`. `empty_replicates`: số lần lặp bootstrap không có ngày nào ở một nhóm, nên bị bỏ.

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

| source | role | variant | percent | ci_low | ci_high | seasons | bad_days | good_days | empty_replicates | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| hanoi_network | primary | main | 39.9 | 11.3 | 64.0 | winter spring summer autumn | 86 | 101 | 0 | supported |
| hanoi_network | primary | qc_ok | 44.5 | 13.3 | 69.5 | winter spring summer autumn | 86 | 101 | 0 | supported |
| hanoi_network | primary | steady_wind | 29.9 | 5.9 | 52.1 | winter spring summer autumn | 67 | 98 | 0 | supported |
| hanoi_network | primary | core | 40.5 | 14.9 | 62.1 | winter spring summer autumn | 86 | 101 | 0 | supported |
| hanoi_network | primary | terciles | 30.6 | -17.3 | 113.0 | summer autumn | 23 | 37 | 0 | not supported |
| hanoi_network | secondary | main | 37.7 | 19.5 | 66.3 | winter spring summer autumn | 175 | 146 | 1 | supported |
| hanoi_network | secondary | qc_ok | 37.2 | 17.0 | 64.4 | winter spring summer autumn | 174 | 146 | 1 | supported |
| hanoi_network | secondary | steady_wind | 35.1 | 17.0 | 60.3 | winter spring summer autumn | 145 | 131 | 1 | supported |
| hanoi_network | secondary | core | 39.8 | 20.3 | 68.5 | winter spring summer autumn | 174 | 146 | 1 | supported |
| hanoi_network | secondary | rain_01mm | 65.9 | 37.6 | 95.0 | winter spring autumn | 104 | 115 | 0 | supported |
| us_embassy | primary | main | 32.1 | 6.5 | 49.2 | winter spring summer autumn | 80 | 98 | 0 | supported |
| us_embassy | primary | qc_ok | 32.1 | 6.2 | 49.2 | winter spring summer autumn | 80 | 98 | 0 | supported |
| us_embassy | primary | steady_wind | 23.3 | 1.3 | 45.5 | winter spring summer autumn | 69 | 95 | 0 | supported |
| us_embassy | primary | terciles | 24.8 | -12.4 | 81.9 | spring autumn | 23 | 25 | 2 | not supported |
| us_embassy | secondary | main | 46.3 | 23.9 | 74.9 | winter spring summer autumn | 166 | 135 | 0 | supported |
| us_embassy | secondary | qc_ok | 47.1 | 24.9 | 75.0 | winter spring summer autumn | 166 | 135 | 0 | supported |
| us_embassy | secondary | steady_wind | 40.3 | 23.0 | 66.1 | winter spring summer autumn | 143 | 127 | 0 | supported |
| us_embassy | secondary | rain_01mm | 59.9 | 26.6 | 89.1 | winter spring autumn | 95 | 110 | 0 | supported |

**Tiêu chí thành công 1.6.2** (kết luận không đổi chiều khi đổi tầng trạm, mức QC, cách chia nhóm thời tiết; mọi phương án cùng dấu với phương án chính). Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu.

- hanoi_network · primary: **đạt**; 4/4 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.
- hanoi_network · secondary: **đạt**; 4/4 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- us_embassy · primary: **đạt**; 3/3 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.
- us_embassy · secondary: **đạt**; 3/3 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.

![Phép so xấu và tốt](figures/q2_contrast.png)

## 2. Từng mùa (chỉ mô tả)

`rain_share_*`: tỷ lệ ngày mưa ≥ 1 mm trong nhóm (cột mô tả, thêm sau khi đã thấy kết quả; không đổi phép tính nào).

| source | role | season | bad_days | good_days | bad_median | good_median | difference | percent | ci_low_percent | ci_high_percent | empty_replicates | rain_share_bad | rain_share_good |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hanoi_network | primary | winter | 18 | 19 | 51.28 | 32.77 | 18.51 | 56.49 | 12.38 | 152.50 | 0.00 | 0.17 | 0.00 |
| hanoi_network | primary | spring | 14 | 19 | 42.60 | 30.79 | 11.81 | 38.37 | 2.48 | 64.53 | 0.00 | 0.36 | 0.05 |
| hanoi_network | primary | summer | 30 | 34 | 15.46 | 14.17 | 1.29 | 9.10 | -22.98 | 39.43 | 0.00 | 0.97 | 0.56 |
| hanoi_network | primary | autumn | 24 | 29 | 35.40 | 21.86 | 13.54 | 61.94 | -10.33 | 141.74 | 0.00 | 0.50 | 0.34 |
| hanoi_network | secondary | winter | 71 | 16 | 47.43 | 30.94 | 16.48 | 53.28 | 8.49 | 139.47 | 0.00 | 0.00 | 1.00 |
| hanoi_network | secondary | spring | 35 | 11 | 34.24 | 31.76 | 2.48 | 7.82 | -12.93 | 45.66 | 0.00 | 0.00 | 1.00 |
| hanoi_network | secondary | summer | 19 | 83 | 15.84 | 14.32 | 1.52 | 10.61 | -15.87 | 41.37 | 0.00 | 0.00 | 1.00 |
| hanoi_network | secondary | autumn | 50 | 36 | 35.56 | 18.08 | 17.49 | 96.73 | 41.01 | 196.48 | 0.00 | 0.00 | 1.00 |
| us_embassy | primary | winter | 13 | 18 | 66.23 | 43.44 | 22.79 | 52.47 | -6.12 | 99.68 | 0.00 | 0.23 | 0.06 |
| us_embassy | primary | spring | 21 | 21 | 49.42 | 42.78 | 6.63 | 15.51 | -8.64 | 56.37 | 0.00 | 0.48 | 0.05 |
| us_embassy | primary | summer | 24 | 34 | 28.31 | 25.10 | 3.21 | 12.78 | -11.52 | 49.26 | 0.00 | 0.96 | 0.56 |
| us_embassy | primary | autumn | 22 | 25 | 65.66 | 42.79 | 22.87 | 53.45 | -7.77 | 105.61 | 0.00 | 0.45 | 0.28 |
| us_embassy | secondary | winter | 50 | 16 | 59.59 | 35.22 | 24.37 | 69.18 | 9.82 | 184.78 | 0.00 | 0.00 | 1.00 |
| us_embassy | secondary | spring | 44 | 17 | 48.52 | 38.88 | 9.64 | 24.80 | -0.36 | 42.02 | 0.00 | 0.00 | 1.00 |
| us_embassy | secondary | summer | 22 | 74 | 30.17 | 28.08 | 2.08 | 7.42 | -14.35 | 45.96 | 0.00 | 0.00 | 1.00 |
| us_embassy | secondary | autumn | 50 | 28 | 64.56 | 31.94 | 32.62 | 102.15 | 33.18 | 163.77 | 0.00 | 0.00 | 1.00 |

## 3. Đủ ba điều kiện, và bảng tổ hợp (chỉ mô tả)

Xấu = gió thấp, không mưa, lớp biên thấp; tốt = ngược cả ba. Chỉ ghi trung vị khi mỗi nhóm có ≥ 10 ngày thuộc ≥ 4 tuần. Mạng Hà Nội:

| definition | season | bad_days | good_days | enough | bad_median | good_median | percent |
|---|---|---|---|---|---|---|---|
| three_2groups | winter | 15 | 0 | False | — | — | — |
| three_2groups | spring | 9 | 1 | False | — | — | — |
| three_2groups | summer | 1 | 19 | False | — | — | — |
| three_2groups | autumn | 12 | 10 | True | 44.9 | 15.0 | 200.1 |
| three_terciles | winter | 7 | 0 | False | — | — | — |
| three_terciles | spring | 3 | 1 | False | — | — | — |
| three_terciles | summer | 0 | 7 | False | — | — | — |
| three_terciles | autumn | 4 | 6 | False | — | — | — |

Mọi tổ hợp, mạng Hà Nội (nhóm 1 = ≤ trung vị; ô dưới 5 ngày không ghi trung vị):

| season | wind_m2 | rain_1mm | blh_m2 | days | median |
|---|---|---|---|---|---|
| winter | 1 | False | 1 | 15 | 59.5 |
| winter | 1 | False | 2 | 25 | 65.3 |
| winter | 1 | True | 1 | 3 | — |
| winter | 1 | True | 2 | 0 | — |
| winter | 2 | False | 1 | 12 | 34.9 |
| winter | 2 | False | 2 | 19 | 32.8 |
| winter | 2 | True | 1 | 13 | 30.0 |
| winter | 2 | True | 2 | 0 | — |
| spring | 1 | False | 1 | 9 | 46.1 |
| spring | 1 | False | 2 | 3 | — |
| spring | 1 | True | 1 | 5 | 32.0 |
| spring | 1 | True | 2 | 0 | — |
| spring | 2 | False | 1 | 5 | 30.5 |
| spring | 2 | False | 2 | 18 | 31.0 |
| spring | 2 | True | 1 | 5 | 30.9 |
| spring | 2 | True | 2 | 1 | — |
| summer | 1 | False | 1 | 1 | — |
| summer | 1 | False | 2 | 3 | — |
| summer | 1 | True | 1 | 29 | 15.8 |
| summer | 1 | True | 2 | 15 | 18.6 |
| summer | 2 | False | 1 | 0 | — |
| summer | 2 | False | 2 | 15 | 15.8 |
| summer | 2 | True | 1 | 20 | 12.1 |
| summer | 2 | True | 2 | 19 | 12.9 |
| autumn | 1 | False | 1 | 12 | 44.9 |
| autumn | 1 | False | 2 | 15 | 43.0 |
| autumn | 1 | True | 1 | 12 | 23.6 |
| autumn | 1 | True | 2 | 1 | — |
| autumn | 2 | False | 1 | 4 | — |
| autumn | 2 | False | 2 | 19 | 29.6 |
| autumn | 2 | True | 1 | 13 | 14.4 |
| autumn | 2 | True | 2 | 10 | 15.0 |

## 4. Thời tiết giải thích thêm được bao nhiêu

`r2_cv`: mức giảm sai số bình phương (trên ln PM2.5) khi biết thêm nhóm thời tiết, so với chỉ biết mùa, đo trên **tuần không dùng để tính trung bình**. `r2_in_sample`: cùng phép tính trên chính dữ liệu (cao hơn thực lực). `season_share_in_sample`: phần mà riêng mùa giải thích, đo trên chính dữ liệu. `fallback_days`: ngày phải dùng trung bình mùa vì tổ hợp không còn ngày nào để học.

| source | variant | days | cells | fallback_days | r2_cv | ci_low | ci_high | r2_in_sample | season_share_in_sample |
|---|---|---|---|---|---|---|---|---|---|
| hanoi_network | main | 321 | 28 | 3 | 0.28 | 0.16 | 0.37 | 0.39 | 0.45 |
| hanoi_network | qc_ok | 320 | 28 | 3 | 0.26 | 0.14 | 0.35 | 0.37 | 0.48 |
| hanoi_network | steady_wind | 276 | 27 | 3 | 0.20 | 0.06 | 0.31 | 0.33 | 0.46 |
| hanoi_network | core | 320 | 28 | 3 | 0.29 | 0.17 | 0.39 | 0.40 | 0.46 |
| hanoi_network | terciles | 321 | 54 | 12 | 0.33 | 0.18 | 0.46 | 0.52 | 0.45 |
| hanoi_network | with_wind_direction | 321 | 70 | 24 | 0.20 | 0.05 | 0.31 | 0.51 | 0.45 |
| hanoi_network | rain_01mm | 321 | 28 | 2 | 0.27 | 0.15 | 0.37 | 0.39 | 0.45 |
| us_embassy | main | 301 | 30 | 5 | 0.32 | 0.19 | 0.41 | 0.43 | 0.30 |
| us_embassy | qc_ok | 301 | 30 | 5 | 0.32 | 0.20 | 0.42 | 0.44 | 0.30 |
| us_embassy | steady_wind | 270 | 29 | 4 | 0.26 | 0.13 | 0.37 | 0.40 | 0.32 |
| us_embassy | terciles | 301 | 58 | 13 | 0.29 | 0.15 | 0.41 | 0.54 | 0.30 |
| us_embassy | with_wind_direction | 301 | 70 | 33 | 0.19 | 0.01 | 0.32 | 0.55 | 0.30 |
| us_embassy | rain_01mm | 301 | 28 | 1 | 0.25 | 0.12 | 0.35 | 0.39 | 0.30 |

Từng mùa, mạng Hà Nội, phương án chính (chỉ mô tả):

| season | days | fallback_days | r2_cv |
|---|---|---|---|
| autumn | 86 | 1 | 0.39 |
| spring | 46 | 1 | -0.14 |
| summer | 102 | 1 | -0.02 |
| winter | 87 | 0 | 0.39 |

## 5. Pollution rose (chỉ mô tả)

![Pollution rose](figures/q2_rose.png)

4 góc phần tư, mạng Hà Nội (hướng dưới 5 ngày không ghi trung vị). Bảng 8 hướng ở `reports/q2/rose.csv`.

| season | sector | days | share_of_season | median |
|---|---|---|---|---|
| winter | NE | 34 | 0.39 | 37.63 |
| winter | SE | 37 | 0.43 | 39.89 |
| winter | SW | 2 | 0.02 | — |
| winter | NW | 14 | 0.16 | 58.93 |
| spring | NE | 8 | 0.17 | 38.00 |
| spring | SE | 34 | 0.74 | 32.20 |
| spring | SW | 2 | 0.04 | — |
| spring | NW | 2 | 0.04 | — |
| summer | NE | 23 | 0.23 | 18.89 |
| summer | SE | 59 | 0.58 | 14.17 |
| summer | SW | 9 | 0.09 | 13.49 |
| summer | NW | 11 | 0.11 | 12.46 |
| autumn | NE | 28 | 0.33 | 26.26 |
| autumn | SE | 23 | 0.27 | 32.68 |
| autumn | SW | 0 | 0.00 | — |
| autumn | NW | 35 | 0.41 | 27.74 |

## 6. Số ngày theo từng cách định nghĩa nhóm

`reports/q2/group_counts.csv`: đếm chỉ bằng cờ "ngày có giá trị". Đây là căn cứ để chọn phép so.

## 7. Giới hạn khi đọc

- **"Gắn với", không phải "do".** Đây là dữ liệu quan sát. Gió, mưa và lớp biên đi cùng khối khí, hướng gió, nhiệt độ và cả lịch hoạt động; phép so trong mùa không tách được các thứ đó.
- **Phần không giải thích được không phải "phần do con người".** Nó gồm nguồn thải, vận chuyển từ xa, thời tiết chưa đưa vào, sai số của ERA5 và của cảm biến, và việc chia nhóm thô.
- **Chia nhóm thô làm mất thông tin.** Một mô hình dùng giá trị liên tục có thể giải thích nhiều hơn; con số ở mục 4 chỉ nói về **cách chia nhóm này**.
- **Kiểm định chính không tách mưa.** Nhóm xấu và nhóm tốt đều gồm cả ngày mưa lẫn ngày khô, với tỷ lệ khác nhau (cột `rain_share_*` ở mục 2). Vì vậy con số của phép so chính không phải chênh lệch khi **giữ mưa như nhau**; mưa có thể làm nó lớn lên hoặc nhỏ đi.
- **Thiết kế đã đổi** so với bản đăng ký đầu tiên (đơn vị ngày, 2 nhóm, mưa tách riêng), dựa trên số ngày. Quyết định được đưa ra **sau** khi đã thấy kết quả Q1.
- **Thời tiết là của một ô ERA5** (mô hình tái phân tích), không phải đo tại trạm.
- **Một năm duy nhất**, mỗi mùa một lần. Nhóm trạm thay đổi theo ngày. Ngày cả mạng mất dữ liệu có gió yếu hơn (Q1), nên dữ liệu thiếu chưa chắc ngẫu nhiên.
- **Hai khoảng (chính và mưa) không hiệu chỉnh multiple comparisons.** Số liệu từng mùa, bảng tổ hợp, ba điều kiện và pollution rose chỉ mô tả.
- **CI của phương sai giải thích được** giữ nguyên các dự đoán, nên không gồm độ bất định của việc ước lượng trung bình; các tuần liền nhau cũng không hoàn toàn độc lập.
