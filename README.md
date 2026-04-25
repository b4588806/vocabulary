# TOEIC 萬字學習系統 v4.0

## 📊 資料庫
- 10,000 個單字（台灣多益 + AIT 軍售考試主題）
- 分類：business / daily / defense / education / environment / finance / food / health / hr / legal / marketing / tech / travel
- defense 類：1,190 字，含 FMS、LOA、ITAR、PAC-3、HIMARS 等 AIT 軍售核心詞彙

## 🚀 部署到 Render（正確方式）

### 方法一：使用 Render Persistent Disk（推薦）

1. 上傳 ZIP 解壓後，把整個 `toeic_app/` 資料夾推到 GitHub
2. 在 Render 建立 Web Service，連結 GitHub repo
3. **重要：在 Render 設定 Persistent Disk**
   - Settings → Disks → Add Disk
   - Name: `toeic-db`
   - Mount Path: `/data`
   - Size: 1 GB

4. 設定：
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 120`

5. **第一次部署時**，app.py 會自動把 `toeic.db` 複製到 `/data/toeic.db`
6. 之後重新部署，`/data/toeic.db` 保持不變（Disk 是持久的）

### 方法二：直接用 SQLite（免費方案，資料會在重啟後消失）

適合測試用。每次重啟服務，學習進度會重置，但單字不會消失（因為 toeic.db 跟著程式碼）。

## 🌐 API 端點

| 端點 | 說明 |
|------|------|
| `GET /api/stats` | 學習統計 |
| `GET /api/words?cat=defense&cefr=b2` | 單字列表 |
| `GET /api/flashcard?mode=new&cat=defense` | 閃卡 |
| `GET /api/quiz?cat=defense&n=20` | 測驗 |
| `GET /api/search?q=FMS` | 搜尋 |
| `POST /api/progress/<id>` | 更新學習進度 |
| `GET /api/health` | 健康檢查 |

## ⚠️ 注意事項

Render Free 方案沒有 Persistent Disk，需要升級到 Starter ($7/月) 才能使用 Disk。
或者使用 Railway.app（有免費的持久儲存）。

## 📁 檔案結構
```
toeic_app/
├── app.py          # Flask 後端（含 Disk 自動複製邏輯）
├── toeic.db        # SQLite 資料庫（10,000 字）
├── requirements.txt
├── render.yaml     # Render 設定
├── start.sh
└── static/
    └── index.html  # 前端介面
```
