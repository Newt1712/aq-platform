# Định nghĩa bài toán — PM2.5 Hà Nội

> **Đề tài:** *Disentangling Meteorological and Anthropogenic Drivers of PM2.5 Pollution in Hanoi: A Data Science Approach*
> **Trạng thái:** v1, 2026-11-26. Viết **trước** khi phân tích (EDA). Mọi thay đổi về câu hỏi, giả thuyết hay tiêu chí sau ngày này phải ghi vào mục 5 kèm lý do, để tách rõ cái *định trước* với cái *thấy rồi mới sửa*.
> **Liên quan:** `docs/data_card.md` (dữ liệu, giới hạn), `docs/ARCHITECTURE.md` (pipeline).

---

## Phần 1 — Business understanding

### 1.1 Bối cảnh

| Ý | Nội dung | Nguồn | Trạng thái |
|---|---|---|---|
| Ngưỡng an toàn | WHO 2021: PM2.5 trung bình 24 giờ **15 µg/m³** (AQG), trung bình năm **5 µg/m³**; các mức trung gian IT-1…IT-4 cho 24 giờ: 75 / 50 / 37,5 / 25 µg/m³ | WHO AQG 2021, Table 0.1, tr. xvii (`references/9789240034228-eng.pdf`) | ✅ trích văn bản gốc |
| Ngưỡng Việt Nam | QCVN 05:2023/BTNMT Bảng 1: PM2.5 24 giờ **50 µg/Nm³** (45 từ 01/01/2026), trung bình năm 25 µg/Nm³; là **giới hạn tối đa**, không có số ngày vượt cho phép như WHO | `data/external/thresholds.csv` | ✅ trích văn bản gốc |
| Mức ô nhiễm Hà Nội | Một câu về mức PM2.5 điển hình của Hà Nội so với WHO | **Tự tính** từ `hourly_qc.parquet` ở bước EDA, không lấy số của báo chí | ⬜ |
| Tác động sức khỏe | PM2.5 gây hại cho tim mạch và hô hấp; WHO không đặt ngưỡng nào là an toàn hoàn toàn | WHO AQG 2021, chương 1 | ⬜ trích số trang |
| Nguồn thải theo tài liệu | Kiểm kê nguồn thải Hà Nội (giao thông, công nghiệp, đốt sinh khối, xây dựng) | Báo cáo Ngân hàng Thế giới / Bộ TN&MT / bài báo khoa học | ⬜ cần ≥ 2 nguồn độc lập |

**Vấn đề cần giải quyết:** PM2.5 ở Hà Nội lên xuống rất mạnh. Một đợt ô nhiễm có thể do **thời tiết** (gió lặng, lớp biên thấp, không mưa giữ bụi lại) hoặc do **nguồn thải tăng** (giao thông, đốt sinh khối). Nếu nhìn số liệu thô thì hai nhóm nguyên nhân này lẫn vào nhau. Quy hết cho thời tiết thì không ai phải làm gì. Quy hết cho nguồn thải thì có thể đầu tư vào biện pháp không hiệu quả.

### 1.2 Stakeholder và quyết định họ cần đưa ra

| Stakeholder | Quyết định | Cần biết gì | Câu hỏi |
|---|---|---|---|
| Người dân, nhất là nhóm nhạy cảm (trẻ em, người già, người bệnh hô hấp) | Khi nào nên hạn chế ra ngoài hoặc đeo khẩu trang | Mùa nào, giờ nào, kiểu thời tiết nào thì ô nhiễm; bao nhiêu ngày vượt ngưỡng | Q1, Q2, Q6 |
| Cơ quan quản lý môi trường (Sở TN&MT Hà Nội) | Ưu tiên kiểm soát nguồn thải nào | Giảm hoạt động con người thì PM2.5 giảm bao nhiêu; đốt sinh khối đóng góp bao nhiêu; giao thông có để lại dấu vết không | Q3, Q4, Q5, Q7 |
| Cơ quan quản lý (cảnh báo sớm) | Khi nào phát cảnh báo | Kiểu thời tiết nào báo trước đợt ô nhiễm | Q2, Q3 |
| Cộng đồng dữ liệu (OpenAQ, nhà nghiên cứu) | Có tin được dữ liệu quan trắc công khai không | Độ đầy đủ, độ lệch giữa các nguồn | Phát hiện phụ (data card mục 4–5) |

### 1.3 Câu hỏi chính

> **Ô nhiễm PM2.5 ở Hà Nội xảy ra khi nào, và bao nhiêu phần do thời tiết, bao nhiêu phần do hoạt động con người?**

### 1.4 Phạm vi

| | Chốt |
|---|---|
| Địa lý | Chỉ Hà Nội (khung tọa độ trong `ingest/openaq_locations.py`) |
| **Giai đoạn chính** | **01/02/2024 – 31/01/2025** (giờ Việt Nam), một năm trọn vẹn, nhiều trạm nhất (14–19 trạm mỗi tháng, 9 trạm core) |
| Giai đoạn mở rộng | 01/11/2022 – 31/10/2026: chỉ dùng cho các phần mô tả (Q6 theo mùa đông, Q4 với các Tết khác), luôn ghi kèm số trạm |
| Đơn vị thời gian | Theo giờ; theo ngày khi có ≥ 18/24 giờ dùng được |
| Nguồn | Hai nguồn **không nối chuỗi**: Đại sứ quán Mỹ (`us_embassy`) và mạng trạm Hà Nội (`hanoi_network`). So sánh chỉ làm trong cùng nguồn, dùng thay đổi tương đối (%) |
| Tầng trạm | Kết quả chính trên tầng **extended** (mọi trạm, ngày hợp lệ); bắt buộc chạy lại trên tầng **core** |

**Ngoài phạm vi** (đã loại, có lý do):
- Đánh giá tác động chính sách (Chỉ thị 20/CT-TTg, LEZ 2026): sau giữa 2025 chỉ còn 2–4 trạm gửi dữ liệu lên OpenAQ (data card 5.3).
- Xu hướng nhiều năm: dữ liệu không liên tục giữa các nguồn và các năm.
- Thành phố khác: TP.HCM chỉ có 1 trạm chuẩn.
- Dự báo PM2.5: đây là dự án diagnostic, không phải predictive.
- Quan hệ nhân quả chặt chẽ: dữ liệu quan sát, nên chỉ nói "gắn với", "sau khi điều chỉnh thời tiết".

### 1.5 Câu hỏi con, giả thuyết, và kết quả nào sẽ bác bỏ giả thuyết

Giả thuyết được viết **trước khi phân tích**. Cột cuối nói rõ kết quả nào thì coi là giả thuyết sai.

| # | Câu hỏi | Giả thuyết | Bác bỏ nếu | Ưu tiên |
|---|---|---|---|---|
| **Q1** | PM2.5 thay đổi thế nào theo mùa, ngày trong tuần, giờ trong ngày? | Mùa đông (11–2) cao nhất; có đỉnh vào giờ cao điểm sáng/tối; ngày thường cao hơn cuối tuần | Trung vị tháng 12–1 không cao hơn tháng 6–8; CI của chênh lệch ngày thường − cuối tuần chứa 0 | Bắt buộc |
| **Q2** | Thời tiết giải thích được bao nhiêu biến động của PM2.5? | Giờ gió yếu, không mưa, lớp biên thấp có PM2.5 cao hơn rõ rệt | Chênh lệch giữa nhóm thời tiết "xấu nhất" và "tốt nhất" (cùng mùa) có CI chứa 0 | Bắt buộc |
| **Q3** ✏️ | Đốt sinh khối có gắn với các đợt ô nhiễm không? Tách 2 vùng: **miền núi phía Bắc (tháng 2–4)** và **đồng bằng sông Hồng (tháng 10–12)**; tháng 6 của đồng bằng chỉ là phân tích phụ (xem ghi chú dưới bảng) | PM2.5 tăng sau khi số điểm cháy **phía đầu gió** tăng, trễ vài giờ đến vài ngày | Không có độ trễ nào cho tương quan dương vượt khoảng tin cậy của chuỗi đã xáo trộn theo khối | Nên có |
| **Q4** ✏️ | Khi hoạt động con người giảm (**Tết và các kỳ nghỉ lễ**), PM2.5 giảm bao nhiêu **sau khi điều chỉnh thời tiết**? | (a) Có giảm; (b) mức giảm sau điều chỉnh **nhỏ hơn** mức so sánh thô; (c) **có quan hệ liều lượng**: Tết (9 ngày) > nghỉ lễ 5 ngày > cuối tuần | (a) CI của mức giảm đã điều chỉnh chứa 0; (c) thứ tự Tết > lễ > cuối tuần không giữ | Bắt buộc |
| **Q5** | "Dấu vân tay" nguồn thải: NO₂ và CO có đồng biến với PM2.5 không? Tỷ lệ PM2.5/PM10 theo mùa? Bụi thô (PM10 − PM2.5) tập trung ở đâu, lúc nào? | Giờ cao điểm: NO₂ và PM2.5 cùng tăng (giao thông). Ngày có cháy: PM2.5 tăng mà NO₂ không tăng. Bụi thô cao ở nội thành | Tương quan NO₂–PM2.5 giờ cao điểm không khác giờ khác | Nên có |
| **Q6** | Bao nhiêu ngày vượt ngưỡng WHO 2021 và QCVN 05:2023? | Đa số ngày vượt AQG 15 µg/m³; vượt nhiều nhất trong mùa đông | Dưới 50 % số ngày hợp lệ vượt AQG | Bắt buộc |
| **Q7** | Nội thành khác ngoại thành thế nào khi **cùng thời tiết**? | Chênh lệch nội thành − ngoại thành dương, lớn nhất vào giờ cao điểm và ngày thường | CI của chênh lệch ghép cặp chứa 0; hoặc không khác giữa giờ cao điểm và giờ khác | Nên có |

✏️ **Q3 đã sửa mùa của vùng đồng bằng (2026-11-27, trước EDA, chỉ dựa trên số điểm cháy, chưa xem PM2.5):** giả thuyết cũ "tháng 6, 10" (đốt rơm sau hai vụ lúa) không khớp với số điểm VIIRS đếm được trong đa giác đồng bằng. Tháng 10–12 cao đều qua các năm (2023: 50/84/52; 2024: 94/115/76; 2025: 28/81/31 điểm). Tháng 6 thấp (14–33 điểm/năm). Tháng 1 dao động quá mạnh (6 điểm năm 2024, 153 điểm năm 2025) nên không đưa vào mùa chính. Vì vậy:
1. **Kiểm định chính** của vùng đồng bằng làm trên tháng 10–12. Giai đoạn chính có quý 10–12/2024, cũng là năm cao nhất.
2. **Tháng 6 giữ làm phân tích phụ, có ghi giới hạn:** vệ tinh có thể đếm thiếu vì mùa mưa nhiều mây, và vì đám cháy rơm nhỏ, ngắn. Nếu không thấy tín hiệu thì chỉ kết luận "không phát hiện được bằng dữ liệu vệ tinh", không kết luận "đốt rơm tháng 6 không ảnh hưởng".
3. Mùa của miền núi phía Bắc (tháng 2–4) giữ nguyên, vì khớp với kiểm tra khả thi.

✏️ **Q4 đã định nghĩa lại (2026-11-26):** dữ liệu chỉ đủ cho 1–2 lần Tết (data card 5.4). Vì vậy Q4 chuyển từ "4 lần Tết" sang **"các đợt giảm hoạt động con người"** trong phạm vi Hà Nội, theo 3 mức:

| Mức | Sự kiện | Vai trò |
|---|---|---|
| Mạnh | **Tết 2025** (25/1–2/2/2025; 7 trạm đủ dữ liệu) | Ca chính |
| Mạnh | Tết 2024 (1 trạm), Tết 2026 (2 trạm), Tết 2023 (chỉ Đại sứ quán, 58 % ngày) | Mô tả bổ sung, không gộp vào ước lượng chính |
| Trung bình | Nghỉ lễ 27/4–1/5/2024 (5 ngày; panel 10 trạm) | Ca thứ hai |
| ~~Loại~~ | ~~Nghỉ lễ 1 ngày: Giỗ Tổ 18/4/2024, Tết dương lịch 1/1/2025~~ | **Bỏ khỏi các mức phân tích (2026-11-27):** dữ liệu đủ (13–14 trạm) nhưng một ngày quá nhiễu: PM2.5 thành phố dao động ±46 % giữa các ngày thường (độ lệch chuẩn log 0,38 sau khi bỏ trung bình tháng), nên CI của một ngày khoảng ±111 %, không phân biệt được hiệu ứng. **Vẫn ghi trong `events.csv`** với vai trò chỉ để loại trừ: không được làm ngày đối chứng hay ngày làm việc nền (18/4 nằm trong cửa sổ đối chứng của lễ 30/4; 1/1 trong cửa sổ của Tết 2025) |
| Yếu | Cuối tuần trong giai đoạn chính (81 ngày cuối tuần có ≥ 5 trạm) | Mốc so sánh cho quan hệ liều lượng; dùng chung kết quả với Q1 |
| ~~Loại~~ | ~~2/9/2024~~ | **Bỏ (2026-11-27):** không có dữ liệu ở cả hai nguồn (mạng Hà Nội 0 trạm ngày 1–3/9, Đại sứ quán trống 28/8–6/9); bão Yagi 7/9 cũng làm hỏng ngày đối chứng sau lễ |

**Thiết kế ước lượng Q4 (chốt 2026-11-27, trước khi xem nồng độ PM2.5 trong các ngày sự kiện; mới chỉ đếm số trạm):**
1. **Panel trạm cân bằng cho từng sự kiện:** chỉ dùng các trạm có ≥ 70 % số ngày hợp lệ trong cửa sổ đối chứng (Tết 2025: 6 trạm 2161290, 2161292, 2161296, 2161312, 2161320, 2161323; 27/4–1/5/2024: 10 trạm, ngưỡng 60 % vì 20–26/4 mất toàn mạng). Lý do: số trạm của mạng giảm từ 11 xuống 6–7 sau 5/2/2025; nếu gộp mọi trạm thì một phần "mức giảm" sẽ đến từ việc đổi nhóm trạm (Simpson, D3).
2. **Cửa sổ đối chứng của Tết 2025 được phép vượt khỏi giai đoạn chính** (tới hết ±6 tuần, tức 15/3/2025), vì Tết nằm sát ngày cuối của giai đoạn.
3. **Ước lượng chính: matching** như mục 2.1 (giữ phương pháp đã chốt trước EDA).
4. **Kiểm tra chéo (khai báo trước): hồi quy log-tuyến tính** `log PM2.5 ~ trạm + tháng + nhóm thời tiết (mục 2.3) + điểm cháy + {Tết, lễ 5 ngày, cuối tuần, ngày lễ khác (biến kiểm soát, không báo cáo)}` trên mọi trạm-ngày hợp lệ của giai đoạn; exp(β) − 1 = % thay đổi; CI bằng block bootstrap. Ưu điểm: ước lượng cả 3 mức liều lượng trong cùng một model và dùng hết số ngày, trong khi matching bỏ phần lớn số ngày. Hai cách phải cùng chiều thì mới kết luận (a).
5. **Lặp lại trong nguồn thứ hai:** chạy cùng thủ tục trên trạm Đại sứ quán 7441 (đủ dữ liệu cho Tết 2025 và 27/4–1/5/2024). So sánh bằng %, không so mức tuyệt đối giữa hai nguồn.

**Confounder riêng của Tết, phải xử lý khi matching:** (1) Tết rơi vào đầu mùa đốt nương rẫy (tháng 2–4), nên số điểm cháy phía đầu gió là biến kiểm soát; (2) giao thông tăng mạnh **trước** Tết, nên ngày đối chứng không lấy trong 7 ngày trước kỳ nghỉ; (3) pháo hoa đêm Giao thừa tạo đỉnh ngắn, nên tách riêng đêm Giao thừa.

### 1.6 Tiêu chí thành công

1. Q1, Q2, Q4, Q6 có câu trả lời **bằng con số kèm khoảng tin cậy 95 %** (block bootstrap).
2. Kết luận **không đổi chiều** khi: đổi tầng trạm (extended → core), đổi mức QC (`!= invalid` → `== ok`), đổi cách chia nhóm thời tiết (mục 2.3).
3. Mỗi con số trong báo cáo truy được về một script đọc `hourly_qc.parquet` (không lọc tay).
4. Ghi rõ những gì **không** trả lời được và vì sao (mục giới hạn).

---

## Phần 2 — Analytic approach

### 2.1 Loại phân tích và method

| Câu hỏi | Loại | Method | Đơn vị phân tích | Vì sao chọn |
|---|---|---|---|---|
| Q1 | Descriptive | Trung vị và IQR theo tháng × ngày trong tuần × giờ; chu kỳ ngày tách mùa | Trạm-giờ → trung vị các trạm | Trả lời trực tiếp người dân; trung vị không bị đỉnh cực trị kéo lệch |
| Q2 | Diagnostic | Chia nhóm theo gió × mưa × lớp biên (trong cùng mùa); pollution rose; tỷ lệ phương sai giải thích được bởi nhóm thời tiết | Giờ | Dễ giải thích hơn hồi quy và thấy được tương tác giữa các biến |
| Q3 | Diagnostic | Cross-correlation độ trễ 0–72 giờ giữa số điểm cháy phía đầu gió (theo vùng) và PM2.5; so ngày gió từ vùng cháy với ngày gió hướng khác | Giờ (số điểm cháy cộng dồn 24 giờ) | Đốt sinh khối tác động có độ trễ và phụ thuộc hướng gió |
| Q4 | Inferential (thí nghiệm tự nhiên) | **Matching**: mỗi ngày sự kiện ghép với ≥ 3 ngày đối chứng cùng trạm, trong ±6 tuần, cùng nhóm thời tiết (mục 2.3), cùng mức điểm cháy; hiệu ứng = % thay đổi; so với chênh lệch thô | Trạm-ngày | Kiểm soát confounder thời tiết mà không cần model phức tạp |
| Q5 | Diagnostic | Tương quan NO₂–PM2.5 theo giờ trong ngày và theo mùa; phân phối PM2.5/PM10; so ngày có cháy với ngày không cháy | Trạm-giờ | Chất chỉ thị nguồn thải được dùng rộng rãi trong nghiên cứu |
| Q6 | Descriptive | Đếm ngày vượt từng mức WHO (AQG, IT-1…IT-4) theo trạm; tỷ lệ trên số ngày hợp lệ (không phải trên 365) | Trạm-ngày | Trả lời trực tiếp; mẫu số là ngày hợp lệ để không bị độ phủ làm lệch |
| Q7 | Comparative | Chênh lệch nội thành − ngoại thành **ghép cặp theo giờ** (cùng giờ thì cùng thời tiết); theo giờ trong ngày, ngày thường / cuối tuần | Giờ | Hai nhóm trạm chịu cùng thời tiết, nên thời tiết tự được kiểm soát |
| Deweathering | Predictive phục vụ diagnostic (**phần ML**) | Deweathering bằng gradient boosting: PM2.5 ~ thời tiết + biến thời gian (**không** có biến sự kiện); phần dư trong ngày sự kiện = tín hiệu do con người | Trạm-giờ | Kiểm tra chéo kết quả matching của Q2, Q4 |

### 2.2 Độ bất định và kiểm định

- **Block bootstrap**, khối 7 ngày, 2.000 lần lặp: dữ liệu theo giờ tự tương quan mạnh, nên bootstrap từng giờ sẽ cho CI quá hẹp.
- **Multiple comparisons:** khi kiểm định nhiều trạm hoặc nhiều sự kiện thì dùng Benjamini–Hochberg (FDR 5 %) và báo cáo cả số chưa hiệu chỉnh.
- Báo cáo **effect size** (µg/m³ và %) trước, p-value sau.

### 2.3 Nhóm thời tiết (dùng chung cho Q2, Q4)

Chốt trước khi phân tích. Ngưỡng tính trên **giai đoạn chính**, theo từng mùa:

| Biến | Cách chia | Sensitivity |
|---|---|---|
| Tốc độ gió 10 m (trung bình ngày) | 3 nhóm theo tercile | 2 nhóm (trung vị) |
| Mưa | có (≥ 1 mm/ngày) / không | ngưỡng 0,1 mm |
| Độ cao lớp biên (trung bình 9–17 giờ) | 3 nhóm theo tercile | 2 nhóm |
| Hướng gió | 4 góc phần tư | 8 hướng |

**Cài đặt (2026-11-27, chốt trên dữ liệu thời tiết, trước khi xem PM2.5):** ngày theo giờ VN, đủ 24 giờ thời tiết của ô ERA5 của trạm. Lớp biên gồm cả 9 giờ và 17 giờ. Hướng gió ngày là hướng của vector gió trung bình. Góc phần tư: NE 0–90°, SE 90–180°, SW 180–270°, NW 270–360°; 8 hướng: mỗi hướng 45° quanh N, NE, … Ranh giới 0/90/180/270° được chọn vì có ít ngày nằm sát ranh giới nhất. Ngưỡng tercile và trung vị tính trên mọi trạm-ngày của giai đoạn chính (38 trạm, kể cả trạm không đo PM2.5), làm tròn 0,01; giá trị đúng bằng ngưỡng vào nhóm dưới. Ngưỡng nằm ở `reports/weather_groups.csv`, các cột nhóm ở `data/processed/features_daily.parquet` (data card mục 3c).

### 2.4 Phần ML được thiết kế sẵn

Không gắn vào phút chót. Pipeline có sẵn chỗ cho:
- **Feature table** `data/processed/features_hourly.parquet`: trạm × giờ, các cột thời tiết, cháy, lịch. Dùng chung với Q2, Q3, Q4.
- **Model registry** `models/<tên>/<ngày>/`: model, tham số, điểm trên tập test (chia theo thời gian), commit hash.
- **Predictions** `data/processed/deweathered.parquet`: giá trị dự đoán và phần dư, có cột `model_version`.

---

## Phần 3 — Data requirements

### 3.1 Bảng biến

| Biến | Đơn vị gốc → đích | Nguồn | Độ phân giải | Câu hỏi | Trạng thái |
|---|---|---|---|---|---|
| `pm25`, `pm10` | µg/m³ → µg/m³ | OpenAQ | Trạm-giờ | Q1–Q7 | ✅ `hourly_qc.parquet` |
| `no2`, `co` | µg/m³ → µg/m³ | OpenAQ | Trạm-giờ | Q5, Q7 | ⚠️ QC mới có Q1, Q3 (data card 5.14) |
| `source`, tầng trạm | — | Pipeline | Trạm | Mọi câu | ✅ `reports/data_capture.csv` |
| **Vùng trạm** (nội thành / ngoại thành) | — | Địa chỉ trạm + danh sách quận nội thành | Trạm | Q5, Q7 | ✅ `data/external/station_zone.csv` (12 quận cũ; kiểm chéo bằng khoảng cách) |
| Nhiệt độ, độ ẩm, mưa, áp suất | °C, %, mm, hPa | ERA5 (Open-Meteo) | Ô lưới-giờ | Q2, Q4 | ✅ |
| Gió 10 m (tốc độ, hướng) | m/s; độ | ERA5 | Ô lưới-giờ | Q2, Q3, Q4 | ✅ `weather_hourly.parquet` (dữ liệu gốc đã là m/s) |
| Độ cao lớp biên | m | ERA5 (Open-Meteo + CDS lấp 1–6/2024) | Ô lưới-giờ | Q2, Q4 | ✅ `weather_hourly.parquet` (cột `blh_source`) |
| Điểm cháy (tọa độ, giờ, độ tin cậy, FRP) | — | NASA FIRMS | Điểm | Q3, Q4, Q5 | ✅ `fire_points.parquet`; ngày vệ tinh mất dữ liệu ở `fire_days.parquet` (39 ngày) |
| Số điểm cháy phía đầu gió theo vùng | điểm/24 giờ | Tính từ FIRMS + gió | Vùng-giờ | Q3, Q4 | ✅ `features_hourly.parquet` (`fires_<vùng>[_up]_24h`, NULL khi `fire_missing`) |
| Sự kiện | ngày | `data/external/events.csv` | Ngày | Q4 | ✅ 4 lần Tết và 27/4–1/5/2024 (`role=analysis`, làm bù thứ Bảy 4/5/2024); 18/4/2024 và 1/1/2025 (`role=exclude`); 2/9/2024 đã bỏ. Nguồn thứ cấp (báo chí) |
| Ngưỡng WHO | µg/m³ | `data/external/thresholds.csv` | — | Q6 | ✅ |
| Ngưỡng QCVN 05:2023 | µg/Nm³ (25 °C, 760 mmHg) | `data/external/thresholds.csv` | — | Q6 | ✅ (ngưỡng theo `valid_from`/`valid_to`) |
| `pm25_cams` | µg/m³ | CAMS | Lưới-giờ | Đối chiếu | ✅ chỉ đối chiếu, không lấp chỗ trống |

### 3.2 Định nghĩa thống nhất

| Khái niệm | Định nghĩa |
|---|---|
| Giờ dùng được | `qc_level != "invalid"` (sensitivity: `== "ok"`) |
| Ngày hợp lệ | ≥ 18/24 giờ dùng được, ngày tính theo **giờ Việt Nam** |
| Mùa | Đông 12–2, xuân 3–4, hè 5–8, thu 9–11 (sensitivity: mùa khô 11–4 / mùa mưa 5–10) |
| Giờ cao điểm | 7–9 giờ và 17–19 giờ, ngày làm việc |
| Ngày vượt ngưỡng | Trung bình ngày hợp lệ > ngưỡng 24 giờ |
| Vùng cháy | (a) miền núi phía Bắc = ngoài đồng bằng và từ 20°N trở lên (gồm cả bắc Lào, nam Vân Nam/Quảng Tây trong khung tải); (b) đồng bằng sông Hồng = đa giác vẽ tay theo Hà Nội và 9 tỉnh đồng bằng, sai số khoảng 10–20 km (`transform/fires.py` F6, chốt 2026-11-27). Đếm bằng VIIRS S-NPP, độ tin cậy n/h, bỏ nguồn nhiệt cố định. Sensitivity: bán kính 300 km quanh Hà Nội |
| Phía đầu gió | Góc giữa hướng từ Hà Nội tới điểm cháy và hướng gió (hướng gió **thổi từ đó tới**, quy ước khí tượng) ≤ 45°, gió lấy ở ô ERA5 gần trung tâm Hà Nội vào giờ phát hiện điểm cháy |

### 3.3 Còn thiếu trước khi bắt đầu EDA

| Việc | Chặn câu hỏi |
|---|---|
| ~~Thêm 27/4–1/5/2024, 18/4/2024, 1/1/2025 vào `events.csv`~~ ✅ 2026-11-27 | Q4 |
| ~~Lập `station_zone.csv` (nội thành / ngoại thành)~~ ✅ 2026-11-27 | Q5, Q7 |
| ~~Lấp lớp biên từ CDS và kiểm tra khớp trên 7–12/2024~~ ✅ 2026-11-27 | Q2, Q4 |
| QC cho khí (NO₂, CO) | Q5 |
| ~~QC FIRMS (ngày S-NPP = 0, MODIS > 0)~~ ✅ 2026-11-27 (39 ngày) | Q3 |
| Định nghĩa "cùng mức điểm cháy" cho matching Q4 và dạng của biến điểm cháy trong hồi quy kiểm tra chéo: vùng nào (`rrd`, `north_mountains`, `r300`), tổng hay chỉ phía đầu gió, chia mức thế nào, xử lý ngày `fire_missing` (217 trạm-ngày hợp lệ của giai đoạn chính). Số điểm cháy theo ngày đã có trong `features_daily.parquet` | Q4 |
| Tính lại các con số có từ trước khi có QC (tỷ lệ hai nguồn, CAMS r) | Data card 5.1, 5.9 |
| ~~Văn bản QCVN 05:2023 có Bảng 1~~ ✅ 2026-11-27 | Q6 (phần QCVN) |

---

## 4. Thứ tự ưu tiên

Nếu phải thu hẹp, bỏ theo thứ tự: deweathering (ML) → Q3 → Q5 → Q7. **Luôn giữ Q1, Q2, Q4, Q6.**
Nếu bỏ deweathering thì phần ML chuyển thành: feature table + một baseline deweathering đơn giản (hồi quy tuyến tính theo nhóm thời tiết).

## 5. Nhật ký thay đổi

| Ngày | Thay đổi | Lý do |
|---|---|---|
| 2026-11-26 | v1. Giai đoạn chính 2/2024–1/2025; Q4 chuyển thành "các đợt giảm hoạt động con người" (Tết 2025 + 2 kỳ nghỉ lễ 2024 + cuối tuần, quan hệ liều lượng); thêm cột "bác bỏ nếu"; chốt nhóm thời tiết và định nghĩa trước EDA | Tết chỉ đủ 1–2 lần (data card 5.4); sau giữa 2025 thiếu trạm (5.3); 38 trạm và tầng trạm (data card mục 4) |
| 2026-11-27 | Vùng trạm chốt theo địa giới hành chính trước 1/7/2025 (12 quận = nội thành); sensitivity dự kiến: bỏ các trạm ven ranh giới (An Khánh, Võng La) | Chốt trước EDA, xem data card mục 1 |
| 2026-11-27 | Q4: bỏ 2/9/2024; thêm mức nghỉ lễ 1 ngày (18/4/2024, 1/1/2025); panel trạm cân bằng cho từng sự kiện; cửa sổ đối chứng của Tết 2025 được kéo dài tới 15/3/2025; hồi quy log-tuyến tính là kiểm tra chéo khai báo trước; lặp lại trên trạm Đại sứ quán | Đếm số trạm quanh các sự kiện từ `daily.parquet` (chưa xem nồng độ) |
| 2026-11-27 | Q6 dùng cả QCVN 05:2023: ngưỡng PM2.5 24 giờ áp theo ngày (50 đến hết 2025, 45 từ 01/01/2026). Ngày hợp lệ vẫn theo quy tắc ≥ 18/24 giờ của EPA vì QCVN không quy định tỷ lệ dữ liệu tối thiểu; đơn vị µg/Nm³ coi như µg/m³ của OpenAQ (không quy đổi nhiệt độ, áp suất), ghi vào phần giới hạn | Có văn bản gốc |
| 2026-11-27 | Q4: bỏ mức nghỉ lễ 1 ngày (18/4/2024, 1/1/2025) khỏi phân tích, giữ làm cờ loại trừ; quan hệ liều lượng còn 3 mức: Tết > lễ 5 ngày > cuối tuần | Sức thống kê: một ngày có CI khoảng ±111 % (đo trên ngày thường, không xem nồng độ ngày lễ) |
| 2026-11-27 | `events.csv` có đủ các kỳ nghỉ của Q4: lễ 27/4–1/5/2024 (5 ngày; thứ Hai 29/4 hoán đổi sang thứ Bảy 4/5) và hai ngày lễ chỉ để loại trừ | Tra nguồn báo chí |
| 2026-11-27 | Q3: mùa của vùng đồng bằng sông Hồng đổi từ "tháng 6, 10" sang **tháng 10–12** (kiểm định chính); tháng 6 thành phân tích phụ có ghi giới hạn (mây, đám cháy nhỏ); miền núi giữ tháng 2–4 | Số điểm cháy VIIRS theo tháng và năm trong đa giác đồng bằng (F6); khai báo trước EDA, chưa xem PM2.5 |
| 2026-11-27 | Cài đặt nhóm thời tiết mục 2.3: ngày giờ VN đủ 24 giờ, lớp biên gồm 9 và 17 giờ, hướng gió là vector trung bình, góc phần tư 0/90/180/270°, ngưỡng trên mọi trạm-ngày của giai đoạn chính, giá trị bằng ngưỡng vào nhóm dưới. Thêm việc còn thiếu ở mục 3.3: định nghĩa "cùng mức điểm cháy" cho Q4 | Dựng bảng `features_daily.parquet`; ranh giới góc phần tư chọn theo phân bố hướng gió (ít ngày nằm sát ranh giới nhất), chưa xem PM2.5 |
