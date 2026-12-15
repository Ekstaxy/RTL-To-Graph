# RTL-To-Graph 使用者調查

一頁式問卷網站，免費放在 Netlify，答案用 Netlify Forms 收。大約 15 分鐘，流程：

1. 說明與同意
2. 背景：身分、領域、HDL 年資、多常讀別人的 RTL、現在怎麼讀懂 RTL
3. **盲測 12 組**：架構圖、時序圖、狀態機各 4 組，左右隨機，不標出哪張是我們的；做完可以再加 4 組時序圖
4. **揭曉**：哪張是我們的、另一張是哪個工具畫的；狀態機那幾組附上對方多畫、漏畫幾條
5. **跟作者的圖比**：6 組，標明哪張是作者畫的，請對方評「沒有作者的圖時，我們這張夠不夠用」，1 到 5 分
6. 成果展示與使用意願：四個功能各一題 1 到 5 分、可驗證的重要性、用途、顧慮、想要的形式、推薦意願 0 到 10
7. 開放回饋與選填聯絡：email，可勾訪談、試用、收結果（2026-11-c 依陳宇杰意見拿掉列名致謝）

## 盲測的對手：現在用開源工具就拿得到的圖

| 種類 | 對手 | 怎麼做出來的 |
|---|---|---|
| 架構圖 | Yosys 0.71 + netlistsvg 1.0.2 頂層電路圖 | TerosHDL 電路圖檢視器的同一套指令：`read_verilog -sv`、`hierarchy -top`、`proc`、`write_json`，再交給 TerosHDL 內附的 netlistsvg |
| 時序圖 | GTKWave 3.3.116 的列印輸出 | 打開我們畫圖用的同一份 VCD，同樣的訊號、同樣的順序、同樣的時間範圍 |
| 狀態機 | TerosHDL 8.0.5、Pyverilog 1.3.0、Yosys 0.33 抽出的轉移 | 用跟我們一樣的 Graphviz 畫法、一樣的狀態名稱重畫，差別只在邊 |

設計與對手：

- **架構圖**：picosoc、darksocv、serv_rf_top、biriscv。
  - 這四個都是有子模組的頂層，電路圖裡子模組收成方塊，才是可以比的對象。
  - 只有單一模組的設計（spimemio、axidma 等），電路圖只會是邏輯閘，所以沒放。
- **時序圖**：wb2axip 的 8 個介面。
  - 產生對照圖前，`make_baselines.py` 會把我們圖上每個取樣點跟 VCD 逐一比對，必須全部一致。
- **狀態機**：
  - picorv32 cpu_state 對 TerosHDL：漏 9 條，多畫一個到不了的狀態。
  - axisgfsm 對 TerosHDL：多 5 條、漏 3 條。
  - simpleuart recv_state 對 Pyverilog：漏 8 條。
  - spimemio 對 Yosys 0.33：多 14 條。

  多、漏的條數都來自 out17 的證書與 `bench_out17.json`。axisgfsm 的 SRCHALF、DSTHALF 在預設參數下不會進入，原作者在 axisgfsm.v 第 913、914 行的形式驗證斷言也這樣寫。

為了讓盲測真的看不出是誰，我們的圖拿掉了兩處，畫面內容沒動：

- 時序圖的標題（內部執行代號）和底部的模擬器版本說明；
- 架構圖底部的灰色執行代號。

### 為什麼架構圖不用 TerosHDL 的預設設定

TerosHDL 的預設設定會把每個子模組都展開到邏輯閘：

- picosoc 會變成 57,767 × 106,871 像素的圖，Node 預設堆疊下 netlistsvg 會直接溢位，在 TerosHDL 裡看到的是空白。
- biriscv 怎麼調都畫不出來。

拿這種圖當對手太好贏，所以改用同一套工具最好讀的設定：只畫頂層，子模組收成方塊。兩種設定的結果都記在 `baselines.json`。

## 檔案

| 路徑 | 內容 |
|---|---|
| `site/index.html` | 整個問卷，沒有外部程式庫 |
| `site/pairs.json`、`site/img/` | 16 組盲測與 6 組評分的圖 |
| `make_baselines.py` | 產生對手的圖：Yosys + netlistsvg 電路圖、GTKWave 時序圖，記錄工具版本、指令與輸入雜湊 |
| `build_pairs.py` | 組出 `pairs.json` 與圖檔 |
| `analyze.py` | 讀 Netlify 匯出的 CSV，印出統計，email 另存 `contacts.csv` |

重建（WSL；`~/rtl2d-demo/us/venv` 裝了 Pillow 和 z3-solver）：

```bash
cd ~/rtl2d-demo/us && python3 make_baselines.py base
```

```bash
cd ~/rtl2d-demo/us && S=/mnt/c/Users/Hsueh/Downloads/RTL_ && venv/bin/python build_pairs.py $S/docs/gallery ~/rtl2d-demo/x5w/out17 ~/rtl2d-demo/x5w/src26 $S/docs/x5_proven_graph/bench_out17.json base $S/user_study/site ~/rtl2d-demo/x7/out7
```

最後一個參數換成 x7 的架構圖（2026-11-e 起）。拿掉它就用舊的 e3 圖，也就是 2026-11-d 以前填答者看到的版本。x7 的說明在 `docs/x7_paper_blocks/README.md`。

## 放行前請檢查

- [x] `site/index.html` 開頭的 `STUDY.contact`：電機四 陳宇杰，b12901162@ntu.edu.tw
- [ ] 說明頁的研究用途、資料處理文字符合你們實驗室或學校的規定；需要 IRB 的話，把核准編號加進說明頁
- [ ] 成果頁四個數字：23 張完整證明、469 條轉移、16/16 對 4/16、8 到 20 秒（六次 agent 實測）
- [ ] 盲測三種題目的問法，以及揭曉頁對對手的描述
- [ ] 「跟作者的圖比」選的 6 組：picosoc、darksocv、serv_alu、biriscv、axidouble、axis2mm
- [ ] TerosHDL 修正後的數字還沒推到分支；問卷用的是修正後的 4/16

本機預覽：

```bash
python -m http.server 8770 --directory site
```

接著打開 http://localhost:8770 。本機會顯示「預覽模式」，送出時不寄出資料，只把要寄的內容印在頁面上。清掉進度請在瀏覽器主控台執行 `localStorage.clear()`。

## 目前的部署

- 網址：https://rtl2graph-study.netlify.app
- 後台：https://app.netlify.com/projects/rtl2graph-study → Forms → user-study
- 2026-11-17 用 Netlify CLI 26.2.0 部署：
  - 已開啟表單偵測（`ignore_html_forms: false`）。
  - 已關掉這個網站的團隊登入保護（`sso_login: false`），填答者不用登入。
  - 送過一筆測試、確認收到後已刪除。

更新內容後重新部署（在裝了 netlify-cli 的資料夾執行）：

```bash
npx netlify deploy --prod --no-build --dir "C:/Users/Hsueh/Downloads/RTL_/user_study/site" --site 122a2037-53ef-4359-bc4e-337abae1b454
```

## 部署（第一次，手動拖拉版）

1. 登入或註冊 Netlify，用免費方案；沒登入的 Drop 網站一小時後會被刪掉。
2. 打開 https://app.netlify.com/drop ，把整個 `site` 資料夾拖進去。
3. 到 Site configuration › Forms，按 Enable form detection。
4. 再拖一次 `site` 資料夾重新部署，Netlify 才會在 Forms 頁看到 `user-study` 表單。
5. 在 Forms › Form notifications 加一個 email 通知，有人送出就寄信給你。
6. 用手機實際填一次，確認 Forms 頁有收到，再把那筆測試刪掉。
7. 改網址：到 Site configuration › Change site name，例如 `rtl2graph-study`。

網址是 `*.netlify.app` 時頁面自動切成正式模式。換成自訂網域的話，在 `<head>` 加 `<meta name="study-live" content="1">`。

免費方案每月 100 筆，十幾個人綽綽有餘。答案存在 Netlify 帳號裡，只有網站擁有者看得到。

## 收完之後

在 Forms › user-study 點 Download as CSV，然後：

```bash
python analyze.py submissions.csv
```

會印出這些內容：

- **盲測**：選我們的比例，分成全部、每種圖、每組、每種身分，以及我們在左邊和右邊時各自的比例，用來看位置偏差。比例不算「差不多」；每項都附符號檢定 p 值，和依把握程度加權的比例。
- **跟作者的圖比**：每組 1 到 5 分的平均與分布。
- **使用意願**：每題 1 到 5 分的平均與分布，以及 NPS。
- **複選題**：每個選項被選的次數。
- **文字回饋**：全部的文字回饋，不附身分。

email 和勾選的聯絡意願另存在同資料夾的 `contacts.csv`，不要外流。

版本與看到的架構圖：

- 2026-11-d 以前：e3 架構圖。
- 2026-11-e：x7 架構圖。
- 2026-11-f 起：x7 架構圖，狀態機圖再加上 x8 的「回到起始狀態」收合，兩邊用同一套規則（`docs/x8_fsm_fold/README.md`）。

比較改版前後用 `--version`，例如 `python analyze.py submissions.csv --version 2026-11-e`。

團隊成員自己填的答案用 `--exclude` 排除，例如 `python analyze.py submissions.csv --exclude 2026-11-17T15:39`（比對 Netlify id 或 payload 的送出、開始時間開頭）。

十幾個人時，每組盲測只有十來筆，單組 p 值參考就好；以每種圖、全部合計的數字為主。
