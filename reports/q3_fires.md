# Q3 — Đốt sinh khối và PM2.5 (bản gọn)

> File **sinh tự động** bởi `src/aqp/analysis/q3_fires.py` (`aqp analysis q3`); đừng sửa tay. Cách tính: `docs/problem.md` mục 2.1 ("Q3"), ghi trước khi tính.

**Câu hỏi:** PM2.5 có tăng sau khi số điểm cháy **phía đầu gió** tăng không (trễ 0–72 giờ)? Chuỗi đã khử trung bình tháng × giờ; null = xáo các khối 7 ngày của chuỗi cháy. **Ngưỡng** = phân vị 95 % của tương quan lớn nhất qua 73 độ trễ dưới null.

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

Ở Q3, `supported` theo **quy tắc ngưỡng** đã đăng ký: r_max vượt ngưỡng của null. Khoảng ở mục 3 chỉ dùng để so dấu giữa các phương án.

## 1. Kiểm định (điểm cháy phía đầu gió)

| source | region | role | r_max | lag_max | threshold | p_perm | verdict | hours | days |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | north_mountains | main | 0.176 | 31 | 0.218 | 0.128 | not supported | 1826 | 82 |
| hanoi_network | rrd | main | 0.227 | 27 | 0.233 | 0.060 | not supported | 2043 | 92 |
| hanoi_network | rrd_june | secondary | 0.487 | 41 | 0.435 | 0.027 | supported | 576 | 30 |
| us_embassy | north_mountains | main | 0.289 | 5 | 0.207 | 0.003 | supported | 2084 | 90 |
| us_embassy | rrd | main | 0.192 | 18 | 0.222 | 0.102 | not supported | 1518 | 71 |
| us_embassy | rrd_june | secondary | 0.430 | 38 | 0.466 | 0.069 | not supported | 578 | 30 |

## 2. Negative control: điểm cháy cùng vùng nhưng không ở phía đầu gió

| source | region | role | r_max | lag_max | threshold | p_perm | verdict | hours | days |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | north_mountains | main | 0.019 | 20 | 0.216 | 0.820 | not supported | 1836 | 82 |
| hanoi_network | rrd | main | 0.343 | 3 | 0.243 | 0.003 | supported | 2066 | 92 |
| hanoi_network | rrd_june | secondary | 0.347 | 43 | 0.391 | 0.101 | not supported | 574 | 30 |
| us_embassy | north_mountains | main | -0.020 | 20 | 0.190 | 0.896 | not supported | 2070 | 90 |
| us_embassy | rrd | main | 0.366 | 4 | 0.245 | 0.001 | supported | 1534 | 71 |
| us_embassy | rrd_june | secondary | 0.369 | 41 | 0.397 | 0.103 | not supported | 575 | 30 |

**Cách đọc (đăng ký trước):**

- hanoi_network · north_mountains: không chuỗi nào vượt ngưỡng: không có bằng chứng vận chuyển khói.
- hanoi_network · rrd: chỉ điểm cháy **không** ở phía đầu gió vượt ngưỡng: không có bằng chứng vận chuyển khói; cháy và PM2.5 cùng tăng vì một yếu tố chung không đi qua hướng gió (ví dụ ngày khô, lặng gió).
- hanoi_network · rrd_june: chỉ điểm cháy đầu gió vượt ngưỡng: khớp với vận chuyển khói.
- us_embassy · north_mountains: chỉ điểm cháy đầu gió vượt ngưỡng: khớp với vận chuyển khói.
- us_embassy · rrd: chỉ điểm cháy **không** ở phía đầu gió vượt ngưỡng: không có bằng chứng vận chuyển khói; cháy và PM2.5 cùng tăng vì một yếu tố chung không đi qua hướng gió (ví dụ ngày khô, lặng gió).
- us_embassy · rrd_june: không chuỗi nào vượt ngưỡng: không có bằng chứng vận chuyển khói.

## 3. Sensitivity: r tại độ trễ L* của phương án chính

Khoảng = [r − q97,5, r − q2,5] của r(L*) dưới cùng null xáo khối.

| source | region | variant | ref_lag | r_ref | ci_low | ci_high | hours |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hanoi_network | north_mountains | main | 31 | 0.176 | -0.011 | 0.380 | 1826 |
| hanoi_network | north_mountains | qc_ok | 31 | 0.179 | -0.006 | 0.384 | 1824 |
| hanoi_network | north_mountains | core | 31 | 0.162 | -0.030 | 0.365 | 1815 |
| hanoi_network | north_mountains | r300 | 31 | 0.236 | 0.035 | 0.444 | 1826 |
| hanoi_network | north_mountains | all_years | 31 | 0.268 | 0.139 | 0.369 | 5680 |
| hanoi_network | rrd | main | 27 | 0.227 | -0.007 | 0.335 | 2043 |
| hanoi_network | rrd | qc_ok | 27 | 0.222 | -0.014 | 0.328 | 2034 |
| hanoi_network | rrd | core | 27 | 0.223 | -0.011 | 0.331 | 2034 |
| hanoi_network | rrd | r300 | 27 | 0.407 | 0.150 | 0.577 | 2043 |
| hanoi_network | rrd | all_years | 27 | 0.214 | 0.016 | 0.283 | 3118 |
| us_embassy | north_mountains | main | 5 | 0.289 | 0.120 | 0.458 | 2084 |
| us_embassy | north_mountains | qc_ok | 5 | 0.290 | 0.122 | 0.460 | 2083 |
| us_embassy | north_mountains | r300 | 5 | 0.297 | 0.090 | 0.484 | 2084 |
| us_embassy | north_mountains | all_years | 5 | 0.295 | 0.151 | 0.408 | 3674 |
| us_embassy | rrd | main | 18 | 0.192 | -0.015 | 0.334 | 1518 |
| us_embassy | rrd | qc_ok | 18 | 0.193 | -0.015 | 0.337 | 1517 |
| us_embassy | rrd | r300 | 18 | 0.338 | 0.105 | 0.527 | 1518 |
| us_embassy | rrd | all_years | 18 | 0.160 | 0.025 | 0.282 | 4190 |

**Tiêu chí thành công 1.6.2** (kết luận không đổi chiều khi đổi tầng trạm, mức QC, cách chia nhóm thời tiết; mọi phương án cùng dấu với phương án chính). Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu.

- hanoi_network · north_mountains: **đạt**; 4/4 phương án cùng dấu với phương án chính, 2 phương án có CI chứa 0.
- hanoi_network · rrd: **đạt**; 4/4 phương án cùng dấu với phương án chính, 2 phương án có CI chứa 0.
- us_embassy · north_mountains: **đạt**; 3/3 phương án cùng dấu với phương án chính, 0 phương án có CI chứa 0.
- us_embassy · rrd: **đạt**; 3/3 phương án cùng dấu với phương án chính, 1 phương án có CI chứa 0.

## 4. Giới hạn

- Tương quan không phải nhân quả. Negative control (điểm cháy không ở phía đầu gió) chỉ loại được phần nhiễu chung theo mùa và thời tiết khô, không loại được mọi confounder.
- Mỗi vùng chỉ có một mùa trong giai đoạn chính (khoảng 13 khối 7 ngày), nên lực kiểm định thấp; "not supported" là không đủ bằng chứng, không phải bằng chứng là cháy không ảnh hưởng.
- "Đầu gió" dùng gió của một ô ERA5 ở trung tâm Hà Nội tại giờ phát hiện (góc 45°, cố định trong bảng feature), không phải quỹ đạo khối khí.
- VIIRS quét khoảng 2 lần mỗi ngày, nên chuỗi 24 giờ là bậc thang; đám cháy nhỏ hoặc dưới mây bị đếm thiếu (nhất là tháng 6).

Hình: `reports/figures/q3_ccf.png` (r theo độ trễ, dải 95 % từng điểm của null).
