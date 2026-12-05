# Trả lời câu hỏi chính: thời tiết và hoạt động con người

> File **sinh tự động** bởi `src/aqp/analysis/synthesis.py` (`aqp analysis synthesis`); đừng sửa tay. **Không có ước lượng hay phán quyết mới**: mọi con số đọc từ bảng của Q1, Q2, Q3, Q4, Q4M, deweathering, AC, CV và `reports/all_tests.csv`.

## 1. Câu trả lời ngắn

**Câu hỏi chính:** ô nhiễm PM2.5 ở Hà Nội xảy ra khi nào, và bao nhiêu phần do thời tiết, bao nhiêu phần do hoạt động con người?

- **Thời tiết: có tác động lớn, và kết quả vững.** Trong cùng mùa, ngày gió yếu và lớp biên ban ngày thấp có PM2.5 cao hơn ngày ngược lại khoảng **40 %** (CI 11–64 %, mạng Hà Nội; kiểm định đã đăng ký), lặp lại ở trạm Đại sứ quán, còn đứng sau hiệu chỉnh kiểm định nhiều lần và không đổi chiều qua các phương án. Ở trạm Đại sứ quán (2016–2025), thời tiết hôm nay, mấy ngày trước và ban đêm làm tổng bình phương sai số của ln PM2.5 giảm **54 %** so với chỉ biết tháng (R²_cv 0,54, CI 0,49–0,58), trên năm mô hình chưa thấy.
- **Tách gió khỏi lớp biên (NB, làm sau mọi kết quả).** Lớp biên đo **ban đêm** (0–6 giờ) mới là biến đi cùng sự tích tụ bụi. Chỉ xét ngày khô (mưa < 1 mm), ngày gió yếu và lớp biên ban đêm thấp có PM2.5 cao hơn **88 %** (CI 53,5 đến 115,6 %, mạng Hà Nội, gộp mùa đông, mùa xuân, mùa thu; mùa hè không đủ ngày khô nên không vào phép gộp; Đại sứ quán 86 %, CI 57,6 đến 107,7 %). Tính cả ngày mưa (gộp đủ bốn mùa) thì là 96 %, nhưng con số đó gồm cả khác biệt về mưa (nhóm bất lợi ít ngày mưa hơn nhóm đối lập: mùa đông 0 % so với 34 %, mùa thu 27 % so với 57 %). Trong hồi quy giữ cả mưa, mùa, cháy và hướng gió cố định (mạng Hà Nội), mỗi lần gấp đôi: gió -23,7 % (CI -33,6 đến -11,9 %), lớp biên đêm -13,4 % (CI -17,4 đến -9,3 %), lớp biên ngày 13,8 % (CI -2,6 đến 32,3 %), tức không còn ủng hộ vế "lớp biên ban ngày thấp". Lớp biên ban ngày là biến đại diện kém cho sự tích tụ ban đêm: ngày nắng thì lớp biên buổi trưa cao, nhưng đêm quang mây làm mặt đất nguội nhanh. Kết quả phù hợp với cơ chế đêm quang mây, lặng gió có nghịch nhiệt giữ bụi sát mặt đất, nhưng không chứng minh cơ chế đó. Phán quyết đã đăng ký của Q2 giữ nguyên.
- **So sánh thô làm sai lệch phần "con người".** Tết 2025: so thô cho thấy giảm 33 % (mạng Hà Nội) và 19 % (Đại sứ quán); sau khi ghép theo thời tiết thì không còn giảm. Chênh lệch giữa hai cách là `supported` ở cả hai nguồn: phần lớn mức giảm thô đi cùng thời tiết và mức nền theo mùa (Tết 2025 rơi đúng lúc mức nền chuyển từ mùa đông sang mùa xuân, `data_card.md` 5.24), không phải với việc nghỉ Tết. Chênh lệch này đổi dấu ở mạng Hà Nội khi đổi cách ghép (bảng mục 4). Khi gộp 5 năm (Q4M) chênh lệch cùng chiều nhưng CI chứa 0, nên đây là kết quả của một lần Tết.
- **Hoạt động con người: không phát hiện được tác động ở mức dữ liệu cho phép.** Trung bình 5 lần Tết ở Đại sứ quán, mức giảm lớn hơn khoảng **17 %** không phù hợp với dữ liệu (cận xa nhất qua mọi phương án: 27 %); thiết kế chỉ phát hiện được mức giảm từ khoảng 17 % trở lên. Với một lần Tết ở mạng Hà Nội (2025), cận rộng: 26 % ở phương án chính, 68 % qua các cách ghép, vì ước lượng đổi dấu giữa các cách ghép. Ngày thường so với cuối tuần: từ thấp hơn 27 % đến cao hơn 22 %, không kết luận được chiều.
- **Tết có thật sự là một đợt giảm hoạt động mạnh không?** Dịp Tết 2025, NO₂ (dấu hiệu giao thông) sau ghép thay đổi -11,4 % (CI -31,2 đến 40,2 %): không thấy giảm, nên Tết chưa kiểm được giả thuyết "hoạt động giảm thì PM2.5 giảm". CO thay đổi -35,2 % (CI -51,3 đến -16,2 %). **Đối chứng dương:** đợt giãn cách 2021 ở Đại sứ quán có PM2.5 thấp hơn dự đoán của deweathering 25,7 %, thấp hơn 44/44 đoạn cùng độ dài trong năm: phương pháp thấy được một đợt giảm hoạt động lớn và kéo dài. Đợt 1–22/4/2020 chỉ -4,3 %, không phân biệt được với các đoạn thường.
- **Cháy (Q3, bản gọn).** Vùng miền núi phía Bắc (tháng 2–4): mạng Hà Nội: không chuỗi nào vượt ngưỡng ở phương án chính; Đại sứ quán: PM2.5 đi theo số điểm cháy phía đầu gió, phù hợp với khói được gió đưa tới (Đại sứ quán r 0,29, trễ 5 giờ). Vùng đồng bằng sông Hồng (tháng 10–12): cả hai nguồn: chỉ chuỗi điểm cháy **không** ở phía đầu gió vượt ngưỡng, gợi ý cháy và PM2.5 cùng tăng theo một yếu tố chung (mùa, thời tiết) hơn là do khói bay tới (mạng Hà Nội r 0,34, trễ 3 giờ; Đại sứ quán r 0,37, trễ 4 giờ).
- **Vì vậy câu "bao nhiêu phần do con người" không trả lời được bằng một tỷ lệ.** Dữ liệu chỉ cho phép nói: ở trạm Đại sứ quán, kỳ Tết (trung bình 5 năm) không làm PM2.5 giảm quá khoảng 17–27 %. Ở cùng trạm, trong cùng mùa, ngày thời tiết tốt có PM2.5 thấp hơn ngày thời tiết xấu khoảng 24 % (CI 6–33 %, phép so chính của Q2). Khoảng này chồng lên cận 17–27 % của Tết, nên không nói được thời tiết tác động mạnh hơn kỳ nghỉ. Không so với số của mạng Hà Nội, vì độ lớn của một hiệu ứng phụ thuộc nguồn đo (mục 8). Ngoài ra, Tết có thể không phải một đợt giảm hoạt động đủ mạnh để kiểm câu hỏi này. Tác động của nguồn thải không giảm trong các đợt nghỉ (công nghiệp, đun nấu, nguồn nền) và của vận chuyển xa thì thiết kế này không đo được. Dấu vân tay nguồn thải (Q5) và nội thành so với ngoại thành (Q7) không làm (`problem.md` mục 4).

**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "hypothesis rejected" được tách thành `not supported` và `contradicted` (2026-12-02).

## 2. Phía thời tiết

`q_bh`: Benjamini–Hochberg trên mọi kiểm định (`reports/all_tests.md`). Hai số R²_cv không so trực tiếp được với nhau: khác trạm, khác giai đoạn, khác mốc (mùa so với tháng) và khác cách chia.

| side | item | source | estimate | ci_low | ci_high | unit | verdict | q_bh | origin |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| weather | Ngày gió yếu và lớp biên ban ngày thấp so với ngày ngược lại (cùng mùa) | mạng Hà Nội | 39.9 | 11.3 | 64.0 | % cao hơn | supported | 0.00 | Q2 |
| weather | Ngày khô so với ngày mưa ≥ 1 mm (cùng mùa) | mạng Hà Nội | 37.7 | 19.5 | 66.3 | % cao hơn | supported | 0.00 | Q2 |
| weather | Ngày gió yếu và lớp biên ban ngày thấp so với ngày ngược lại (cùng mùa) | Đại sứ quán | 32.1 | 6.47 | 49.2 | % cao hơn | supported | 0.00 | Q2 |
| weather | Ngày khô so với ngày mưa ≥ 1 mm (cùng mùa) | Đại sứ quán | 46.3 | 23.9 | 74.9 | % cao hơn | supported | 0.00 | Q2 |
| weather | Ngày gió yếu và lớp biên ban đêm thấp so với ngày ngược lại (cùng mùa; tính cả ngày mưa, nên gồm cả khác biệt về mưa) | mạng Hà Nội | 95.8 | 62.3 | 113.5 | % cao hơn | supported | — | NB (làm sau, không thay Q2) |
| weather | Ngày gió yếu và lớp biên ban đêm thấp so với ngày ngược lại, chỉ trên ngày khô (cùng mùa) | mạng Hà Nội | 87.8 | 53.5 | 115.6 | % cao hơn | supported | — | NB (làm sau, không thay Q2) |
| weather | Ngày gió yếu và lớp biên ban đêm thấp so với ngày ngược lại (cùng mùa; tính cả ngày mưa, nên gồm cả khác biệt về mưa) | Đại sứ quán | 93.5 | 63.1 | 108.8 | % cao hơn | supported | — | NB (làm sau, không thay Q2) |
| weather | Ngày gió yếu và lớp biên ban đêm thấp so với ngày ngược lại, chỉ trên ngày khô (cùng mùa) | Đại sứ quán | 86.4 | 57.6 | 107.7 | % cao hơn | supported | — | NB (làm sau, không thay Q2) |
| weather | Gió, mỗi lần tăng gấp đôi (cùng mô hình có lớp biên ngày và đêm) | mạng Hà Nội | -23.7 | -33.6 | -11.9 | % thay đổi | mô tả | — | NB |
| weather | Lớp biên ban ngày, mỗi lần tăng gấp đôi (cùng mô hình) | mạng Hà Nội | 13.8 | -2.64 | 32.3 | % thay đổi | mô tả | — | NB |
| weather | Lớp biên ban đêm, mỗi lần tăng gấp đôi (cùng mô hình) | mạng Hà Nội | -13.4 | -17.4 | -9.30 | % thay đổi | mô tả | — | NB |
| weather | Mưa ≥ 1 mm so với ngày khô (cùng mô hình) | mạng Hà Nội | -18.0 | -26.0 | -7.18 | % thay đổi | mô tả | — | NB |
| weather | Gió, mỗi lần tăng gấp đôi (cùng mô hình có lớp biên ngày và đêm) | Đại sứ quán | -20.3 | -29.3 | -10.4 | % thay đổi | mô tả | — | NB |
| weather | Lớp biên ban ngày, mỗi lần tăng gấp đôi (cùng mô hình) | Đại sứ quán | 11.4 | -2.21 | 26.0 | % thay đổi | mô tả | — | NB |
| weather | Lớp biên ban đêm, mỗi lần tăng gấp đôi (cùng mô hình) | Đại sứ quán | -13.6 | -17.0 | -10.1 | % thay đổi | mô tả | — | NB |
| weather | Mưa ≥ 1 mm so với ngày khô (cùng mô hình) | Đại sứ quán | -18.2 | -25.5 | -9.47 | % thay đổi | mô tả | — | NB |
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

## 6. Bằng chứng bổ sung: hoạt động có giảm không, phương pháp thấy được gì, cháy

Chép nguyên từ `reports/activity_check/matching.csv` (AC, phương án chính), `reports/covid_check/periods.csv` (CV) và `reports/q3/tests.csv` (Q3, phương án chính); cột `reading` là cách đọc hoặc phán quyết của chính phân tích đó. Các phép kiểm này làm sau Q4 và Q4M.

| item | source | estimate | ci_low | ci_high | unit | lag_hours | threshold | reference_runs | runs_not_lower | reading | origin |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NO₂ trong Tết 2025, sau ghép | mạng Hà Nội | -11.4 | -31.2 | 40.2 | % thay đổi | — | — | — | — | no tracer drop seen | AC |
| NO₂ trong lễ 30/4–1/5/2024, sau ghép | mạng Hà Nội | -10.3 | -31.8 | 23.8 | % thay đổi | — | — | — | — | no tracer drop seen | AC |
| CO trong Tết 2025, sau ghép | mạng Hà Nội | -35.2 | -51.3 | -16.2 | % thay đổi | — | — | — | — | tracer drop measured | AC |
| CO trong lễ 30/4–1/5/2024, sau ghép | mạng Hà Nội | 47.7 | 5.53 | 106.6 | % thay đổi | — | — | — | — | tracer rise | AC |
| Giãn cách 1–22/4/2020: PM2.5 so với dự đoán của deweathering | Đại sứ quán | -4.27 | — | — | % so với dự đoán | — | — | 86.0 | 27.0 | not distinguishable from normal runs | CV |
| Giãn cách 2021: PM2.5 so với dự đoán của deweathering | Đại sứ quán | -25.7 | — | — | % so với dự đoán | — | — | 44.0 | 0.00 | drop of lockdown size seen | CV |
| Phần còn lại của đợt nghỉ học 2020: PM2.5 so với dự đoán của deweathering | Đại sứ quán | 2.89 | — | — | % so với dự đoán | — | — | 49.0 | 42.0 | not distinguishable from normal runs | CV |
| Cháy ở miền núi phía Bắc (tháng 2–4), điểm cháy phía đầu gió | mạng Hà Nội | 0.18 | -0.01 | 0.38 | r lớn nhất | 31.0 | 0.22 | — | — | not supported | Q3 |
| Cháy ở miền núi phía Bắc (tháng 2–4), điểm cháy không ở phía đầu gió | mạng Hà Nội | 0.02 | -0.18 | 0.19 | r lớn nhất | 20.0 | 0.22 | — | — | not supported | Q3 |
| Cháy ở đồng bằng sông Hồng (tháng 10–12), điểm cháy phía đầu gió | mạng Hà Nội | 0.23 | -0.01 | 0.33 | r lớn nhất | 27.0 | 0.23 | — | — | not supported | Q3 |
| Cháy ở đồng bằng sông Hồng (tháng 10–12), điểm cháy không ở phía đầu gió | mạng Hà Nội | 0.34 | 0.12 | 0.49 | r lớn nhất | 3.00 | 0.24 | — | — | supported | Q3 |
| Cháy ở miền núi phía Bắc (tháng 2–4), điểm cháy phía đầu gió | Đại sứ quán | 0.29 | 0.12 | 0.46 | r lớn nhất | 5.00 | 0.21 | — | — | supported | Q3 |
| Cháy ở miền núi phía Bắc (tháng 2–4), điểm cháy không ở phía đầu gió | Đại sứ quán | -0.02 | -0.18 | 0.15 | r lớn nhất | 20.0 | 0.19 | — | — | not supported | Q3 |
| Cháy ở đồng bằng sông Hồng (tháng 10–12), điểm cháy phía đầu gió | Đại sứ quán | 0.19 | -0.02 | 0.33 | r lớn nhất | 18.0 | 0.22 | — | — | not supported | Q3 |
| Cháy ở đồng bằng sông Hồng (tháng 10–12), điểm cháy không ở phía đầu gió | Đại sứ quán | 0.37 | 0.13 | 0.52 | r lớn nhất | 4.00 | 0.25 | — | — | supported | Q3 |

## 7. Khuyến nghị

Mỗi khuyến nghị gồm đối tượng, quy tắc, số liệu và giới hạn; số đọc từ `reports/night_blh/recommend.csv` (NB) và từ bảng mục 3.

- **Cảnh báo ô nhiễm (cơ quan môi trường, trường học, người có bệnh hô hấp).** Quy tắc: ưu tiên cảnh báo ngày gió yếu và lớp biên ban đêm thấp trong mùa đông và mùa thu. Số liệu (mạng Hà Nội): mùa đông: ngày gió yếu, lớp biên ban đêm thấp có 81 % số ngày trên 50 µg/m³ (CI 55–100 %, 36 ngày; các năm khác ở Đại sứ quán 88 %), so với 6 % ở ngày gió mạnh, lớp biên đêm cao; mùa thu: ngày gió yếu, lớp biên ban đêm thấp có 30 % số ngày trên 50 µg/m³ (CI 11–52 %, 30 ngày; các năm khác ở Đại sứ quán 61 %), so với 0 % ở ngày gió mạnh, lớp biên đêm cao; mùa xuân: ngày gió yếu, lớp biên ban đêm thấp có 15 % số ngày trên 50 µg/m³ (CI 0–33 %, 13 ngày; các năm khác ở Đại sứ quán 61 %), so với 5 % ở ngày gió mạnh, lớp biên đêm cao; mùa hè: các ô thời tiết không khác nhau (0 % số ngày trên 50 µg/m³), nên không có quy tắc cảnh báo. **Giới hạn:** thời tiết đã đo của chính ngày đó, không phải dự báo; muốn dùng thật phải kiểm lại trên thời tiết dự báo. Mùa xuân chỉ có ít ngày và tỷ lệ khác nhiều giữa các năm.
- **Đánh giá chính sách (ví dụ vùng phát thải thấp).** Quy tắc: với dữ liệu kiểu này, một đợt đơn lẻ (Tết 2025) phải làm PM2.5 giảm khoảng **28 %** ở Đại sứ quán và khoảng **40 %** ở mạng Hà Nội mới phát hiện được; gộp 5 đợt ở trạm Đại sứ quán thì khoảng **17 %** (Q4M). Nên lên kế hoạch đo trước: đủ trạm trong và ngoài vùng, nhiều đợt, có đối chứng theo thời tiết; và kiểm NO₂ để biết hoạt động có giảm thật không (mục 1). **Giới hạn:** tính từ placebo của chính dự án; số của hai nguồn không so độ lớn với nhau (mục 8); một thành phố.

## 8. Giới hạn khi đọc

- **Cận chỉ đúng với phương pháp đã dùng.** Cận của Q4M dựa trên ghép theo nhóm thời tiết thô (2 mức) và giả định sai số giữa các năm độc lập; deweathering cho Tết trung bình -13,8 %, vẫn nằm trong CI của Q4M.
- **Một trạm cho chuỗi dài.** Các số 2016–2025 là của trạm Đại sứ quán.
- **Thời tiết lấy từ một ô ERA5** cho cả thành phố; lớp biên là số của mô hình tái phân tích.
- **Độ lớn của một hiệu ứng phụ thuộc nguồn đo.** Theo độ dốc Bland–Altman, một chênh lệch đo bằng mạng Hà Nội lớn khoảng 1,16 lần (CI 1,10–1,22) chênh lệch đo bằng trạm Đại sứ quán; với Q2 tỷ số thực tế là 1,20. So **chiều** của hiệu ứng giữa hai nguồn thì được, so **độ lớn** thì không; không nguồn nào là chuẩn.
- **Không có thí nghiệm.** "Phần thời tiết" là mức PM2.5 thay đổi cùng thời tiết, không phải nhân quả chặt chẽ (mục 1.4).
