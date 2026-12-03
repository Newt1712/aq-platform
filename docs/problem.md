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
- Dự báo PM2.5 (dự đoán **giá trị tương lai** để cảnh báo): đây là dự án diagnostic. ✏️ 2026-12-02, cho rõ: phần ML (deweathering, mục 2.1) **có** dự đoán, nhưng là dự đoán PM2.5 của một ngày từ thời tiết **đã đo** của ngày đó và các ngày trước, để tách phần do thời tiết; mô hình không dùng PM2.5 quá khứ và không được dùng hay đánh giá như mô hình dự báo.
- Quan hệ nhân quả chặt chẽ: dữ liệu quan sát, nên chỉ nói "gắn với", "sau khi điều chỉnh thời tiết".
- **Q5 (dấu vân tay nguồn thải) và Q7 (nội thành / ngoại thành):** không làm, theo thứ tự ưu tiên ở mục 4. Dữ liệu đủ, nên lý do không phải là thiếu dữ liệu (số đếm ở mục 4).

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
| Yếu | Cuối tuần trong giai đoạn chính (82 ngày cuối tuần không phải kỳ nghỉ có ≥ 5 trạm) | Mốc so sánh cho quan hệ liều lượng; dùng chung kết quả với Q1 |
| ~~Loại~~ | ~~2/9/2024~~ | **Bỏ (2026-11-27):** không có dữ liệu ở cả hai nguồn (mạng Hà Nội 0 trạm ngày 1–3/9, Đại sứ quán trống 28/8–6/9); bão Yagi 7/9 cũng làm hỏng ngày đối chứng sau lễ |

**Thiết kế ước lượng Q4 (chốt 2026-11-27, trước khi xem nồng độ PM2.5 trong các ngày sự kiện; mới chỉ đếm số trạm):**
1. **Panel trạm cân bằng cho từng sự kiện:** chỉ dùng các trạm có ≥ 70 % số ngày hợp lệ trong cửa sổ đối chứng (Tết 2025: 6 trạm 2161290, 2161292, 2161296, 2161312, 2161320, 2161323; 27/4–1/5/2024: 10 trạm, ngưỡng 60 % vì 20–26/4 mất toàn mạng). Lý do: số trạm của mạng giảm từ 11 xuống 6–7 sau 5/2/2025; nếu gộp mọi trạm thì một phần "mức giảm" sẽ đến từ việc đổi nhóm trạm (Simpson, D3).
2. **Cửa sổ đối chứng của Tết 2025 được phép vượt khỏi giai đoạn chính** (tới hết ±6 tuần, tức 15/3/2025), vì Tết nằm sát ngày cuối của giai đoạn.
3. **Ước lượng chính: matching** như mục 2.1 (giữ phương pháp đã chốt trước EDA).
4. **Kiểm tra chéo (khai báo trước): hồi quy log-tuyến tính** `log PM2.5 ~ trạm + tháng + nhóm thời tiết (mục 2.3) + điểm cháy + {Tết, lễ 5 ngày, cuối tuần, ngày lễ khác (biến kiểm soát, không báo cáo)}` trên mọi trạm-ngày hợp lệ của giai đoạn; exp(β) − 1 = % thay đổi; CI bằng block bootstrap. Ưu điểm: ước lượng cả 3 mức liều lượng trong cùng một model và dùng hết số ngày, trong khi matching bỏ phần lớn số ngày. Hai cách phải cùng chiều thì mới kết luận (a).
5. **Lặp lại trong nguồn thứ hai:** chạy cùng thủ tục trên trạm Đại sứ quán 7441 (đủ dữ liệu cho Tết 2025 và 27/4–1/5/2024). So sánh bằng %, không so mức tuyệt đối giữa hai nguồn.

6. **Mức điểm cháy (chốt 2026-11-27, trước khi xem PM2.5):** `fires_up_day` = số điểm cháy VIIRS **phía đầu gió** trong ngày của hai vùng Q3 (`north_mountains` + `rrd`); 2 mức theo trung vị của mùa trên giai đoạn chính. Ngày `fire_missing` không ghép được (hai sự kiện chính không có ngày nào bị). Trong hồi quy kiểm tra chéo: `log(1 + fires_up_day)`, bỏ trạm-ngày `fire_missing`; chạy thêm model không có biến cháy trên đủ mọi ngày. Sensitivity: thay bằng `fires_r300_up_day`.
7. **Khóa ghép (đổi 2026-11-27, trước khi xem PM2.5):** phương án chính ghép theo **gió 2 nhóm, mưa ≥ 1 mm, lớp biên 2 nhóm, mức cháy**. Lý do: theo thiết kế ban đầu (3 nhóm gió, mưa, 3 nhóm lớp biên, 4 hướng, cộng mức cháy), Tết 2025 chỉ ghép được 6/41 trạm-ngày của mạng Hà Nội (2/7 ngày); bỏ biến cháy cũng chỉ 10/41, nên nguyên nhân chính là chia quá nhỏ theo thời tiết. Phương án chính ghép được 38/41 (7/7 ngày); lễ 30/4/2024 được 17/45 (4/5 ngày). (Số đếm sau khi sửa nhãn giờ; lúc quyết định là 6/43, 38/43 và 21/45, kết luận chọn không đổi.) Hướng gió bỏ khỏi khóa ghép, nhưng có trong hồi quy kiểm tra chéo và đã tham gia một phần qua biến cháy phía đầu gió. **Sensitivity bắt buộc**, báo cáo kèm số ghép được: tercile; thêm hướng gió; đủ mọi nhóm; không ghép mức cháy. Số đếm: `reports/q4_matchability.csv`.

8. **Cách tính cụ thể (chốt 2026-11-29, trước khi so PM2.5 ngày sự kiện với ngày đối chứng).** *Đã thấy khi quyết định:* số ngày ghép được (điểm 7); kết quả Q1, gồm phép so thô ngày thường − cuối tuần và calendar heatmap, **trên đó có giá trị ngày của cả hai sự kiện**; kết quả Q2, Q6. *Chưa tính:* bất kỳ phép so nào giữa ngày sự kiện và ngày đối chứng.
   - **Ngày đặc biệt** (không làm ngày đối chứng, không nằm trong đợt placebo): mọi đợt trong `events.csv`, ngày làm bù, 7 ngày trước mỗi Tết.
   - **Hiệu ứng của một trạm-ngày sự kiện:** d = ln(PM2.5 ngày đó) − trung bình ln(PM2.5) của các ngày đối chứng ghép được (cùng trạm, ±6 tuần, cùng khóa ghép, ≥ 3 ngày). **Gộp:** E = exp(trung bình d trên các trạm-ngày ghép được) − 1, tính bằng %. **So thô** (cho giả thuyết b): trên **đúng các trạm-ngày đó**, thay đối chứng ghép bằng mọi ngày đối chứng hợp lệ của trạm trong cửa sổ.
   - **Đêm Giao thừa:** phương án chính bỏ ngày 29/1/2025 (chứa giờ pháo hoa sau nửa đêm) khỏi ngày sự kiện; sensitivity giữ lại. Mô tả riêng PM2.5 theo giờ từ 18:00 ngày 28/1 đến 06:00 ngày 29/1.
   - **CI (cả matching và hồi quy): placebo theo thời gian.** Đợt placebo = mọi đoạn ngày liên tiếp có cùng độ dài lịch với sự kiện, bắt đầu từ 01/02/2024 và kết thúc trước 16/3/2025, không chạm ngày đặc biệt nào; bỏ cùng vị trí ngày như sự kiện (ngày thứ 5 của Tết, tức Giao thừa). Mỗi đợt được tính **đúng như sự kiện thật** (cùng panel trạm, cùng khóa ghép, đối chứng ±6 tuần không gồm chính đợt đó). Chỉ giữ đợt placebo có số trạm-ngày ghép được ≥ 50 % của sự kiện thật. Ước lượng placebo e_p coi là sai số khi hiệu ứng thật bằng 0. CI 95 % = [E − q97,5(e_p), E − q2,5(e_p)] trên thang log rồi đổi ra %. Dưới 50 đợt hợp lệ thì không báo CI. Sensitivity: chỉ dùng đợt placebo nằm trọn trong cùng mùa với sự kiện. Lý do không dùng block bootstrap: mỗi sự kiện chỉ xảy ra một lần, lấy mẫu lại không tạo ra "một lần Tết khác".
   - **(a)** cho từng sự kiện (Tết 2025 là ca chính, lễ 30/4/2024 là ca hai): bác bỏ nếu CI của E chứa 0 hoặc E ≥ 0. Kết luận "có giảm" chỉ khi thêm điều kiện hồi quy kiểm tra chéo cùng chiều (điểm 4); nếu khác chiều thì ghi "hai cách không thống nhất".
   - **(b):** D = (trung bình d đã ghép) − (trung bình d thô), trên thang log. Giả thuyết "mức giảm sau điều chỉnh nhỏ hơn" nghĩa là D > 0. Bác bỏ nếu CI placebo của D chứa 0 hoặc D ≤ 0.
   - **(c) mức cuối tuần:** cùng cách ghép: mỗi trạm-ngày thứ Bảy, Chủ nhật không phải ngày đặc biệt trong giai đoạn chính (mọi trạm mạng Hà Nội) ghép với ngày thứ Hai–thứ Sáu không đặc biệt, cùng trạm, ±6 tuần, cùng khóa ghép, ≥ 3 ngày. CI: block bootstrap theo **tuần lịch** (khối 4 tuần). Bác bỏ (c) nếu thứ tự mức giảm theo điểm ước lượng không phải Tết > lễ 5 ngày > cuối tuần.
   - **Hồi quy kiểm tra chéo (điểm 4):** mọi trạm-ngày hợp lệ, 01/02/2024–15/3/2025; nhóm thời tiết theo mục 2.3 (gió, lớp biên tercile; mưa; 4 góc phần tư); thêm biến 7 ngày trước Tết (kiểm soát, không báo cáo); bỏ ngày 29/1/2025. Biến Tết gồm mọi ngày Tết trong mẫu (báo kèm số trạm-ngày theo năm). CI của Tết và lễ: placebo như trên (thêm một biến chỉ báo cho đợt placebo rồi đọc hệ số). CI của cuối tuần: block bootstrap ngày lịch, khối 7 ngày. Lặp lại trên trạm Đại sứ quán (không có biến trạm).
   - **Sensitivity** (báo kèm số ghép được): các khóa ghép ở điểm 7; tầng core (panel ∩ core); `qc == ok`; giữ ngày Giao thừa; placebo cùng mùa. Kết luận "không đổi chiều" khi mọi phương án cho E cùng dấu.
   - **Balance:** với phương án chính, so trung bình gió, mưa, lớp biên (giá trị liên tục) và số điểm cháy đầu gió giữa trạm-ngày sự kiện ghép được và các ngày đối chứng của chúng. Chỉ mô tả.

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
| Q2 | Diagnostic | Chia nhóm theo gió × mưa × lớp biên (trong cùng mùa); pollution rose; tỷ lệ phương sai giải thích được bởi nhóm thời tiết | Ngày của thành phố (✏️ đổi từ "giờ", xem cách tính bên dưới) | Dễ giải thích hơn hồi quy và thấy được tương tác giữa các biến |
| Q3 | Diagnostic | Cross-correlation độ trễ 0–72 giờ giữa số điểm cháy phía đầu gió (theo vùng) và PM2.5; so ngày gió từ vùng cháy với ngày gió hướng khác | Giờ (số điểm cháy cộng dồn 24 giờ) | Đốt sinh khối tác động có độ trễ và phụ thuộc hướng gió |
| Q4 | Inferential (thí nghiệm tự nhiên) | **Matching**: mỗi ngày sự kiện ghép với ≥ 3 ngày đối chứng cùng trạm, trong ±6 tuần, cùng nhóm thời tiết và cùng mức điểm cháy (khóa ghép: mục 1.5, điểm 6–7); hiệu ứng = % thay đổi; so với chênh lệch thô | Trạm-ngày | Kiểm soát confounder thời tiết mà không cần model phức tạp |
| Q5 | Diagnostic | Tương quan NO₂–PM2.5 theo giờ trong ngày và theo mùa; phân phối PM2.5/PM10; so ngày có cháy với ngày không cháy | Trạm-giờ | Chất chỉ thị nguồn thải được dùng rộng rãi trong nghiên cứu |
| Q6 | Descriptive | Đếm ngày vượt từng mức WHO (AQG, IT-1…IT-4) theo trạm; tỷ lệ trên số ngày hợp lệ (không phải trên 365) | Trạm-ngày | Trả lời trực tiếp; mẫu số là ngày hợp lệ để không bị độ phủ làm lệch |
| Q7 | Comparative | Chênh lệch nội thành − ngoại thành **ghép cặp theo giờ** (cùng giờ thì cùng thời tiết); theo giờ trong ngày, ngày thường / cuối tuần | Giờ | Hai nhóm trạm chịu cùng thời tiết, nên thời tiết tự được kiểm soát |
| Deweathering ✏️ | Predictive phục vụ diagnostic (**phần ML**) | Gradient boosting dự đoán ln PM2.5 ngày từ thời tiết đo được của chính ngày đó và 1–3 ngày trước, lịch theo mùa, điểm cháy (**không** có biến sự kiện, thứ trong tuần hay PM2.5 quá khứ); đánh giá leave-one-year-out. Chi tiết: mục "DW" bên dưới | **Trạm-ngày, một trạm (Đại sứ quán), 2016 – 4/2025** (✏️ 2026-12-02: sửa từ "Trạm-giờ"; khối "DW" đã chốt theo ngày từ 2026-12-01) | (D1, D2) thời tiết dự đoán được bao nhiêu, bổ sung cho Q2 (Q2 chia nhóm, không xét tích tụ và nghịch nhiệt); phần dư dịp Tết chỉ để khám phá; so với matching của Q4M trên cùng các đợt (mục "MC") |

**Q1 — cách tính cụ thể (chốt 2026-11-27, trước khi chạy phân tích Q1):**
- **Dữ liệu:** PM2.5, `qc != invalid`, giai đoạn chính. Mạng Hà Nội là kết quả chính; trạm Đại sứ quán tính riêng để lặp lại.
- **Giá trị thành phố:** trung vị giữa các trạm. Theo ngày dùng trung bình ngày hợp lệ của trạm; theo giờ dùng giá trị giờ. Mạng Hà Nội cần ≥ 3 trạm mới tính.
- **Mùa:** S = trung vị của giá trị ngày trong tháng 12/2024 và 1/2025, trừ trung vị trong tháng 6–8/2024. Bác bỏ nếu S ≤ 0. Bootstrap lấy lại khối **trong từng nhóm tháng**. Trung vị của đủ 12 tháng được báo cáo kèm, để đối chiếu phát biểu "11–2 cao nhất".
- **Ngày thường − cuối tuần:** D = trung vị giá trị ngày của thứ Hai–thứ Sáu trừ trung vị của thứ Bảy–Chủ nhật; bỏ mọi kỳ nghỉ trong `events.csv` và ngày làm bù. Bác bỏ giả thuyết "ngày thường cao hơn" nếu CI 95 % của D chứa 0. Báo cáo thêm D theo % của trung vị cuối tuần.
- **Chu kỳ ngày:** trung vị theo giờ của giá trị thành phố, tách mùa × ngày thường/cuối tuần. Giả thuyết "đỉnh vào giờ cao điểm" không có tiêu chí bác bỏ định trước, nên chỉ **mô tả**: giờ có đỉnh buổi sáng (4–11 giờ) và buổi tối (15–23 giờ).
- **CI:** block bootstrap vòng, khối 7 ngày **lịch**, 2.000 lần, phân vị 2,5–97,5, seed cố định. Ngày thiếu vẫn giữ chỗ trong khối.
- **Sensitivity:** tầng core; `qc == ok`; riêng chu kỳ ngày thêm bản bỏ trạm 2161292 và 4946811 (data card 5.12).

**Q1 — phần bổ sung (ghi 2026-11-28, trước khi tính các phần này nhưng SAU khi đã thấy hai kiểm định, bảng theo tháng và các đường trung vị theo giờ).** Không có kiểm định giả thuyết mới nào cho Q1; hai kiểm định ở trên giữ nguyên.
- **Theo thứ:** trung vị, tứ phân vị và số ngày cho từng thứ, từng thứ × giờ, và từng tháng × thứ × giờ (method mục 2.1), trên giá trị thành phố; bỏ kỳ nghỉ và ngày làm bù như phép so thường/cuối tuần. Chỉ mô tả. Ô tháng × thứ × giờ có khoảng 4–5 ngày nên chỉ xuất bảng, không vẽ và không diễn giải từng ô.
- **CI cho đường theo giờ:** CI 95 % **từng điểm** (không đồng thời cho cả đường) của trung vị mỗi giờ, theo mùa × loại ngày, phương án chính. Block bootstrap như trên, lấy lại riêng trong từng đoạn lịch liền nhau của mùa (mùa đông của giai đoạn chính gồm 2/2024 và 12/2024–1/2025). Giờ có dưới 10 ngày thì không tính CI. Hai dải chồng nhau hay tách nhau **không** được dùng làm kiểm định.
- **Ngày cả mạng mất dữ liệu (kiểm MNAR):** "ngày trống" = ngày của giai đoạn chính mà mạng Hà Nội không có giá trị thành phố (dưới 3 trạm hợp lệ). Với mỗi ngày trống có giá trị Đại sứ quán, lấy giá trị đó trừ trung vị Đại sứ quán của các ngày **không trống cùng tháng**; tóm tắt bằng trung vị các độ lệch, CI 95 % bằng block bootstrap trên lịch. Làm tương tự với gió, mưa và lớp biên theo ngày (ô ERA5 gần trung tâm). **Cách đọc:** CI của PM2.5 không chứa 0 → có dấu hiệu việc mất dữ liệu gắn với mức ô nhiễm, trung vị của mạng có thể lệch; CI chứa 0 → **không phát hiện** dấu hiệu, không phải bằng chứng là không có MNAR. Báo cáo số ngày trống và số ngày kiểm được.
- **Calendar heatmap:** giá trị thành phố theo ngày của từng nguồn, 11/2022–10/2026, bậc màu theo mốc WHO 24 giờ; ngày không có giá trị tô khác hẳn mọi mức nồng độ; kèm số trạm mạng theo tháng. Chỉ mô tả, không kết luận xu hướng (mục 1.4).
- **Chồng NO₂ lên chu kỳ ngày:** chuyển sang Q5 (câu hỏi về nguồn thải).

**Q2 — cách tính cụ thể (chốt 2026-11-28, trước khi tính bất kỳ giá trị PM2.5 nào theo nhóm thời tiết).**

*Đã thấy khi quyết định:* kết quả Q1 (PM2.5 theo mùa, tháng, thứ, giờ), kiểm ngày cả mạng mất dữ liệu (gồm việc gió yếu hơn vào những ngày đó), và **số ngày** trong từng nhóm thời tiết (chỉ dùng cờ "ngày có giá trị"). *Chưa tính:* PM2.5 theo gió, mưa, lớp biên hay hướng gió.

- **Đơn vị:** một ngày của thành phố. PM2.5 như Q1 (trung vị các trạm theo trung bình ngày hợp lệ; mạng Hà Nội cần ≥ 3 trạm), `qc != invalid`, giai đoạn chính. Thời tiết là của ô ERA5 gần trung tâm Hà Nội, dùng chung cho cả hai nguồn; ngưỡng nhóm theo mục 2.3 (`reports/weather_groups.csv`). Mạng Hà Nội là kết quả chính, trạm Đại sứ quán để lặp lại.
- **Kiểm định chính (gió và lớp biên):** trong mỗi mùa s, ngày **xấu** = gió ≤ trung vị **và** lớp biên ≤ trung vị; ngày **tốt** = cả hai trên trung vị; ngày chỉ có một điều kiện xấu không vào phép so. r_s = ln(trung vị PM2.5 ngày xấu / trung vị ngày tốt). Kết quả gộp R = exp(trung bình của r_s, mỗi mùa trọng số bằng nhau) − 1, tính bằng %. **Bác bỏ giả thuyết** nếu CI 95 % của R chứa 0 hoặc R ≤ 0. Số liệu từng mùa (hai trung vị, chênh lệch µg/m³ và %, CI) chỉ mô tả.
- **Mức tối thiểu:** một mùa chỉ vào phép gộp khi mỗi nhóm có ≥ 10 ngày thuộc ≥ 4 tuần lịch khác nhau. Kiểm định chính cần đủ 4 mùa, nếu thiếu thì dừng. Với sensitivity, gộp các mùa đạt mức này và ghi rõ gồm mùa nào.
- **Kết quả phụ (mưa):** cùng công thức, nhóm xấu = ngày khô (mưa < 1 mm), nhóm tốt = ngày mưa ≥ 1 mm. Phần "không mưa" của giả thuyết được coi là **không được ủng hộ** nếu CI chứa 0 hoặc R ≤ 0. Đây là kết quả phụ, không đổi phán quyết của kiểm định chính. Hai khoảng không được hiệu chỉnh multiple comparisons.
- **CI:** block bootstrap vòng, khối 7 ngày lịch, 2.000 lần, seed cố định; lấy lại riêng trong từng đoạn lịch liền nhau của mùa (mùa đông gồm hai đoạn). Lần lặp không có ngày nào ở một nhóm thì không có tỷ lệ: bỏ lần đó và báo số lần bị bỏ; quá 1 % số lần lặp thì dừng (✏️ bổ sung 2026-11-28 sau khi lần chạy đầu dừng vì lỗi này, trước khi có bất kỳ ước lượng nào được in hay ghi ra).
- **Sensitivity** (cho cả kiểm định chính và kết quả phụ): tầng core; `qc == ok`; bỏ ngày `wind_steadiness` < 0,5. Riêng kết quả phụ: ngưỡng mưa 0,1 mm. Riêng gió và lớp biên: tercile (xấu = cả hai ở nhóm 1, tốt = cả hai ở nhóm 3). Kết luận "không đổi chiều" (mục 1.6) khi mọi phương án cho R cùng dấu; số phương án có CI chứa 0 được ghi riêng.
- **Đủ ba điều kiện** (xấu = gió thấp, không mưa, lớp biên thấp; tốt = ngược cả ba; 2 nhóm và 3 nhóm): luôn báo số ngày; chỉ tính trung vị ở mùa mà cả hai nhóm đạt mức tối thiểu. Mô tả, không gộp, không kiểm định.
- **Bảng tổ hợp** mùa × gió (2) × mưa × lớp biên (2): số ngày và trung vị; ô dưới 5 ngày không ghi trung vị. Chỉ mô tả.
- **Phương sai giải thích thêm:** y = ln(PM2.5 ngày). Mốc so sánh: trung bình y của mùa. Mô hình: trung bình y của tổ hợp mùa × gió (2) × mưa × lớp biên (2). Đo bằng cách **giấu từng tuần lịch** (thứ Hai–Chủ nhật): cả hai trung bình tính từ các tuần còn lại; tổ hợp không còn ngày nào thì dùng trung bình mùa. R²_cv = 1 − Σ(y − dự đoán của mô hình)² / Σ(y − dự đoán của mốc)². Có thể âm. CI: giữ nguyên các dự đoán, block bootstrap trên sai số bình phương như trên; CI này không gồm độ bất định của việc ước lượng các trung bình. Báo kèm R² đo trên chính dữ liệu và phần mà riêng mùa giải thích (đo trên chính dữ liệu); số từng mùa chỉ mô tả. Sensitivity: tercile gió và lớp biên; thêm hướng gió 4 góc; tầng core; `qc == ok`; mưa 0,1 mm; bỏ ngày gió đổi hướng nhiều.
- **Pollution rose** (mô tả): theo mùa và 8 hướng gió: số ngày, trung vị PM2.5, và số ngày trong từng bậc nồng độ theo mốc WHO 24 giờ; hướng dưới 5 ngày không ghi trung vị. Kèm bảng 4 góc phần tư.

✏️ **Q2 đã đổi so với bản đăng ký ban đầu (2026-11-28):** (1) đơn vị từ giờ sang ngày, vì nhóm thời tiết ở mục 2.3 định nghĩa theo ngày; (2) "nhóm xấu nhất và tốt nhất" dùng **2 nhóm gió × 2 nhóm lớp biên**, mưa so riêng, trong khi mục 2.3 đặt tercile làm cách chia chính. Lý do: đòi đủ ba điều kiện thì mùa đông không có ngày "tốt", còn mùa xuân và mùa hè có một nhóm chỉ 1 ngày; dùng tercile cho gió và lớp biên thì mùa đông chỉ có 6 ngày "tốt". Quyết định chỉ dựa trên số ngày (`reports/q2/group_counts.csv`). Hệ quả: nhóm xấu và tốt của kiểm định chính gồm cả ngày mưa và ngày khô, nên kiểm định này **không** kiểm nguyên vẹn giả thuyết ba điều kiện.

**Q6 — cách tính cụ thể (chốt 2026-11-29, trước khi đếm ngày vượt ngưỡng).**

*Đã thấy khi quyết định:* kết quả Q1, gồm trung vị PM2.5 theo tháng và calendar heatmap **tô màu theo các mốc WHO 24 giờ**; vì vậy mức vượt ngưỡng đại khái đã được nhìn thấy trên hình. *Chưa tính:* bất kỳ tỷ lệ hay số ngày vượt ngưỡng nào.

- **Ngày vượt ngưỡng:** giá trị ngày > ngưỡng 24 giờ (mục 3.2), so bằng dấu `>` trên giá trị chưa làm tròn. Ngưỡng lấy từ `data/external/thresholds.csv`: WHO 2021 AQG 15 và IT-4…IT-1 (25 / 37,5 / 50 / 75); QCVN 05:2023 theo ngày hiệu lực (50 đến hết 2025, 45 từ 01/01/2026).
- **Đơn vị cho kết luận:** một ngày của thành phố, như Q1 (trung vị các trạm theo trung bình ngày hợp lệ; mạng Hà Nội cần ≥ 3 trạm), `qc != invalid`, giai đoạn chính. Mạng Hà Nội là kết quả chính; trạm Đại sứ quán để lặp lại. **Cách đọc:** ngày của thành phố vượt ngưỡng nghĩa là trung vị các trạm vượt, tức khoảng một nửa số trạm trở lên vượt.
- **"Đa số ngày vượt AQG":** p = số ngày vượt / số ngày có giá trị. Bác bỏ nếu p < 50 % (tiêu chí mục 1.5). Báo kèm CI 95 %.
- **"Vượt nhiều nhất trong mùa đông"** (tiêu chí bổ sung, trước đây chưa có): mùa theo mục 3.2 (đông 12–2). Với từng mùa còn lại, tính p(đông) − p(mùa đó) ở ngưỡng AQG. **Bác bỏ** nếu ít nhất một trong ba chênh lệch có CI 95 % chứa 0 hoặc ≤ 0. Cùng phép so ở ngưỡng 50 µg/m³ (vừa là WHO IT-2, vừa là QCVN trong giai đoạn chính) được báo cáo như **kết quả phụ**, không đổi phán quyết. Ba chênh lệch không hiệu chỉnh multiple comparisons.
- **CI:** block bootstrap vòng, khối 7 ngày lịch, 2.000 lần, seed cố định. Tỷ lệ cả năm: lấy lại trên cả lịch của giai đoạn chính. Chênh lệch giữa mùa: lấy lại riêng trong từng đoạn lịch liền nhau của mỗi mùa. Ngày thiếu giữ chỗ trong khối.
- **Sensitivity:** tầng core; `qc == ok`.
- **Mô tả kèm theo (không kiểm định):** tỷ lệ và số ngày vượt mọi ngưỡng, theo mùa và theo tháng; số ngày có giá trị và số ngày trống theo mùa. **Theo trạm** (method ở bảng trên): trạm-ngày hợp lệ, tỷ lệ vượt từng ngưỡng, cho trạm có ≥ 60 ngày hợp lệ trong giai đoạn chính. **Theo từng mùa đông của khung mở rộng** (12–2 của 2022–23 … 2025–26): số ngày có giá trị, tỷ lệ vượt AQG, 50 và ngưỡng QCVN đang hiệu lực, số trạm mạng (trung vị theo ngày); sensitivity đếm cả khung theo ngưỡng QCVN 45. Không kết luận xu hướng (mục 1.4).

✏️ **Q6 so với bản đăng ký ban đầu:** đơn vị của phép kiểm đổi từ trạm-ngày (bảng trên) sang ngày của thành phố, để thống nhất với Q1 và vì các trạm cùng ngày không độc lập; bảng theo trạm giữ lại để mô tả. Tiêu chí cho "mùa đông vượt nhiều nhất" là mới.

**Tết nhiều năm ở trạm Đại sứ quán ("Q4M") — cách tính (ghi 2026-12-01, trước khi xem PM2.5 của 2016–2020).**

⚠️ Đây là phân tích **mới, làm sau Q4**. Nó **không** thay phán quyết nào của Q4.

*Đã thấy khi quyết định:* mọi kết quả Q1–Q6, gồm calendar của khung nghiên cứu (có giá trị ngày quanh Tết 2023, 2024, 2025, 2026) và Q4 (Tết 2025 ở Đại sứ quán: +22,4 % sau ghép, so thô −18,6 %); **số** ngày hợp lệ quanh từng Tết (`reports/history/tet_coverage.csv`). *Chưa xem:* giá trị PM2.5 của 31/12/2015 – 30/10/2022 theo bất kỳ cách tổng hợp nào.

- **Giả thuyết:** ở trạm Đại sứ quán, trung bình qua nhiều năm, PM2.5 trong kỳ Tết thấp hơn ngày thường cùng nhóm thời tiết và mức cháy. **Bác bỏ** nếu CI 95 % của hiệu ứng gộp chứa 0 hoặc hiệu ứng ≥ 0.
- **Kỳ Tết:** cùng một khoảng cho mọi năm, từ mùng 1 trừ 4 đến cộng 4 ngày (đúng độ dài đã dùng cho 2025), bỏ ngày mùng 1. Không dùng lịch nghỉ chính thức từng năm.
- **Chọn năm (chỉ theo số ngày):** ≥ 6/8 ngày Tết hợp lệ và ≥ 14 ngày đối chứng hợp lệ ở **mỗi phía**. Đạt: **2017, 2019, 2020, 2024, 2025**. Mức 14 được đặt **sau** khi đã thấy bảng đếm, và 2025 chỉ vừa đạt (14 ngày phía trước).
- **Đối chứng và ghép:** như Q4 phương án chính: ±42 ngày, bỏ 7 ngày trước kỳ Tết và Tết dương lịch; cùng khóa `wind_m2, rain_1mm, blh_m2, fire_m2`; ≥ 3 ngày đối chứng. Ngưỡng nhóm thời tiết và mức cháy **giữ nguyên** số của giai đoạn chính, không tính lại cho năm cũ.
- **Hiệu ứng:** mỗi năm tính như Q4 (thang log); hiệu ứng gộp = trung bình các năm, **mỗi năm trọng số bằng nhau**; báo `exp − 1` (%) và từng năm (chỉ mô tả).
- **CI:** placebo theo thời gian. Với mỗi năm, lấy mọi chuỗi 9 ngày bắt đầu từ 1/10 năm trước đến 30/4, không chạm ngày đặc biệt, ghép được ≥ 50 % số ngày của kỳ Tết năm đó; tính cùng phép tính. Rút ngẫu nhiên một placebo cho mỗi năm rồi lấy trung bình, 10.000 lần, seed cố định. CI = [ước lượng − phân vị 97,5, ước lượng − phân vị 2,5]. Giả định: sai số giữa các năm độc lập. Năm có dưới 30 placebo thì dừng và báo.
- **Độ chính xác, tính trước:** in phân bố placebo gộp (không dùng ngày Tết) và ghi mức giảm nhỏ nhất làm CI nằm hẳn dưới 0 vào nhật ký **trước** khi tính ngày Tết. **Chạy tiếp dù con số này lớn hay nhỏ**.
- **Sensitivity:** (a) chỉ 2017, 2019, 2020 (những năm **chưa từng xem**); (b) bỏ 2020 (Covid); (c) bỏ 2025; (d) thêm các năm một phần có ≥ 6/8 ngày Tết và ≥ 7 ngày mỗi phía (2018, 2023); (e) cửa sổ ±21 ngày; (f) không dùng khóa cháy; (g) `qc == ok`; (h) bỏ ngày gió đổi hướng nhiều.
- **Kết quả phụ:** so thô trừ sau ghép (như Q4(b)), gộp cùng cách.
- **Nếu chưa tải được điểm cháy:** chờ; **không** đổi (f) thành phương án chính.

**So hai phương pháp trên đợt không có sự kiện ("MC") — cách tính (ghi 2026-12-02, trước khi tính).**

⚠️ Phân tích **làm sau** Q4, Q4M và deweathering; không đổi phán quyết nào. *Đã thấy:* mọi kết quả, gồm Tết ở trạm Đại sứ quán theo ghép (+4,4 %, từng năm trong `reports/q4m/years.csv`) và theo phần dư deweathering (−10,4 %, `reports/deweathering/tet_residuals.csv`). *Chưa tính:* sai số của hai phương pháp trên cùng các đợt placebo.

- **Vì sao không cấy tác động:** cả hai phương pháp đều không dùng PM2.5 của chính đợt đang tính (ghép so với ngày đối chứng ngoài đợt; deweathering dự đoán năm đó bằng mô hình không học năm đó và chỉ dùng biến thời tiết). Cấy một mức thay đổi δ vào đợt làm cả hai ước lượng dịch đúng ln(1 + δ). Vì vậy chỉ **kiểm tra** điều này trên dữ liệu thật (δ = −20 %, mọi đợt; sai lệch lớn nhất phải dưới 1e−9), còn câu hỏi thật là sai số của hai phương pháp khi **không** có tác động.
- **Đợt:** mọi đợt placebo của phương án chính Q4M (5 năm 2017, 2019, 2020, 2024, 2025; khóa ghép chính; ±42 ngày; cùng quy tắc giữ đợt). Mỗi đợt: **m** = ước lượng ghép (thang log); **w** = trung bình phần dư M2 của deweathering (ngoài mẫu) trên **đúng các ngày ghép được** của đợt đó. Kỳ Tết thật tính cùng cách (w trên các ngày Tết ghép được, nên có thể khác −10,4 % của báo cáo deweathering).
- **Đợt cùng thời điểm Tết:** tâm đợt cách mùng 1 của năm đó ≤ 21 ngày. Năm nào có dưới 5 đợt như vậy thì dùng mọi đợt của năm đó và ghi lại.
- **Sai số của từng phương pháp** (sự thật = 0 trên đợt placebo): trung bình (độ lệch), độ lệch chuẩn, RMSE; trên mọi đợt và trên đợt cùng thời điểm Tết; tương quan giữa m và w. Phương pháp có RMSE thấp hơn trên đợt cùng thời điểm Tết được ghi là "chính xác hơn ở thời điểm này" (mô tả).
- **Khoảng cách giữa hai phương pháp:** g = m − w. Ở Tết: G = trung bình qua 5 năm của g. Phân bố đối chiếu: mỗi năm rút ngẫu nhiên một đợt cùng thời điểm Tết, lấy trung bình g qua 5 năm, 10.000 lần, seed cố định. **Cách đọc (chốt trước):** tỷ lệ số rút ≥ G nằm trong [2,5 %, 97,5 %] → "khoảng cách ở Tết là mức thường gặp của hai phương pháp ở thời điểm này trong năm, không phải dấu hiệu riêng của Tết"; ngoài khoảng đó → "khoảng cách ở Tết lớn bất thường, có thể do một phương pháp phản ứng khác với Tết". Các đợt chồng nhau nên đây là mô tả, không phải kiểm định đã hiệu chỉnh.
- **Lưu:** `reports/method_check.md`, `reports/method_check/{windows,summary,injection}.csv`. Lệnh `aqp analysis method-check`.

**Đốt sinh khối bản gọn ("Q3") — cách tính (ghi 2026-12-02, trước khi tính bất kỳ tương quan hay so sánh nào giữa điểm cháy và PM2.5).**

*Đã thấy khi quyết định:* mọi kết quả Q1, Q2, Q4, Q4M, Q6, DW, DW-E, MC; trong đó có số điểm cháy đầu gió của các ngày sự kiện (bảng balance của Q4) và permutation importance của `log_fires` trong deweathering (khoảng 0,005 R², gần bằng 0); trung bình số điểm cháy theo vùng × tháng × năm và số giờ có PM2.5 theo nguồn × năm (chỉ đếm để chọn mùa, chưa đặt cạnh PM2.5). *Chưa tính:* bất kỳ tương quan, so sánh hay hồi quy nào giữa PM2.5 và số điểm cháy theo giờ.

- **Chuỗi:** y = ln giá trị PM2.5 giờ của thành phố (quy tắc Y1 của Q1: trung vị các trạm mạng Hà Nội, `qc != invalid`, ≥ 3 trạm; Đại sứ quán tính riêng để lặp lại); giờ có giá trị thành phố ≤ 0 bị bỏ vì ln không xác định (9 giờ `ok` bằng 0 ở Đại sứ quán, vài giờ ở mạng trước khi lấy trung vị). x = ln(1 + `fires_<vùng>_up_24h`): số điểm cháy VIIRS phía đầu gió trong 24 giờ kết thúc ở giờ đó; bỏ giờ `fire_missing`. Lịch theo giờ địa phương.
- **Vùng × mùa, kiểm định chính (giai đoạn chính):** miền núi phía Bắc 1/2–30/4/2024; đồng bằng sông Hồng 1/10–31/12/2024. **Phân tích phụ** (với giới hạn đã ghi ở mục 1.5): đồng bằng 1–30/6/2024.
- **Khử mùa và chu kỳ ngày:** trong mỗi mùa-năm, y trừ trung bình của cùng tháng lịch × giờ trong ngày; x trừ trung bình của cùng tháng lịch. Lý do: trong tháng 2–4, số điểm cháy tăng dần trong khi PM2.5 chuyển từ mức mùa đông sang mùa xuân. Xáo khối không giữ xu hướng chung này, nên nếu không khử sẽ ra tương quan giả.
- **Thống kê:** r(L) = tương quan Pearson giữa x(t − L) và y(t), L = 0, 1, …, 72 giờ, trên các giờ có cả hai giá trị và có t − L cùng mùa-năm. r_max = max r(L); L* = độ trễ đạt max. Vì x đã cộng dồn 24 giờ, L = 72 bao được điểm cháy phát hiện tới 95 giờ trước.
- **Null (chuỗi xáo khối):** chia trục giờ của mỗi mùa-năm thành các khối 168 giờ liên tiếp (7 ngày lịch, như mục 2.2; khối cuối có thể ngắn hơn), hoán vị ngẫu nhiên thứ tự các khối của x (y giữ nguyên; giờ thiếu vẫn giữ chỗ), rồi tính lại max_L r(L). Lặp 2.000 lần, seed cố định. Ngưỡng = phân vị 95 % của max_L r(L) dưới null: một phía, đã tính đến việc xét 73 độ trễ. p hoán vị = (1 + số lần null ≥ r_max) / 2.001.
- **Phán quyết (quy tắc bác bỏ ở mục 1.5):** `supported` nếu r_max > ngưỡng; ngược lại `not supported`. Giả thuyết một phía nên không gán `contradicted`.
- **Hướng gió (bản gọn của "so ngày gió từ vùng cháy với ngày gió hướng khác"):** tính y hệt với x_khác = ln(1 + `fires_<vùng>_24h` − `fires_<vùng>_up_24h`), tức điểm cháy cùng vùng nhưng **không** ở phía đầu gió. Đây là negative control: cùng chịu mùa khô và thời tiết khô như x, nhưng gió không đưa khói về Hà Nội. Cách đọc (mô tả, không phải kiểm định mới, không vào BH): chỉ x vượt ngưỡng → khớp với vận chuyển khói; cả hai vượt → không tách được tín hiệu cháy khỏi mùa hoặc thời tiết chung; chỉ x_khác vượt, hoặc không chuỗi nào vượt → không có bằng chứng vận chuyển.
- **Sensitivity (tiêu chí 1.6.2):** tầng core; `qc == ok`; `fires_r300_up_24h` (trong 300 km) thay cho số của vùng; mọi mùa-năm trong cửa sổ nghiên cứu có ≥ 30 ngày có giá trị (khử và xáo trong từng mùa-năm, tương quan tính gộp). Ước lượng để so dấu = r(L*) với L* của phương án chính; khoảng = [r − q97,5, r − q2,5] của r(L*) dưới cùng null xáo khối (giống CI placebo của Q4). Cách chia nhóm thời tiết không áp dụng cho Q3. Góc đầu gió 45° cố định trong bảng feature nên không có phương án (ghi vào giới hạn).
- **Bảng mọi kiểm định:** 6 dòng (2 vùng chính × 2 nguồn, cộng tháng 6 × 2 nguồn); mạng Hà Nội ở mùa chính là `primary`, tháng 6 là `secondary`, Đại sứ quán là `replication`. p là p hoán vị, không xấp xỉ từ CI. Họ BH tăng từ 34 lên 40 dòng, nên q của mọi dòng được tính lại.
- **Giới hạn ghi sẵn:** tương quan không phải nhân quả; mỗi vùng chỉ có một mùa trong giai đoạn chính (khoảng 13 khối 7 ngày), nên lực kiểm định thấp; "đầu gió" dùng gió của một ô ERA5 ở trung tâm tại giờ phát hiện, không phải quỹ đạo khối khí; VIIRS quét khoảng 2 lần mỗi ngày, nên x là chuỗi bậc thang; đám cháy nhỏ hoặc dưới mây bị đếm thiếu.

**Kiểm chỗ trống theo từng trạm — cách tính cụ thể (chốt 2026-11-30, trước khi so PM2.5 theo việc trạm có hay thiếu dữ liệu).**

*Đã thấy khi quyết định:* kết quả Q1 (gồm kiểm ngày **cả mạng** mất dữ liệu, quy tắc E3), Q2, Q4, Q6; bảng data capture; **số** trạm-ngày có và thiếu (chỉ dùng cờ "ngày có giá trị": 24 trạm, 105 ô trạm-tháng, 1.153 trạm-ngày thiếu dùng được). *Chưa tính:* PM2.5 của các trạm khác theo việc một trạm có hay thiếu dữ liệu.

- **Câu hỏi:** những ngày một trạm thiếu dữ liệu, mức PM2.5 chung của các trạm **khác** có khác những ngày trạm đó có dữ liệu, trong cùng tháng, hay không. Đây là kiểm tra dữ liệu, không phải một trong Q1–Q7.
- **Dữ liệu:** `daily.parquet`, PM2.5, mạng Hà Nội, giai đoạn chính. "Có" = trạm có trung bình ngày hợp lệ (`qc != invalid`); "thiếu" = không có. Phương án chính chỉ tính từ ngày hợp lệ đầu tiên đến ngày hợp lệ cuối cùng của trạm trong giai đoạn chính (không coi lúc trạm chưa lắp hoặc đã ngừng là chỗ trống).
- **Mức chung của các trạm khác:** với từng trạm A, bỏ A rồi khớp ln(PM2.5 ngày) = hiệu ứng trạm + hiệu ứng ngày (least squares) trên các trạm còn lại. r(ngày) = hiệu ứng ngày; ngày có dưới 3 trạm khác thì không có r. Cách này để việc nhóm trạm thay đổi giữa các ngày không tự tạo ra chênh lệch.
- **Thống kê:** ô trạm-tháng được dùng khi có ≥ 3 ngày thiếu và ≥ 3 ngày có (đều có r). δ của ô = trung bình r ngày thiếu − trung bình r ngày có. Δ = trung bình các δ, trọng số là số ngày thiếu của ô. Báo `exp(Δ) − 1` (%): dương = ngày thiếu thì các trạm khác bẩn hơn.
- **CI:** block bootstrap vòng trên lịch của giai đoạn chính, khối 7 ngày, 2.000 lần, seed cố định; mọi trạm được lấy lại cùng một bộ ngày. Hiệu ứng ngày không khớp lại trong mỗi lần lặp.
- **Độ chính xác, tính trước:** dịch vòng toàn bộ mẫu thiếu/có đi k ngày (mọi k từ 30 đến 336, cùng k cho mọi trạm; trong phương án này khoảng hoạt động dịch theo mẫu) rồi tính lại Δ. Phân bố này cho biết Δ dao động bao nhiêu khi chỗ trống không gắn với đúng ngày của nó. Chạy và ghi con số này **trước** khi chạy Δ thật.
- **Cách đọc (chốt trước):** biên đáng kể là ±10 % (phán đoán, không phải chuẩn). (1) CI không chứa 0 → "có dấu hiệu chỗ trống không ngẫu nhiên"; (2) CI chứa 0 và nằm trọn trong ±10 % → "không thấy dấu hiệu, và lệch quá 10 % khó phù hợp với dữ liệu"; (3) CI chứa 0 và vượt ra ngoài ±10 % → "không kết luận được". Cả ba trường hợp đều không đổi phán quyết của Q1–Q6; nếu rơi vào (1) thì xét tiếp ảnh hưởng lên Q6.
- **Sensitivity:** (a) mức chung lấy bằng ln PM2.5 của trạm Đại sứ quán (nguồn độc lập, không khớp mô hình); (b) tính cả giai đoạn chính thay vì chỉ khoảng hoạt động của trạm; (c) trạm A chỉ lấy trong tầng core; (d) `qc == ok`.
- **Mô tả kèm theo (không kiểm định):** δ theo từng trạm; Δ riêng cho chỗ trống ngắn (chuỗi thiếu ≤ 2 ngày liền) và dài (≥ 7 ngày).
- **Không kiểm được:** (i) chỗ trống gắn với ô nhiễm **riêng tại trạm A** mà các trạm khác không thấy; (ii) ngày cả mạng mất dữ liệu (đã xét riêng ở E3); (iii) giờ thiếu bên trong một ngày hợp lệ.

**Deweathering bản gọn ("DW") — cách tính (ghi 2026-12-01, trước khi khớp bất kỳ mô hình nào).**

*Đã thấy khi quyết định:* mọi kết quả Q1–Q6, Q4M, kiểm chỗ trống; ví dụ ngày 30/11/2026 (IQAir, ngoài dữ liệu dự án). *Chưa tính:* bất kỳ mô hình nào dự đoán PM2.5 từ thời tiết trên chuỗi dưới đây.

- **Câu hỏi:** (D1) thời tiết liên tục, lịch theo mùa và điểm cháy dự đoán ln PM2.5 ngày ở trạm Đại sứ quán tốt hơn trung bình theo tháng trong năm bao nhiêu; (D2) thêm biến **tích tụ** (thời tiết 1–3 ngày trước, số ngày từ trận mưa gần nhất) và **gần đúng cho nghịch nhiệt** (lớp biên ban đêm 0–6 giờ, biên độ nhiệt ngày) có giúp dự đoán tốt hơn không.
- **Dữ liệu:** trạm Đại sứ quán, ngày hợp lệ (`qc != invalid`, ≥ 18 giờ), 2016-01-01 – 2025-04-09: `data/extension/` cho trước 11/2022, khung nghiên cứu cho sau. Một trạm, nên kết quả nói về trạm này. **Bỏ khỏi tập học và tập đánh giá:** kỳ Tết (mùng 1 ± 4 ngày), 7 ngày trước đó, 1/1, mọi đợt trong `events.csv`, ngày làm bù; ngày mất tín hiệu vệ tinh chỉ để trống biến cháy.
- **Biến (không có biến sự kiện, thứ trong tuần hay PM2.5 ngày trước):** M1 = gió (tốc độ, hai thành phần vector), mưa, lớp biên 9–17 giờ, nhiệt độ, độ ẩm, áp suất trung bình ngày, `log(1 + điểm cháy đầu gió)`, sin/cos ngày trong năm, năm (xu hướng). M2 = M1 + gió, mưa, lớp biên 9–17 giờ của 1, 2, 3 ngày trước; số ngày từ ngày mưa ≥ 1 mm gần nhất (tối đa 14); lớp biên trung bình 0–6 giờ; nhiệt độ cao nhất − thấp nhất trong ngày. Thời tiết là ô ERA5 của trạm (chung với thành phố).
- **Mô hình:** M0 = trung bình ln PM2.5 theo tháng trong năm của tập học. M1, M2 = `HistGradientBoostingRegressor` với tham số **cố định, không tinh chỉnh** (300 vòng, tốc độ học 0,05, tối đa 15 lá, ≥ 20 mẫu mỗi lá, L2 = 1, seed cố định). Thêm hồi quy tuyến tính (Ridge, α = 1, biến chuẩn hóa) với biến M2 làm đối chiếu.
- **Đánh giá:** để riêng **từng năm lịch** (leave-one-year-out): mỗi năm được dự đoán bởi mô hình học trên các năm khác. R²_cv = 1 − Σ(sai số mô hình)² / Σ(sai số M0)², cộng trên mọi ngày rồi mới chia. CI 95 %: block bootstrap vòng theo ngày lịch, khối 7 ngày, 2.000 lần, seed cố định, trên sai số bình phương đã có (không học lại); không gồm độ bất định của việc học mô hình.
- **Tiêu chí:** (D1) **ủng hộ** nếu CI của R²_cv(M1) nằm trên 0. (D2) **ủng hộ** nếu CI của ΔR² = R²_cv(M2) − R²_cv(M1) nằm trên 0; ngược lại "không thấy cải thiện". Hai khoảng không hiệu chỉnh multiple comparisons.
- **Mô tả kèm theo (không kiểm định):** ΔR² khi bỏ riêng nhóm tích tụ, riêng nhóm gần đúng cho nghịch nhiệt khỏi M2; R²_cv theo mùa; permutation importance trên phần dự đoán của từng năm.
- **Phân tích thăm dò, làm sau Q4 và Q4M (không có phán quyết):** với mô hình M2 học **không có** năm đó và không có ngày đặc biệt, phần dư (ln thực đo − ln dự đoán) của các ngày Tết 2017, 2019, 2020, 2024, 2025 (bỏ mùng 1), so với phân bố phần dư trung bình của mọi đợt 9 ngày thường trong cùng năm. Báo phần dư từng năm, trung bình 5 năm và vị trí của nó trong phân bố đợt thường.
- **Bẫy đã biết:** phần dư không phải "phần do con người"; feature importance không phải nhân quả; một trạm.
- **Lưu:** mô hình và tham số của lần học trên mọi năm ở `models/deweathering/<ngày>/`, dự đoán ngoài mẫu ở `data/processed/deweathered.parquet` (cột `model_version`), như mục 2.4.

**Deweathering — đánh giá bổ sung ("DW-E") — cách tính (ghi 2026-12-02, trước khi tính bất kỳ con số nào dưới đây).**

*Đã thấy khi quyết định:* mọi kết quả của DW (R²_cv của M1, M2, hai mô hình bỏ nhóm và Ridge; theo mùa; permutation importance; phần dư Tết), mọi kết quả Q1–Q6, Q4M, `reports/all_tests.md`; thời gian học một mô hình boosting (khoảng 3 giây với một luồng). *Chưa tính:* mô hình nào có tinh chỉnh tham số; CI cho chênh lệch giữa M2 và Ridge; sai số theo µg/m³; sai số theo mức PM2.5 và theo năm; những ngày sai nhiều nhất.

- **Mục đích:** bổ sung phần đánh giá mô hình còn thiếu ở DW: tinh chỉnh tham số mà không dùng năm kiểm tra để chọn, so sánh hai mô hình có CI, sai số đọc được theo µg/m³, phân tích sai số. Làm **sau** khi đã thấy kết quả DW, nên **không đổi phán quyết D1, D2** (vẫn trên mô hình tham số cố định). Đây không phải kiểm định đã đăng ký và không đưa vào `all_tests`; mọi kết quả là mô tả, hoặc đọc theo đúng quy tắc ghi dưới đây.
- **Dữ liệu, biến M2, ngày được chấm, mốc M0, cách để riêng từng năm:** như DW.
- **(E1) Sai số đọc được.** Trên các dự đoán ngoài mẫu của M0, M1, M2, Ridge và hai mô hình tinh chỉnh ở E3: RMSE trên thang ln; MAE và trung vị sai số tuyệt đối theo µg/m³, với dự đoán là exp(ln dự đoán) (gần trung vị dự đoán; không hiệu chỉnh sai lệch khi đổi thang); sai lệch trung bình = trung bình (ln thực đo − ln dự đoán). CI 95 % của MAE: block bootstrap như DW.
- **(E2) So sánh mô hình.** ΔR² = R²_cv(M2) − R²_cv(Ridge) (cùng biến M2). CI 95 %: block bootstrap vòng 7 ngày, 2.000 lần, seed cố định, lấy lại **cùng một bộ ngày** cho cả hai mô hình, trên sai số bình phương đã có. Cách đọc: CI nằm trên 0 → "boosting dự đoán tốt hơn tuyến tính"; nằm dưới 0 → "tuyến tính tốt hơn"; chứa 0 → "không phân biệt được". Cùng cách cho cặp đã tinh chỉnh ở E3.
- **(E3) Tinh chỉnh bằng nested CV.** Vòng ngoài: để riêng từng năm như DW. Vòng trong, chỉ trên các năm học của vòng ngoài: lại để riêng từng năm; chọn tổ hợp có tổng bình phương sai số của vòng trong nhỏ nhất (bằng nhau thì lấy tổ hợp đứng trước), học lại trên mọi năm học rồi dự đoán năm để riêng. Lưới boosting (biến M2), theo thứ tự: tốc độ học {0,025; 0,05; 0,1} × số lá tối đa {7; 15; 31}; giữ 300 vòng, ≥ 20 mẫu mỗi lá, L2 = 1 và seed như DW (9 tổ hợp, gồm cấu hình của DW). Ridge: α ∈ {0,01; 0,1; 1; 10; 100; 1.000}. Báo R²_cv (CI như DW), ΔR² so với mô hình cố định cùng loại (CI theo cặp như E2; mô tả) và tổ hợp được chọn ở từng năm.
- **(E4) Phân tích sai số của M2 (mô tả).** Phần dư ngoài mẫu theo 5 nhóm mức PM2.5 thực đo (ngũ phân vị trên ngày được chấm), theo mùa và theo năm (kèm R²_cv so với M0 và MAE); 10 ngày có |phần dư| lớn nhất, kèm thời tiết và điểm cháy của ngày đó; tự tương quan bậc 1 của phần dư trên các cặp ngày liền nhau đều được chấm.
- **(E5) Hình.** (a) R²_cv và CI của M1, Ridge, M2 và hai mô hình tinh chỉnh; (b) PM2.5 ngày thực đo, dự đoán của M2 và của M0 trong **mùa đông (12–2) có nhiều ngày được chấm nhất** (chọn chỉ theo số ngày).
- **Bẫy đã biết:** lưới được chọn sau khi đã thấy điểm của mô hình cố định; lưới nhỏ, nên chỉ thử một vùng hẹp quanh cấu hình của DW; vẫn một trạm.
- **Lưu:** `reports/deweathering_eval.md`, `reports/deweathering_eval/*.csv`, `reports/figures/deweathering_eval.png`.

### 2.2 Độ bất định và kiểm định

- **Block bootstrap**, khối 7 ngày, 2.000 lần lặp: dữ liệu theo giờ tự tương quan mạnh, nên bootstrap từng giờ sẽ cho CI quá hẹp.
- **Multiple comparisons:** khi kiểm định nhiều trạm hoặc nhiều sự kiện thì dùng Benjamini–Hochberg (FDR 5 %) và báo cáo cả số chưa hiệu chỉnh. ✏️ **Cài đặt (2026-12-02, sau khi mọi kết quả đã có):** một bảng chung `reports/all_tests.csv` (`aqp analysis all-tests`) gồm phương án chính của mọi kiểm định có phán quyết (Q1, Q2, Q4 (a)(b), Q4M, Q6, DW; cả hai nguồn). p là **xấp xỉ** suy từ CI 95 % như thể phân phối chuẩn, trên thang mà phân tích tính CI (log cho tỷ lệ %); BH trên mọi dòng và riêng trên các phán quyết chính. Phán quyết vẫn là của CI; hiệu chỉnh chỉ báo kiểm định nào không còn đứng được khi tính cả số lần kiểm định.
- **Nhãn kết luận (2026-12-02):** CI chứa 0 là **không đủ bằng chứng**, không phải bằng chứng giả thuyết sai. Mọi câu hỏi dùng chung `src/aqp/analysis/verdicts.py`: `supported` / `not supported` / `contradicted` cho tiêu chí theo CI; `consistent` / `inconsistent` cho tiêu chí chỉ theo điểm ước lượng (Q1 mùa, Q6 đa số ngày, Q4 (c)).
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

**Thêm sensitivity (chốt 2026-11-27, trước EDA):** với Q2 và Q4, chạy lại sau khi bỏ các ngày `wind_steadiness` < 0,5 (gió đổi hướng nhiều trong ngày).

⚠️ Cách chia ở bảng trên dùng cho Q2, trừ phép so "xấu và tốt" cùng phương sai giải thích được của Q2, vốn dùng 2 nhóm (mục 2.1). Riêng khóa ghép của Q4 dùng 2 nhóm và không có hướng gió (mục 1.5, điểm 7).

### 2.4 Phần ML được thiết kế sẵn

Không gắn vào phút chót. Pipeline có sẵn chỗ cho:
- **Feature table** `data/processed/features_hourly.parquet`: trạm × giờ, các cột thời tiết, cháy, lịch. Dùng chung với Q1, Q3, Q4. Bảng theo ngày `features_daily.parquet` dùng cho Q4, Q4M và deweathering (✏️ 2026-12-02: deweathering chạy theo ngày, xem mục "DW").
- **Model registry** `models/<tên>/<ngày>/`: model, tham số, điểm trên tập test (chia theo thời gian), commit hash.
- **Predictions** `data/processed/deweathered.parquet`: giá trị dự đoán và phần dư, có cột `model_version`.

---

## Phần 3 — Data requirements

### 3.1 Bảng biến

| Biến | Đơn vị gốc → đích | Nguồn | Độ phân giải | Câu hỏi | Trạng thái |
|---|---|---|---|---|---|
| `pm25`, `pm10` | µg/m³ → µg/m³ | OpenAQ | Trạm-giờ | Q1–Q7 | ✅ `hourly_qc.parquet` |
| `no2`, `co` | µg/m³ → µg/m³ | OpenAQ | Trạm-giờ | Q5, Q7 | ✅ QC Q1–Q4, Q9, Q10; chưa có phép so giữa trạm (data card 5.14) → Q5 tính trong từng trạm-tháng |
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
| ~~QC cho khí (NO₂, CO)~~ ✅ 2026-11-27 (giới hạn còn lại: data card 5.14) | Q5 |
| ~~QC FIRMS (ngày S-NPP = 0, MODIS > 0)~~ ✅ 2026-11-27 (39 ngày) | Q3 |
| ~~Định nghĩa "cùng mức điểm cháy" cho Q4~~ ✅ 2026-11-27 (mục 1.5, điểm 6–7) | Q4 |
| ~~Tính lại tỷ lệ hai nguồn và tương quan với CAMS~~ ✅ 2026-11-27 (data card 5.1, 5.9) | Data card 5.1, 5.9 |
| ~~Kiểm tra mốc giờ của OpenAQ~~ ✅ 2026-11-27: là cuối kỳ đo, đã sửa (data card 5.12) | Q1 |
| ~~Văn bản QCVN 05:2023 có Bảng 1~~ ✅ 2026-11-27 | Q6 (phần QCVN) |

---

## 4. Thứ tự ưu tiên

Nếu phải thu hẹp, bỏ theo thứ tự: Q7 → Q5 → Q3 (✏️ 2026-12-02: Q3 đã làm bản gọn, mục 2.1 "Q3"). **Luôn giữ Q1, Q2, Q4, Q6 và deweathering bản gọn** (✏️ đổi 2026-12-01: deweathering từ "bỏ đầu tiên" thành phần giữ lại, vì là phần ML duy nhất và kiểm được tích tụ, nghịch nhiệt mà Q2 không xét).
Nếu bỏ deweathering thì phần ML chuyển thành: feature table + một baseline deweathering đơn giản (hồi quy tuyến tính theo nhóm thời tiết).

**Đã áp dụng (ghi 2026-12-02): Q5 và Q7 không làm.**
- **Lý do:** Q5 và Q7 có ưu tiên "Nên có" (mục 1.5). Công sức dồn vào các câu bắt buộc (Q1, Q2, Q4, Q6), deweathering, Q3 bản gọn và các kiểm tra phương pháp (đợt placebo, so hai phương pháp, hiệu chỉnh kiểm định nhiều lần, tiêu chí 1.6.2), theo đúng thứ tự thu hẹp đã ghi ở trên.
- **Không phải vì thiếu dữ liệu** (đếm ngày 2026-12-02, giai đoạn chính, mạng Hà Nội, `qc != invalid`; chỉ đếm số giờ và số trạm, không tính quan hệ nào giữa các chất):
  - Q5: cả 28 trạm có PM2.5 đều có NO₂, CO, PM10 ở cùng trạm; 92.059 / 94.461 trạm-giờ PM2.5 (97 %) có NO₂ cùng giờ; 165 trạm-tháng (25 trạm) có ≥ 200 giờ đủ cả PM2.5 và NO₂, đủ cho cách tính tương quan trong từng trạm-tháng (data card 5.14).
  - Q7: 16 trạm nội thành, 12 trạm ngoại thành (`station_zone.csv`); 6.838 / 7.982 giờ (86 %, 341 ngày) có ≥ 2 trạm mỗi vùng; tháng ít nhất (8/2024) còn 6 trạm ngoại thành.
- **Quyết định không phụ thuộc kết quả:** chưa tính bất kỳ phép so nào của Q5, Q7. Không module phân tích nào đọc NO₂, CO hay `zone`, và không có file kết quả nào của hai câu này. Phần "chồng NO₂ lên chu kỳ ngày" của Q1 đã chuyển sang Q5 (mục 2.1) và cũng chưa tính.
- **Hệ quả cho câu hỏi chính (mục 1.3):** không có bằng chứng về giao thông qua chất chỉ thị (Q5), cũng không có chênh lệch không gian trong cùng thời tiết (Q7). Phần "hoạt động con người" chỉ dựa trên các kỳ nghỉ (Q4, Q4M) và ngày thường so với cuối tuần (Q1); phần "đốt sinh khối" dựa trên Q3 bản gọn.
- **Nếu làm tiếp:** giữ method đã ghi ở mục 1.5 và 2.1. Hai điểm phải xử lý trước: QC khí yếu hơn QC PM (data card 5.14), nên chỉ tương quan trong từng trạm-tháng; nhãn vùng lấy theo địa chỉ trạm, nên chênh lệch nội thành − ngoại thành có thể một phần do vị trí đặt từng trạm, không chỉ do vùng.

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
| 2026-11-27 | Q4: định nghĩa mức điểm cháy và **đổi khóa ghép chính** (gió 2 nhóm, mưa, lớp biên 2 nhóm, mức cháy; bỏ hướng gió); thiết kế cũ thành sensitivity (mục 1.5, điểm 6–7). Câu hỏi, giả thuyết và tiêu chí bác bỏ không đổi | Thiết kế cũ không đủ ngày đối chứng. Đã xem khi quyết định: số điểm cháy, thời tiết, lịch và cờ ngày hợp lệ (`pm25_hours`); **chưa xem giá trị PM2.5** quanh sự kiện |
| 2026-11-27 | QC khí trước khi phân tích Q5; Q5 phải tính tương quan trong từng trạm-tháng | Lỗi tìm thấy ở CO và NO₂; khí không so được giữa các trạm |
| 2026-11-27 | Tính lại tỷ lệ hai nguồn và tương quan CAMS trên bảng đã QC. Đây là số mô tả cho cả giai đoạn, có dùng giá trị PM2.5 nhưng không so sự kiện với đối chứng | Số cũ tính trước QC |
| 2026-11-27 | Sửa nhãn giờ: `utc` là đầu giờ đo; ngày giờ VN là 00:00–24:00. Thêm sensitivity `wind_steadiness` ≥ 0,5 cho Q2, Q4 | Đối chiếu API OpenAQ; chưa chạy phân tích nào trên dữ liệu cũ |
| 2026-11-27 | Ghi cách tính cụ thể của Q1 vào mục 2.1, sau đó chạy `aqp analysis q1` lần đầu. Không đổi cách tính sau khi thấy kết quả (chỉ sửa trục biểu đồ và thêm mục giới hạn vào báo cáo). Kết quả: `reports/q1_cycles.md` | Phần còn thiếu của đăng ký trước: đơn vị lấy trung vị, cách bootstrap, cách tìm đỉnh |
| 2026-11-28 | Sửa nhãn thời gian của trạm Đại sứ quán trước 13/6/2024 (data card 5.12) và chạy lại Q1 với **cùng cách tính**. Kiểm định của mạng Hà Nội không đổi; ngày thường − cuối tuần ở Đại sứ quán từ +3,7 thành +2,8, kết luận không đổi. Sensitivity `no_lag_stations` giữ nguyên (lý do ở data card 5.19, 5.20) | Lỗi dữ liệu, không phải đổi phương pháp |
| 2026-11-28 | Hoàn tất Q1 với phần bổ sung ở mục 2.1. Phần này được định nghĩa sau khi đã thấy hai kiểm định và các đường trung vị, không thêm kiểm định giả thuyết. Hai kiểm định đã đăng ký không đổi. Chồng NO₂ chuyển sang Q5 | Làm đủ method đã đăng ký và tiêu chí CI ở mục 1.6 |
| 2026-11-28 | Q2: ghi cách tính cụ thể vào mục 2.1 **trước khi** tính PM2.5 theo nhóm thời tiết. Đổi đơn vị từ giờ sang ngày; phép so chính dùng 2 nhóm gió × 2 nhóm lớp biên, mưa thành kết quả phụ; định công thức gộp mùa, mức tối thiểu và cách đo phương sai giải thích được. Giả thuyết giữ nguyên; tiêu chí "CI chứa 0" giữ nguyên, thêm điều kiện R ≤ 0 | Thiết kế ban đầu không đủ ngày. Đã xem: kết quả Q1, kiểm ngày trống, số ngày theo nhóm thời tiết; chưa xem PM2.5 theo thời tiết |
| 2026-11-28 | Q2: bổ sung cách xử lý lần lặp bootstrap thiếu hẳn một nhóm (bỏ, đếm, tối đa 1 %). Q1 giữ nguyên (gặp là dừng) | Lần chạy đầu dừng ở phép so mưa (mùa đông 16 ngày mưa trong 8 tuần). Khi quyết định chỉ thấy tên phép so, số ngày và thông báo lỗi |
| 2026-11-29 | Chạy `aqp analysis q2` với cách tính ở mục 2.1. Sau khi thấy kết quả chỉ **thêm cột mô tả** (tỷ lệ ngày mưa ở mỗi nhóm), sửa câu giới hạn về mưa trong báo cáo, rút gọn nhãn hình và đổi tên quy tắc thành K1–K7; `contrasts.csv` và `variance.csv` không đổi dòng nào sau các sửa này. Kết quả: `reports/q2_weather.md` | Người đọc cần thấy mưa phân bố không đều giữa hai nhóm của kiểm định chính |
| 2026-11-29 | Q6: ghi cách tính cụ thể vào mục 2.1 trước khi đếm: đơn vị là ngày của thành phố (bảng theo trạm để mô tả); thêm tiêu chí cho "mùa đông vượt nhiều nhất" (ba chênh lệch tỷ lệ ở ngưỡng AQG, ngưỡng 50 là kết quả phụ); CI block bootstrap | Mục 1.6 cần CI; tiêu chí mùa đông chưa có. Đã thấy: kết quả Q1, kể cả calendar heatmap tô màu theo mốc WHO; chưa tính tỷ lệ vượt ngưỡng nào |
| 2026-11-29 | Chạy `aqp analysis q6` với cách tính ở mục 2.1. Sau khi thấy kết quả chỉ thêm một câu giới hạn vào báo cáo (mùa đông của giai đoạn chính gồm 2/2024); không đổi phép tính nào. Kết quả: `reports/q6_exceedance.md` | Người đọc cần biết vì sao mùa đông ở ngưỡng AQG thấp hơn mùa xuân |
| 2026-11-29 | Q4: ghi cách tính cụ thể (mục 1.5, điểm 8) trước khi so ngày sự kiện với ngày đối chứng: hiệu ứng trên thang log, so thô trên cùng trạm-ngày, bỏ ngày Giao thừa ở phương án chính; **CI bằng placebo theo thời gian** thay cho block bootstrap (mục 2.2) cho Tết và lễ; tiêu chí (b) và mức cuối tuần cho (c); chi tiết hồi quy kiểm tra chéo | Mỗi sự kiện chỉ xảy ra một lần nên block bootstrap không áp được. Đã thấy: số ngày ghép được, kết quả Q1 (kể cả calendar heatmap có giá trị ngày của hai sự kiện), Q2, Q6; chưa so sự kiện với đối chứng |
| 2026-11-29 | Q4: lần chạy đầu có **lỗi code**: `tet_duong_lich_2025` bị coi là Tết âm lịch (loại 25–31/12/2024 khỏi ngày đối chứng như "7 ngày trước Tết"; tính 1/1/2025 là ngày Tết trong hồi quy). Phát hiện khi đối chiếu với phép tính độc lập, **sau khi** đã thấy kết quả lần đầu; sửa theo đúng định nghĩa ở điểm 8 (cùng quy ước với M3) rồi chạy lại cùng cách tính. Thay đổi: Tết ở mạng Hà Nội +7,3 % → +7,0 %, so thô −29,7 % → −33,0 %, hồi quy −18,0 % → −26,9 %; mọi phán quyết giữ nguyên | Lỗi cài đặt, không phải đổi phương pháp |
| 2026-11-29 | Chạy `aqp analysis q4`. Sau khi thấy kết quả chỉ thêm một câu giới hạn vào báo cáo (Tết nằm ở điểm chuyển mùa) và giới hạn 5.24 ở data card; không đổi phép tính nào. Kết quả: `reports/q4_holidays.md` | Người đọc cần biết vì sao hai cách ước lượng khác chiều |
| 2026-11-30 | Thêm phép kiểm chỗ trống theo từng trạm (mục 2.1), ghi cách tính và cách đọc **trước khi** tính | Mọi kết quả đã có đều ngầm giả định chỗ trống không làm lệch số; E3 mới kiểm ngày cả mạng mất dữ liệu |
| 2026-11-30 | Kiểm chỗ trống: đã chạy riêng phần độ chính xác, **trước** khi tính Δ thật. Dịch vòng 307 lần cho khoảng 2,5–97,5 % là −12,2 đến +17,1 % (phương án chính; các phương án khác tương tự), rộng hơn biên ±10 %. Vì vậy cách đọc (2) khó đạt được. **Giữ nguyên biên và cách đọc** | Biết trước giới hạn của phép kiểm; không chỉnh tiêu chí theo độ chính xác |
| 2026-11-30 | Chạy `aqp profile missingness`: Δ = −3,2 % (CI −11,2 đến +8,8) → "không kết luận được". **Sau** khi thấy kết quả chỉ thêm bảng độ phủ (625/2.105 trạm-ngày thiếu được dùng) và giới hạn 5.25; không đổi phép tính, biên hay cách đọc | Người đọc cần biết phép kiểm phủ được bao nhiêu chỗ trống |
| 2026-12-01 | Quyết định lấy thêm dữ liệu 2016 – 10/2022 cho trạm Đại sứ quán, để có nhiều kỳ Tết hơn. **Đã thấy khi quyết định:** kết quả Q1, Q2, Q4, Q6; số ngày **có file** theo năm và quanh từng Tết trong kho OpenAQ. **Chưa xem:** giá trị PM2.5 của 31/12/2015 – 30/10/2022. Mọi phân tích trên dữ liệu này là phân tích mới làm **sau** Q4, không thay phán quyết Q4, và phải ghi cách tính trước khi xem PM2.5 | Q4 chỉ có một kỳ Tết đủ dữ liệu |
| 2026-12-01 | Đếm ngày đủ giờ (≥ 18 giờ có giá trị trong khoảng hợp lý 0–1000, chưa qua bộ QC đầy đủ) của trạm Đại sứ quán quanh các Tết 2016–2023, **không** tổng hợp mức PM2.5. Cửa sổ ±6 tuần (77 ngày đối chứng có thể): 2017, 2019, 2020 đủ 74 ngày và 8/8 ngày Tết; 2016: 30 (chỉ phía sau), 5/8; 2018: 31, 6/8; 2022: 41, 4/8; 2023: 42, 7/8; 2021: 21, 0/8. Đếm theo "ngày có file" trước đó **đánh giá quá cao** 2018. Tải thời tiết xong (đủ giờ, gồm lớp biên); tải điểm cháy chưa được vì không kết nối được máy chủ FIRMS | Biết số kỳ Tết dùng được trước khi chốt cách tính |
| 2026-12-01 | QC dữ liệu cũ của Đại sứ quán (`aqp transform history-qc`) và đếm lại ngày hợp lệ sau QC; Tết 2024 cũng đủ dữ liệu (8/8, 70/77). Ghi cách tính Tết nhiều năm (mục 2.1, "Q4M") **trước khi** xem PM2.5 của 2016–2020 | Biết dữ liệu dùng được rồi mới chốt cách tính |
| 2026-12-01 | Ghép thời tiết cho ngày cũ (`aqp integrate history-features`) và đếm ngày Tết ghép được **chỉ theo khóa thời tiết** (cận trên, chưa có khóa cháy): 2017: 8/8, 2019: 8/8, 2020: 7/8, 2024: 8/8, 2025: 8/8. Không tổng hợp giá trị PM2.5. Không đổi cách tính Q4M | Kiểm khả thi bằng đúng bộ lọc của phân tích trước khi chạy |
| 2026-12-01 | Tải điểm cháy ngày cũ từ máy chủ thứ hai của FIRMS (`firms2`) vì `firms` không kết nối được. Trước khi tải: 4 lượt gọi 5 ngày (VIIRS S-NPP và MODIS, 1/2023 và 3/2024) cho số dòng, cột và giá trị **giống hệt** file đã tải trước đó | Cùng nguồn dữ liệu, đã đối chiếu; không đổi cách tính |
| 2026-12-01 | Viết code Q4M, **chưa chạy trên dữ liệu thật**. Làm rõ những điểm bản đăng ký chưa nói: (1) năm có dưới 30 placebo **dừng cả lần chạy** chỉ ở phương án chính; ở sensitivity, phương án đó ghi "too few placebos". (2) Ngày đặc biệt của mọi năm chỉ gồm kỳ Tết ± 4 ngày, 7 ngày trước đó và 1/1; ngày nghỉ chính thức nằm ngoài khoảng này và các ngày lễ khác của năm cũ (không có trong `events.csv`) có thể thành ngày đối chứng hoặc nằm trong đợt placebo. (3) Sensitivity (h): ngày `wind_steadiness` < 0,5 bị bỏ ở cả hai phía. (4) Ngưỡng 50 % của placebo tính từ số ngày Tết ghép được, đếm chỉ bằng cờ ngày hợp lệ. (5) Hai bước tách thành hai lệnh; bước 2 tính lại placebo và dừng nếu khác `reports/q4m/precision.csv` | Viết code thì phải quyết những chi tiết này; quyết trước khi thấy số |
| 2026-12-01 | Q4M bước 1 (`aqp analysis q4m-precision`, chỉ đợt placebo, **chưa** so kỳ Tết nào): ngày Tết ghép được với đủ 4 khóa 2017: 7, 2019: 7, 2020: 4, 2024: 7, 2025: 7 (32/40); số placebo 162, 150, 172, 120, 125. Phân bố placebo gộp: phân vị 2,5 % = −19,0 %, trung vị +2,7 %, 97,5 % = +27,0 %. **Mức giảm nhỏ nhất làm CI nằm hẳn dưới 0: khoảng 19 %** (Q4 một kỳ Tết: khoảng 40 %). Chạy tiếp bước 2 như đã đăng ký | Ghi độ chính xác trước khi thấy kết quả |
| 2026-12-01 | Chạy Q4M bước 2 (`aqp analysis q4m`), cùng cách tính đã ghi; không đổi gì sau khi thấy kết quả. Phương án chính (2017, 2019, 2020, 2024, 2025): **+4,4 %** (CI 95 % −17,8 đến +28,9) → giả thuyết **bị bác bỏ**; so thô −6,6 %; sau ghép − so thô 0,11 (−0,04 đến 0,28). Cả 8 sensitivity: −3,4 % đến +6,9 %, CI đều chứa 0. Từng năm (mô tả): 2017 −5,8 %, 2019 −3,3 %, 2020 +4,2 %, 2024 +6,9 %, 2025 +22,4 % (khớp Q4) | Kết quả: `reports/q4m_tet_years.md` |
| 2026-12-01 | Đổi thứ tự thu hẹp (giữ deweathering bản gọn) và ghi cách tính deweathering (mục 2.1, "DW") **trước khi** khớp mô hình nào. Đã thấy: mọi kết quả Q1–Q6, Q4M, ví dụ 30/11/2026 | Q2 không xét tích tụ và nghịch nhiệt; dự án cần phần ML |
| 2026-12-01 | Chạy `aqp analysis deweathering` với cách tính ở mục 2.1 ("DW"); không đổi gì sau khi thấy kết quả. 2.198 ngày được chấm. (D1) R²_cv của M1 so với trung bình theo tháng **0,34** (CI 0,28–0,40) → **ủng hộ**. (D2) M2 − M1 = **+0,14** (0,11–0,18), M2 = 0,49 → **ủng hộ**. Bỏ riêng nhóm tích tụ mất 0,06, riêng nhóm gần đúng cho nghịch nhiệt mất 0,03. Ridge 0,46. Thăm dò ngày Tết (sau Q4, Q4M; không phán quyết): phần dư trung bình 5 năm **−10,4 %**, thấp hơn 93 % số trung bình đợt thường rút ngẫu nhiên; khác chiều với Q4M (+4,4 %) | Kết quả: `reports/deweathering.md` |
| 2026-12-02 | **Đổi nhãn kết luận, không đổi ngưỡng quyết định** (ghi trước khi chạy lại). Nhãn "hypothesis rejected" dùng cho cả trường hợp CI chứa 0 là sai nghĩa. Nay: `supported` (đúng bằng "not rejected" cũ), `not supported` (CI chứa 0), `contradicted` (cả CI ở phía ngược lại); tiêu chí chỉ theo điểm ước lượng dùng `consistent` / `inconsistent`. Q6 "mùa đông vượt nhiều nhất": thêm nhãn riêng cho từng phép so (`comparison`), phán quyết chung `supported` chỉ khi cả ba `supported`. Thêm ghi chú mô tả: Q4 (c) xét thứ tự điểm ước lượng của ba hiệu ứng có CI chứa 0; Q6 ở AQG gần chạm trần. *Đã thấy:* mọi kết quả. Kỳ vọng: mọi ước lượng và CI giống hệt lần chạy trước, chỉ cột nhãn đổi | Đánh giá lại dự án: nhãn cũ làm người đọc hiểu "không có tác động" |
| 2026-12-02 | **Thêm `aqp analysis all-tests`** (`reports/all_tests.md`): bảng mọi kiểm định với p xấp xỉ và Benjamini–Hochberg (cài đặt điều đã hứa ở mục 2.2), và kiểm tra **tiêu chí thành công 1.6.1–1.6.2** cho từng câu hỏi; mỗi báo cáo Q1, Q2, Q4, Q4M, Q6 thêm một đoạn "tiêu chí 1.6.2". Không tính ước lượng mới. *Đã thấy:* mọi kết quả, gồm việc Q4 Tết 2025 ở mạng Hà Nội đổi dấu giữa các khóa ghép (+7 % phương án chính, −25 % khi thêm hướng gió, −47,5 % khi đủ mọi nhóm) | Mục 2.2 hứa hiệu chỉnh nhưng chưa làm; tiêu chí 1.6.2 chưa được báo cáo ở đâu |
| 2026-12-02 | **Thêm `aqp analysis synthesis`** (`reports/synthesis.md`): trả lời câu hỏi chính (mục 1.3) bằng một bảng "thời tiết" và "hoạt động con người". **Chỉ trình bày lại số đã có, không ước lượng hay phán quyết mới.** (B1) Với tác động của kỳ nghỉ và ngày thường: báo **cận** từ CI 95 % đã có (cận dưới = mức giảm lớn nhất còn phù hợp với dữ liệu), kèm mức giảm nhỏ nhất phát hiện được (từ phân bố placebo đã lưu: −(exp(q2,5) − 1)) và cận xa nhất qua mọi phương án sensitivity; Q1 đổi sang % bằng cách chia CI của chênh lệch cho trung vị cuối tuần (xấp xỉ, coi trung vị cuối tuần cố định). (B2) So thô và sau ghép (Q4 (b)) đặt cạnh nhau, kèm tiêu chí 1.6.2 cho `diff` và kết quả gộp Q4M. (B3) Thăm dò phần dư Tết của deweathering chỉ ghi là thăm dò. *Đã thấy:* mọi kết quả và `reports/all_tests.md` | Đánh giá lại dự án: câu hỏi chính chưa được trả lời ở đâu; kết quả "không phát hiện" cần đọc thành cận |
| 2026-12-02 | Ghi cách tính **đánh giá bổ sung cho deweathering** (mục 2.1, "DW-E": sai số theo µg/m³, so sánh M2 với Ridge có CI theo cặp, tinh chỉnh bằng nested CV, phân tích sai số, một hình) **trước khi** tính. Không đổi phán quyết D1, D2. *Đã thấy:* mọi kết quả DW, Q1–Q6, Q4M, `reports/all_tests.md`; thời gian học một mô hình boosting | Đánh giá lại dự án: phần mô hình chưa có tinh chỉnh, phép so sánh mô hình có CI và phân tích sai số |
| 2026-12-02 | **Đăng ký so hai phương pháp trên đợt không có sự kiện ("MC", mục 2.1)**, trước khi tính. Thay cho ý ban đầu "cấy tác động đã biết": cả hai phương pháp không dùng PM2.5 của chính đợt làm mốc, nên cấy δ chỉ dịch ước lượng đúng ln(1 + δ); câu hỏi thật là sai số khi không có tác động. *Đã thấy:* mọi kết quả, gồm Tết theo ghép (+4,4 %) và theo deweathering (−10,4 %) | Giải thích vì sao hai phương pháp khác chiều ở Tết |
| 2026-12-02 | Chạy `aqp analysis method-check` với cách tính "MC" (mục 2.1); không đổi gì sau khi thấy kết quả, chỉ thêm một dòng mô tả về mức nền từng năm của phần dư (bảng từng năm đã đăng ký). 729 đợt placebo (đúng như Q4M), 90 đợt gần Tết. Cấy −20 %: cả hai dịch đúng (sai lệch 3e−16). Gần Tết: ghép độ lệch +0,2 %, RMSE 0,225; deweathering độ lệch −4,4 %, RMSE 0,144; tương quan −0,06. Tết trên cùng các ngày ghép được: ghép +4,4 %, deweathering −6,3 %, khoảng cách 0,109 (log); 28,5 % số lần rút từ đợt cùng thời điểm ≥ khoảng cách này → **mức thường gặp, không phải dấu hiệu riêng của Tết** | Kết quả: `reports/method_check.md` |
| 2026-12-02 | Chạy `aqp analysis deweathering-eval` với cách tính "DW-E" (mục 2.1); không đổi phép tính nào sau khi thấy kết quả, chỉ dời chú giải của hình. (E1) MAE theo µg/m³: M0 17,2, M2 **11,2** (CI 10,5–11,9), Ridge 11,9. (E2) M2 − Ridge = +0,023 (CI −0,007 đến 0,051) → **không phân biệt được**; cặp đã tinh chỉnh +0,031 (0,002 đến 0,058) → **boosting tốt hơn**, cận dưới sát 0 (hai phép so, không hiệu chỉnh). (E3) M2 tinh chỉnh 0,494 (0,424–0,553), hơn M2 cố định +0,007 (−0,004 đến 0,018); Ridge chọn α = 10 ở 9/10 năm, R² không đổi; không năm nào chọn đúng cấu hình của DW. (E4) Dự đoán bị kéo về giữa: ngũ phân vị thấp nhất −27 %, cao nhất +21 %; tự tương quan bậc 1 của phần dư 0,56; 7/10 ngày sai nhiều nhất thuộc ba chuỗi ngày 2–5 µg/m³, nghi lỗi đo (data card 5.29). Nested CV được kiểm lại bằng code độc lập (Ridge mọi năm, boosting năm 2025): cùng tham số, cùng sai số vòng trong | Kết quả: `reports/deweathering_eval.md` |
| 2026-12-02 | **Đăng ký Q3 bản gọn** (mục 2.1, "Q3"), trước khi tính bất kỳ tương quan nào giữa điểm cháy và PM2.5: cross-correlation 0–72 giờ trên chuỗi đã khử tháng × giờ, null xáo khối 7 ngày với ngưỡng max theo độ trễ, negative control là điểm cháy không ở phía đầu gió; Q3 đưa vào bảng mọi kiểm định (34 → 40 dòng) | Quy tắc bác bỏ ở mục 1.5 còn thiếu cách tính cụ thể |
| 2026-12-02 | Chạy `aqp analysis q3` với cách tính "Q3" (mục 2.1); không đổi phép tính nào sau khi thấy kết quả. Chỉ đổi chữ: thêm câu "ở Q3, `supported` theo quy tắc ngưỡng" và tách câu đọc "chỉ chuỗi đối chứng vượt ngưỡng" khỏi "không chuỗi nào vượt" (cả hai vẫn là "không có bằng chứng vận chuyển", như đăng ký). Mạng Hà Nội: miền núi r_max 0,18 (trễ 31 giờ) < ngưỡng 0,22, p 0,13; đồng bằng 0,227 < 0,233 (trễ 27 giờ), p 0,06 → cả hai **not supported**. Đại sứ quán: miền núi 0,29 (trễ 5 giờ) > 0,21, p 0,003 → **supported**, đối chứng −0,02; đồng bằng not supported. Đối chứng (cháy không ở phía đầu gió) của đồng bằng vượt ngưỡng ở cả hai nguồn (0,34; 0,37, trễ 3–4 giờ). Tháng 6 mạng Hà Nội supported (0,49) nhưng q_bh 0,057. Phương án r300 và mọi năm vượt ngưỡng ở mọi ô; tiêu chí 1.6.2 đạt cả 4 ô. Họ BH 34 → 40 dòng, không kiểm định cũ nào đổi trạng thái so với FDR | Kết quả: `reports/q3_fires.md` |
| 2026-12-02 | **Q5, Q7 không làm** (mục 4, "Đã áp dụng"; mục 1.4): theo thứ tự ưu tiên đã đăng ký; ghi kèm số đếm cho thấy dữ liệu đủ và xác nhận chưa tính phép so nào của hai câu | Trước đây chỉ có thứ tự thu hẹp, chưa ghi đã áp dụng và vì sao |
| 2026-12-02 | Sửa chữ cho khớp với cách tính "DW" đã chốt: dòng Deweathering ở mục 2.1 (đơn vị "Trạm-giờ" → trạm-ngày, một trạm, 2016 – 4/2025; vai trò thật: D1, D2, phần dư Tết chỉ khám phá, MC); mục 1.4 nói rõ "dự báo" là dự đoán giá trị tương lai, còn phần ML là dự đoán theo thời tiết đã đo để tách phần do thời tiết; mục 2.4 nêu bảng theo ngày. Không đổi phép tính nào | Dòng cũ viết trước khi chốt "DW", mâu thuẫn với khối "DW" và với mục 1.4 |
| 2026-12-02 | **Thêm quy tắc QC Q11 sau khi đã thấy kết quả DW-E** (vòng ngược, không phải phép tính đăng ký trước): phân tích sai số E4 cho thấy 7/10 ngày sai nhiều nhất là ba chuỗi ngày 2–5 µg/m³ (data card 5.29); đối chiếu CAMS realtime và CAMS reanalysis EAC4 cho thấy không khí không sạch ở cả ba chuỗi. Q11 (`invalid`): ≥ 2 ngày liên tiếp có trung bình ngày ≤ 6 µg/m³ giữa các ngày ≥ 15 (trung vị ±7 ngày), từ 12 giờ dùng được; ngưỡng chọn theo ba ca đã biết, không có tập kiểm độc lập, chỉ kiểm được là không bắt giờ nào ở mạng Hà Nội. Chạy lại history-qc, history-features, qc, daily, features, features-daily, deweathering, deweathering-eval. **Số đổi** (2.198 → 2.191 ngày chấm): R²_cv M1 0,343 → 0,383, M2 0,487 → 0,537 (CI 0,487–0,581), Ridge 0,464 → 0,490; MAE M2 11,2 → 11,1 µg/m³; D1 0,343 → 0,383 và D2 0,144 → 0,154, vẫn supported. **Kết luận đổi:** M2 − Ridge +0,023 (CI −0,007 đến 0,051, không phân biệt được) → +0,047 (0,019 đến 0,075, boosting tốt hơn; sau tinh chỉnh +0,046); tinh chỉnh +0,007 → −0,001 (không giúp). Kết luận "boosting không hơn tuyến tính" của lần chạy trước là do các ngày lỗi. Tự tương quan phần dư 0,56 → 0,53; 10 ngày sai nhiều nhất không còn là chuỗi gần 0 (còn các ngày sạch đơn lẻ có mưa và vài ngày bẩn bị đoán thấp). Q1–Q6, Q4M, all-tests, synthesis, method-check chạy lại trên bảng mới: không phán quyết và không trạng thái FDR nào đổi; Q4M hiệu ứng chính +4,4 % với CI −17,8…28,9 → −16,6…25,2 (mức giảm nhỏ nhất phát hiện được 19,0 → 16,6 %) | Kết quả: `reports/deweathering.md`, `reports/deweathering_eval.md`, `reports/qc/` |
