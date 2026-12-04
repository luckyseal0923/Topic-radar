# 議題雷達站 TOPIC RADAR

## 自訂管理密碼

從「系統設定」展開「變更管理密碼」，輸入兩次 12 至 128 個字元的新密碼並儲存。請在登入後五分鐘內完成，逾時可從表單重新登入。本站會保存密碼雜湊並讓其他裝置的舊登入失效。之後手機與電腦都使用新密碼。本機複製密碼工具只提供初始密碼。

## Supabase PostgreSQL 版本

議題雷達使用伺服器端 PostgreSQL 連線與專用的 `topic_radar` schema。程式以 `topic_radar_app` 帳號操作，不需要對 Supabase Data API 開放 schema。雲端啟動使用 `serve.py`，只允許一個背景排程器持有 PostgreSQL session advisory lock。請使用資料庫直連或 session pooler。

- 初次搬移時，先暫停來源寫入，建立空白私有 schema，撤回 PUBLIC、anon、authenticated、service_role 的 schema 存取權。以擁有該 schema 的連線在伺服器端設定 `TOPIC_RADAR_MIGRATION_URL`，執行 `python migrate_postgres.py data/v2/platform.db`。程式比對九張表所有欄位，校正編號，全部成功才提交。遇到已有的表會回滾。
- 建立專用的無管理權限登入角色 `topic_radar_app`，由 schema 擁有者執行 `postgres_runtime.sql` 授予資料權限。應用程式連線字串由 `TOPIC_RADAR_DATABASE_URL` 或其 `_FILE` 版本載入。
- Coolify 使用 `docker-compose.yaml`。設定 `RADAR_DB_NETWORK` 為資料庫私有網路、`SOCIAL_PUBLIC_ORIGIN` 為網站 HTTPS 網址，主機專用目錄為 `/data/topic-radar/secrets`。目錄內的 `database_url` 與 `admin_hash` 只供伺服器讀取。設定 radar 服務的 HTTP 目標埠為 3000。DNS 名稱 `coolify-proxy` 必須可從容器解析。排程採臺灣時間。
- 完成切換後，只執行雲端排程。舊 SQLite 保留為切換時的快照；在檔案旁建立同名加上 `.migrated` 的標記，可防止本機誤用舊排程。還原前需先停用雲端排程並另外核對切換後的新資料。

## 本機 SQLite 啟動
在本資料夾 PowerShell 執行 `python -m pip install -r requirements.txt`，再執行 `python app.py`。開啟 http://127.0.0.1:8768 。新版使用獨立的 `data/v2/platform.db`；舊版 8765、8767 使用原本的 `data/platform.db`，請不要在舊版建立 Bot。新版每個資料庫限制一個執行程序，避免重複排程。

設定 OpenAI API key 後建立 Bot，填寫搜尋方向、排除條件，按「立即搜尋」。使用者自行取得並輸入金鑰，不需貼到聊天。伺服器和電腦需持續運行：每日於設定分鐘執行，停機期間不補跑，使用電腦本地時間。

## 手機安全存取：Tailscale Serve 範例
本機模式預設不對外開放。手機存取要先有有效 HTTPS 反向代理及管理密碼。下列為既有 Tailscale tailnet 的一種方式，手機與電腦需登入同一 tailnet；此設定不等於公開網際網路 webhook。

1. 確認 Tailscale 管理主控台已允許 HTTPS / MagicDNS，且裝置有 HTTPS 名稱。確認 `tailscale serve status`，不要覆蓋既有服務設定。
2. 在本資料夾先關閉自己啟動的 8768 本機版，再執行 `powershell -ExecutionPolicy Bypass -File .\start-mobile.ps1`，輸入裝置的 `https://…ts.net` 名稱，並自行設定至少 12 字元的管理密碼。此視窗保持開啟。
3. 在另一個 PowerShell 視窗執行 `tailscale serve --bg 8768`，依 Tailscale 提示完成必要設定。手機開啟 Tailscale 並連線到同一 tailnet，使用步驟 2 的 HTTPS 網址與管理密碼登入。
4. 使用完畢，以 `tailscale serve status` 確認管理項目，並依本機 Tailscale 指引移除自行建立的 Serve 設定。不要使用 Funnel 公開管理頁。更改密碼或重新啟動程式需重新輸入。

本次已測試授權保護、HTTPS 反向代理要求、登入及 CSRF 限制；實際 Tailscale Serve 嘗試逾時，尚未確認手機能連到此電腦。HTTPS 代理必須將正確 Host 和 X-Forwarded-Proto 傳給只監聽 127.0.0.1 的服務。請勿直接設成 `0.0.0.0` 並對外開放，Flask 開發伺服器不適合公開正式部署。若需要公開 LINE webhook，應只透過獨立路由暴露 `/webhook/<Bot ID>`，管理介面另受保護；正式部署需生產用 WSGI、監控及備份。

## 依審核結果調整
在「候選審核」選擇 Bot，可以看到最多 20 筆依候選建立順序排列的核准與排除案例，以及是否啟用偏好參考。待審不算排除，所有參考都限定該 Bot。可填補充偏好或取消勾選並儲存，下一次搜尋生效。原本關注方向、排除內容及來源優先且不改寫；單次排除不是永久禁題。

至少兩筆已審核案例時，選題會參考這些案例；其中至少兩筆核准時，會另向 OpenAI 規劃一組延伸新聞查詢，原始搜尋仍照常進行。審核頁與執行紀錄顯示曾使用的延伸查詢和規劃依據。規劃失敗會在執行紀錄揭露並回到原始搜尋。這不是訓練模型；偏好推論可能不準確，且規劃會增加一次 API 請求，token 用量合併顯示。即使啟用，也要自行確認候選內容。

每則新候選由 AI 依實際取得的來源內容提出最多五個議題標籤；系統核對引用的文字與議題線索後才採用，證據不足會不標記。這是保守的文字檢查，仍可能漏掉合理同義詞，也不能保證語意判斷完全正確；可在候選卡片查看依據、修改並儲存。舊版標籤不會自動改寫，應人工核對。審核頁以同一 Bot 的全部已審核歷史計算每個標籤的喜歡、不想看與樣本數，喜好比例＝喜歡 ÷（喜歡＋不想看）；待審不計，零樣本顯示資料不足。同篇多標籤會分別計數，排除一篇不代表討厭所有議題，數字僅供參考。最近 20 筆（依候選建立順序）另作為選題案例。可用上下箭頭保存該 Bot 的議題順序，排序不改變任何審核次數或百分比。若啟用自動參考，系統使用人工第一順位建立一組額外查詢，並按順位及有至少兩筆樣本的喜好比例排序；模型可先選最多 8 個符合條件的來源，系統最多保留 5 則，若五則全是前三順位且另有非前三順位的合格候選，保留一則作探索。未取得合適候選時無法保證探索比例。停用偏好參考即不使用順位或喜好來排序。

舊有已審核候選可按「為已審核舊資料回填標籤」，一次最多處理 20 筆，增加一次 OpenAI API 用量。未保存來源正文的舊紀錄只依保存的來源標題判斷，介面標記資訊有限；不會覆蓋已有人工作過的標籤或更改審核狀態。

## YouTube 搜尋與來源
- Google News RSS 和 Hacker News RSS 搜尋無需額外搜尋金鑰。Hacker News 使用搜尋方向中的第一個英文詞（若無則用方向文字），結果再由 AI 篩選。指定來源每次最多 5 個。
- 新聞搜尋和指定來源會嘗試取得最多 5 篇公開文章的可見內文節錄，每篇最多 4,000 字元；不繞過付費牆或登入。不能解析原刊網址、網站拒絕存取或沒有可用內文時，保留標題／簡介並明確標示。Google News 不透明連結在目前環境可能無法解析原刊網址。提供給模型的是節錄，不能視為完整閱讀。
- 未指定頻道的新影片：在平台輸入 YouTube Data API key，啟用 YouTube Data API；每個 Bot 每次搜尋執行一次 `search.list`。可個別設定搜尋關鍵字。Google Cloud 主控台顯示額度及相關費用，額度和價格可能變更。
- 指定來源可逐行貼一般 YouTube `@帳號`、`channel/ID`、`watch?v=...`、`youtu.be/...`、`shorts/...` 或 RSS。@帳號與影片資訊需要 YouTube API key；channel ID 可讀 RSS。來源受公開權限及可用性影響。
- 影片摘要僅依實際取得的標題與簡介，不代表已觀看影片。排除條件由 AI 判斷，可能出錯，分享前須人工核對。以網址去重，不同網址的同一內容仍可能重複。

## 使用 LINEBOT 接線站進行私人審稿
在 Bot 設定貼入私人審稿接線站的專屬 webhook，並勾選搜尋後推送；每則新候選會獨立以文字發送，包含標題、摘要、日期、依據與來源網址。網址是憑證，僅保存在伺服器端的本機資料庫，不會顯示或回傳至頁面；留空會保留既有設定。不同 Bot 可設定不同路線。每則均使用固定事件編號，重試沿用原文與識別碼，避免重複入列；候選卡片上的「送至私人審稿」可重試失敗項目。

接線站回傳 `queued` 或 `sending` 只表示接線站已受理，**不等於手機已收到**，請在 LINE 確認。此接線站文字 webhook 不支援平台的 LINE 審稿互動按鈕，須回工作台核准或排除；手機使用工作台需另行完成 HTTPS 與登入設定。每則推送可能計入 LINE 官方帳號訊息額度；排程需自行啟用且程式與電腦須持續運行。

## LINE 審稿和分享
在 Bot 設定填入 LINE Channel access token、Channel secret、私人審稿對話 ID 與最終目標群組 ID，啟用私人審稿推送。公開 HTTPS webhook 應指向 `/webhook/<Bot ID>`，Bot ID 可從本機 `/api/state` 找到，並在 LINE Developers Console 開啟 webhook。一般群組需先允許 Bot 加入並邀請官方帳號；群組 ID 可從官方 webhook 取得，本平台不自動收集未知聊天室 ID。

私人審稿訊息可按核准或排除，也可傳送 `編輯 編號 新摘要`，編輯後需再核准。核准後按「發送至目標群組」或輸入 `發送 編號`，LINE 收到請求後會回覆結果；成功代表 LINE 已接受請求，仍需確認實收。每項對同一目標使用持久重試鍵避免重複發送；逾安全時限且結果不明時需人工核查。群組任何成員均可操作，請使用受控的私人群組或個人對話。OpenChat 請從網頁複製核准內容自行貼上，不支援直接代發。

本次依指示不使用 LINE Bot 接線站，也未實際綁定 LINE Bot。LINE webhook 與手機 LINE 實際操作仍待憑證和公開網址完成後測試。

## 資料與成本
金鑰和 LINE 憑證保存在本機 `data/v2/platform.db`，不回傳前端、不納入 Git；**資料庫未加密**，請保護 Windows 帳號及檔案權限，不要上傳或分享資料庫。設定欄位留空保留既有憑證。OpenAI 摘要依模型及 token 計費，介面顯示的 token 不是帳單；LINE 可能計入官方帳號額度。

執行測試：`python tests/test_platform.py`。測試使用獨立暫存資料庫與模擬請求，不會發送真實訊息。
