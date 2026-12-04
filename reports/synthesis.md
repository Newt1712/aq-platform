# Trả lời câu hỏi chính: thời tiết và hoạt động con người

> File **sinh tự động** bởi `src/aqp/analysis/synthesis.py` (`aqp analysis synthesis`); đừng sửa tay. **Không có ước lượng hay phán quyết mới**: mọi con số đọc từ bảng của Q1, Q2, Q4, Q4M, deweathering và `reports/all_tests.csv`.

## 1. Câu trả lời ngắn

**Câu hỏi chính:** ô nhiễm PM2.5 ở Hà Nội xảy ra khi nào, và bao nhiêu phần do thời tiết, bao nhiêu phần do hoạt động con người?

- **Thời tiết: có tác động lớn, và kết quả vững.** Trong cùng mùa, ngày gió yếu và lớp biên thấp có PM2.5 cao hơn ngày ngược lại khoảng **40 %** (CI 11–64 %, mạng Hà Nội), lặp lại ở trạm Đại sứ quán, còn đứng sau hiệu chỉnh kiểm định nhiều lần và không đổi chiều qua các phương án. Ở trạm Đại sứ quán (2016–2025), thời tiết hôm nay, mấy ngày trước và ban đêm làm tổng bình phương sai số của ln PM2.5 giảm **54 %** so với chỉ biết tháng (R²_cv 0,54, CI 0,49–0,58), trên năm mô hình chưa thấy.
- **So sánh thô làm sai lệch phần "con người".** Tết 2025: so thô cho thấy giảm 33 % (mạng Hà Nội) và 19 % (Đại sứ quán); sau khi ghép theo thời tiết thì không còn giảm. Chênh lệch giữa hai cách là `supported` ở cả hai nguồn: phần lớn mức giảm thô là do thời tiết. Chênh lệch này đổi dấu ở mạng Hà Nội khi đổi cách ghép (bảng mục 4). Khi gộp 5 năm (Q4M) chênh lệch cùng chiều nhưng CI chứa 0, nên đây là kết quả của một lần Tết.
- **Hoạt động con người: không phát hiện được tác động ở mức dữ liệu cho phép.** Trung bình 5 lần Tết ở Đại sứ quán, mức giảm lớn hơn khoảng **17 %** không phù hợp với dữ liệu (cận xa nhất qua mọi phương án: 27 %); thiết kế chỉ phát hiện được mức giảm từ khoảng 17 % trở lên. Với một lần Tết (2025, mạng Hà Nội) cận yếu hơn nhiều: 26 % ở phương án chính, 68 % qua các cách ghép, vì ước lượng đổi dấu giữa các cách ghép. Ngày thường so với cuối tuần: từ thấp hơn 27 % đến cao hơn 22 %, không kết luận được chiều.
- **Vì vậy câu "bao nhiêu phần do con người" không trả lời được bằng một tỷ lệ.** Dữ liệu chỉ cho phép nói: kỳ Tết (trung bình 5 năm) không làm PM2.5 giảm quá khoảng 17–27 %, nhỏ hơn mức chênh khoảng 40 % giữa ngày thời tiết xấu và tốt trong cùng mùa. Tác động của nguồn thải không giảm trong các đợt nghỉ (công nghiệp, đun nấu, nguồn nền) và của vận chuyển xa thì thiết kế này không đo được. Đốt sinh khối (Q3), dấu vân tay nguồn thải (Q5) và nội thành so với ngoại thành (Q7) chưa làm.

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

## 2. Phía thời tiết

`q_bh`: Benjamini–Hochberg trên mọi kiểm định (`reports/all_tests.md`). Hai số R²_cv không so trực tiếp được với nhau: khác trạm, khác giai đoạn, khác mốc (mùa so với tháng) và khác cách chia.

| side | item | source | estimate | ci_low | ci_high | unit | verdict | q_bh | origin |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| weather | Ngày gió yếu và lớp biên thấp so với ngày ngược lại (cùng mùa) | mạng Hà Nội | 39.9 | 11.3 | 64.0 | % cao hơn | supported | 0.00 | Q2 |
| weather | Ngày khô so với ngày mưa ≥ 1 mm (cùng mùa) | mạng Hà Nội | 37.7 | 19.5 | 66.3 | % cao hơn | supported | 0.00 | Q2 |
| weather | Ngày gió yếu và lớp biên thấp so với ngày ngược lại (cùng mùa) | Đại sứ quán | 32.1 | 6.47 | 49.2 | % cao hơn | supported | 0.00 | Q2 |
| weather | Ngày khô so với ngày mưa ≥ 1 mm (cùng mùa) | Đại sứ quán | 46.3 | 23.9 | 74.9 | % cao hơn | supported | 0.00 | Q2 |
| weather | Nhóm thời tiết giải thích thêm so với trung bình mùa (R²_cv) | mạng Hà Nội | 0.28 | 0.16 | 0.37 | R² | mô tả | — | Q2 |
| weather | Nhóm thời tiết giải thích thêm so với trung bình mùa (R²_cv) | Đại sứ quán | 0.32 | 0.20 | 0.41 | R² | mô tả | — | Q2 |
| weather | Thời tiết cùng ngày, mùa, cháy so với trung bình tháng (R²_cv, để riêng từng năm) | Đại sứ quán | 0.38 | 0.32 | 0.44 | R² | supported | — | deweathering 2016–2025 |
| weather | Thêm thời tiết 1–3 ngày trước và biến gần đúng cho nghịch nhiệt (R²_cv) | Đại sứ quán | 0.54 | 0.49 | 0.58 | R² | supported | — | deweathering 2016–2025 |

## 3. Phía hoạt động con người: đọc CI thành cận

Âm là giảm. **Giảm lớn nhất còn phù hợp** = −cận dưới của CI 95 %: mức giảm lớn hơn không phù hợp với dữ liệu theo phương pháp đó. **Giảm nhỏ nhất phát hiện được**: tính từ phân bố placebo đã lưu; một mức giảm thật nhỏ hơn số này gần như không thể cho CI nằm dưới 0. **Mọi phương án**: cận xa nhất qua các phương án sensitivity; khi ước lượng đổi dấu giữa các phương án (tiêu chí 1.6.2 `not met`), chỉ nên tin cận này. Dòng Q1 là % xấp xỉ (chia CI của chênh lệch µg/m³ cho trung vị cuối tuần). Giả thuyết của Q1 là ngày thường **cao hơn**, của Q4, Q4M là **giảm**.

| item | source | ước lượng % | ci_low | ci_high | verdict | giảm lớn nhất còn phù hợp % | tăng lớn nhất % | giảm nhỏ nhất phát hiện được % | giảm lớn nhất, mọi phương án % | tiêu chí 1.6.2 | origin |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ngày thường so với cuối tuần | mạng Hà Nội | -11.1 | -27.3 | 22.2 | not supported | 27.3 | 22.2 | — | 27.3 | met | Q1 (% xấp xỉ, chia cho trung vị cuối tuần) |
| Ngày thường so với cuối tuần | Đại sứ quán | 7.30 | -17.0 | 22.8 | not supported | 17.0 | 22.8 | — | 17.1 | met | Q1 (% xấp xỉ, chia cho trung vị cuối tuần) |
| Tết 2025, sau ghép theo thời tiết | mạng Hà Nội | 7.03 | -26.1 | 77.4 | not supported | 26.1 | 77.4 | 39.7 | 67.7 | not met | Q4 |
| Tết 2025, sau ghép theo thời tiết | Đại sứ quán | 22.4 | -13.7 | 70.9 | not supported | 13.7 | 70.9 | 28.4 | 31.2 | met | Q4 |
| lễ 30/4–1/5/2024, sau ghép theo thời tiết | mạng Hà Nội | 19.7 | -30.5 | 100.9 | not supported | 30.5 | 100.9 | 40.4 | 62.7 | not met | Q4 |
| lễ 30/4–1/5/2024, sau ghép theo thời tiết | Đại sứ quán | 39.6 | -7.44 | 112.5 | not supported | 7.44 | 112.5 | 34.3 | 56.3 | not met | Q4 |
| Tết, trung bình 5 năm (2017, 2019, 2020, 2024, 2025) | Đại sứ quán | 4.43 | -16.6 | 25.2 | not supported | 16.6 | 25.2 | 16.6 | 26.9 | not met | Q4M |

## 4. So thô và sau ghép theo thời tiết

`diff` = (sau ghép − so thô) trên thang log; dương = so thô làm mức giảm trông lớn hơn thực tế. `diff_kept_sign`: tiêu chí 1.6.2 cho `diff` qua các cách ghép.

| item | source | raw_effect | adjusted_effect | diff | diff_ci_low | diff_ci_high | verdict | diff_kept_sign | origin |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tết 2025 | mạng Hà Nội | -33.0 | 7.03 | 0.47 | 0.21 | 0.70 | supported | not met | Q4 (b) |
| Tết 2025 | Đại sứ quán | -18.6 | 22.4 | 0.41 | 0.08 | 0.66 | supported | met | Q4 (b) |
| lễ 30/4–1/5/2024 | mạng Hà Nội | 35.5 | 19.7 | -0.12 | -0.49 | 0.17 | not supported | met | Q4 (b) |
| lễ 30/4–1/5/2024 | Đại sứ quán | 75.8 | 39.6 | -0.23 | -0.65 | 0.16 | not supported | met | Q4 (b) |
| Tết, trung bình 5 năm | Đại sứ quán | -6.56 | 4.43 | 0.11 | -0.04 | 0.28 | not supported | not met | Q4M (kết quả phụ) |

## 5. Thăm dò (không phán quyết)

Phần dư ngày Tết của mô hình deweathering (làm sau Q4 và Q4M). Khác chiều với ghép theo nhóm (Q4M), nên chỉ dùng để minh họa rằng ước lượng phụ thuộc phương pháp.

| year | tet_days | residual_pct | reference_windows | share_of_windows_lower |
| --- | --- | --- | --- | --- |
| 2017 | 8 | -29.3 | 132 | 0.07 |
| 2019 | 8 | -21.1 | 100 | 0.20 |
| 2020 | 8 | -3.41 | 68 | 0.15 |
| 2024 | 8 | 8.26 | 114 | 0.67 |
| 2025 | 8 | -18.3 | 102 | 0.20 |
| mean | 40 | -13.8 | 10000 | 0.03 |

## 6. Giới hạn khi đọc

- **Cận chỉ đúng với phương pháp đã dùng.** Cận của Q4M dựa trên ghép theo nhóm thời tiết thô (2 mức) và giả định sai số giữa các năm độc lập; deweathering cho Tết trung bình -13,8 %, vẫn nằm trong CI của Q4M.
- **Một trạm cho chuỗi dài.** Các số 2016–2025 là của trạm Đại sứ quán.
- **Thời tiết lấy từ một ô ERA5** cho cả thành phố; lớp biên là số của mô hình tái phân tích.
- **Không có thí nghiệm.** "Phần thời tiết" là mức PM2.5 thay đổi cùng thời tiết, không phải nhân quả chặt chẽ (mục 1.4).
