# Deployment guide

This repository uses three hosted parts:

- **Vercel** serves the React + Vite frontend.
- **Render** runs the FastAPI + YOLOv8 backend.
- **Supabase** stores leaderboard scores in PostgreSQL.

## 1. Supabase database

1. Create a Supabase project.
2. Open **Project Settings → Database → Connection string**.
3. Choose the **Session pooler** connection string if your Render service needs an IPv4-friendly connection.
4. Copy the URI and keep it private. Do not commit it to Git.
5. The backend creates the `scores` table and index automatically on startup.

Use the connection string as Render's `DATABASE_URL` environment variable. Keep the username, password, host, port, and database exactly as supplied by Supabase.

## 2. Deploy the backend on Render

1. In Render, choose **New → Blueprint** and connect this GitHub repository.
2. Render detects the root `render.yaml` file and proposes the `ai-human-puzzle-api` service.
3. Confirm the service region and plan. The Blueprint uses the Standard plan because YOLO/PyTorch can exceed the memory available on small instances.
4. Set `DATABASE_URL` to the Supabase PostgreSQL connection string.
5. Set `FRONTEND_ORIGINS` to your Vercel frontend origin, for example `https://your-project.vercel.app`. Add a custom domain as another comma-separated origin if needed. Do not add a trailing slash.
6. Deploy. Check `https://YOUR-RENDER-SERVICE.onrender.com/api/health`. A successful response should show `status: "ok"` and, once the model is loaded, `yolo_ready: true`.

The Render service root is `Desktop/ai-puzzle-game/backend`. The model file is expected at `backend/models/yolov8n.pt`.

## 3. Deploy the frontend on Vercel

1. Import this repository into Vercel.
2. Set **Root Directory** to `Desktop/ai-puzzle-game/frontend`.
3. Keep the Framework Preset as **Vite**.
4. Add the environment variable `VITE_API_URL` with the full Render backend origin, for example `https://YOUR-RENDER-SERVICE.onrender.com`. Do not append `/api` and do not add a trailing slash.
5. Deploy.

The frontend appends `/api` automatically. Its API calls therefore go to the Render backend while the website stays on Vercel.

## 4. Local development

If `VITE_API_URL` is empty, the frontend uses the relative `/api` path. The existing Vite development proxy forwards those requests to `http://127.0.0.1:8000`.

If you run the frontend and backend locally, leave `VITE_API_URL` empty. The backend uses SQLite unless `DATABASE_URL` is set.

## Environment variables

| Service | Variable | Value |
| --- | --- | --- |
| Render | `DATABASE_URL` | Supabase PostgreSQL connection URI |
| Render | `FRONTEND_ORIGINS` | Vercel origin(s), comma-separated |
| Vercel | `VITE_API_URL` | Render backend origin, without `/api` |

Never commit real database passwords or private connection strings.
