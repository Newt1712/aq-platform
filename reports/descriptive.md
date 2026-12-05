# DS: mô tả bổ sung

> File **sinh tự động** bởi `src/aqp/analysis/descriptive.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("DS") trước khi tính. **Mô tả**, làm sau mọi kết quả; không có phán quyết. Chu kỳ ngày có CI và trung vị theo thứ: `reports/q1_cycles.md`, `reports/q1/{diurnal_ci,by_weekday}.csv`.

## 1. Phân bố giá trị ngày (giai đoạn chính)

| source | days | mean | q5 | q25 | q50 | q75 | q95 | skew | skew_ln |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | 321 | 32.1 | 10.1 | 15.8 | 27.8 | 41.3 | 78.8 | 1.5 | 0.127 |
| us_embassy | 301 | 47.2 | 20.1 | 28.5 | 40.9 | 56.6 | 99.3 | 1.3 | 0.242 |

Theo bậc WHO 24 giờ (µg/m³):

| source | band | days | share |
| --- | --- | --- | --- |
| hanoi_network | ≤ 15 | 71 | 22.1 |
| hanoi_network | 15–25 | 73 | 22.7 |
| hanoi_network | 25–37,5 | 79 | 24.6 |
| hanoi_network | 37,5–50 | 48 | 15.0 |
| hanoi_network | 50–75 | 31 | 9.7 |
| hanoi_network | > 75 | 19 | 5.9 |
| us_embassy | ≤ 15 | 2 | 0.664 |
| us_embassy | 15–25 | 52 | 17.3 |
| us_embassy | 25–37,5 | 73 | 24.3 |
| us_embassy | 37,5–50 | 74 | 24.6 |
| us_embassy | 50–75 | 54 | 17.9 |
| us_embassy | > 75 | 46 | 15.3 |

Hình: `reports/figures/descriptive_histogram.png`.

## 2. Bland–Altman: mạng Hà Nội so với Đại sứ quán (theo ngày)

Thang log: `bias` = trung bình ln(mạng) − ln(Đại sứ quán); `ratio` = exp(bias); giới hạn đồng thuận 95 % `ratio_loa_*`; `slope` = độ dốc của chênh lệch theo mức (≠ 0 nghĩa là chênh lệch đổi theo mức nồng độ). Dòng `ug_m3`: cùng phép tính trên µg/m³. CI bằng block bootstrap 7 ngày.

| scale | days | bias | bias_ci_low | bias_ci_high | loa_low | loa_high | slope | slope_ci_low | slope_ci_high | ratio | ratio_ci_low | ratio_ci_high | ratio_loa_low | ratio_loa_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| log | 272 | -0.481 | -0.526 | -0.435 | -0.872 | -0.090 | 0.146 | 0.093 | 0.198 | 0.618 | 0.591 | 0.647 | 0.418 | 0.914 |
| ug_m3 | 272 | -17.1 | -19.3 | -14.7 | -37.8 | 3.7 | -0.377 | -0.457 | -0.318 | — | — | — | — | — |

Hình: `reports/figures/descriptive_bland_altman.png`.

### Độ lớn của một hiệu ứng phụ thuộc nguồn đo (DS2)

Độ dốc dương ở trên nghĩa là sai lệch giữa hai nguồn **không thuần dạng nhân**: tỷ số mạng / Đại sứ quán tăng theo mức nồng độ. Hệ quả: một chênh lệch trên thang log đo bằng mạng gấp khoảng k = (1 + b/2)/(1 − b/2) lần chênh lệch đo bằng Đại sứ quán. `network`, `embassy`: ln của tỷ số hai nhóm ở mỗi nguồn; `factor` = network / embassy.

| item | network | embassy | factor | ci_low | ci_high |
| --- | --- | --- | --- | --- | --- |
| predicted from Bland-Altman slope | — | — | 1.2 | 1.1 | 1.2 |
| Q1 winter / summer medians | 1.5 | 1.1 | 1.3 | — | — |
| Q2 weak wind + low BLH | 0.335 | 0.279 | 1.2 | — | — |
| Q2 dry vs rain | 0.320 | 0.381 | 0.841 | — | — |

Cách đọc: độ dốc này **củng cố việc không nối chuỗi** hai nguồn. Nó **không** cho phép coi "so bằng %" là đã khử sai lệch giữa hai nguồn: % của cùng một hiệu ứng có thể khác nhau giữa hai nguồn. Vì vậy so **chiều** của hiệu ứng giữa hai nguồn thì được, so **độ lớn** thì không, và không nguồn nào là chuẩn.

## 3. Xu hướng đã khử mùa, trạm Đại sứ quán (một trạm)

Tháng có ≥ 15 ngày hợp lệ; ln(trung vị tháng) trừ trung bình của cùng tháng lịch; độ dốc Theil–Sen; CI bằng block bootstrap vòng, khối 12 tháng. Không khử thời tiết.

| station | months_used | months_total | first | last | slope_log_per_year | pct_per_year | ci_low | ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| us_embassy | 84 | 112 | 2016-01 | 2025-04 | -0.007 | -0.694 | -4.7 | 3.1 |

Trung vị theo năm (chỉ năm có ≥ 6 tháng được dùng):

| year | median | valid_days | months_used |
| --- | --- | --- | --- |
| 2016 | 39.7 | 301 | 11 |
| 2017 | 34.3 | 286 | 11 |
| 2018 | 33.2 | 240 | 10 |
| 2019 | 43.5 | 207 | 8 |
| 2020 | 35.4 | 333 | 12 |
| 2021 | 30.5 | 203 | 8 |
| 2022 | — | 127 | 3 |
| 2023 | 36.8 | 229 | 8 |
| 2024 | 39.6 | 302 | 10 |
| 2025 | — | 94 | 3 |

Hình: `reports/figures/descriptive_trend.png`.

## 4. Giới hạn khi đọc

- **Xu hướng chỉ của một trạm**; không khử thời tiết, nên năm có thời tiết khác thường vẫn ảnh hưởng. Mục 1.4 của `docs/problem.md` từng để xu hướng ngoài phạm vi vì không nối được chuỗi giữa các nguồn; ở đây không nối chuỗi nào.
- **QC dữ liệu cũ yếu hơn** (data card 5.26); **2022 thiếu nhiều tháng**.
- **Hai nguồn đo khác nhau** (thiết bị, vị trí, cách tổng hợp thành phố), nên chênh lệch ở mục 2 gồm cả khác biệt vị trí, không chỉ sai số đo.
- **Độ lớn (%) của một hiệu ứng phụ thuộc nguồn đo** (mục 2, DS2); chỉ so được chiều giữa hai nguồn.
