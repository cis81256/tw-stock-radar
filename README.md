# 台股短線當沖雷達（tw-stock-radar）

結合 **0-Token 技術面＋籌碼面雙向篩選**、**單次 Gemini Structured Output 精簡點位校準**、**Supabase 雲端資料庫**與 **iPhone 暗黑模式 PWA** 的台股短線當沖輔助系統。

## 系統架構

- **`/supabase/schema.sql`**：`daily_picks` 資料表與公開唯讀 RLS 規則。
- **`/backend`**：Python 雙時段排程後端（`--mode post_market` 15:30 盤後初選 / `--mode pre_market` 08:10 盤前美股校準），內建 0-Token D+1～D+3 自動回測模組。
- **`/frontend`**：React + Vite + Tailwind CSS 暗黑 iPhone PWA，透過 `@supabase/supabase-js` 唯讀查詢（前端 0 LLM 呼叫）。
- **`/.github/workflows/daily_scan.yml`**：GitHub Actions 週一至週五 08:00 / 15:30（UTC+8）自動排程。

## 本機執行

### 後端
```bash
pip install -r backend/requirements.txt
python backend/main.py --mode post_market
python backend/main.py --mode pre_market
```

### 前端
```bash
cd frontend
npm install
npm run dev
```

## 前端部署（Vercel / Cloudflare Pages）

設定 Root Directory 為 `frontend`，Build Command 為 `npm run build`，Output Directory 為 `dist`，並填入以下環境變數：
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_ANON_KEY`
