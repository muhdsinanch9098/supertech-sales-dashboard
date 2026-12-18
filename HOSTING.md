# Hosting the dashboard online (free)

The manager opens one web address and signs in with Gmail. Nothing is installed on his computer.
All secrets are typed into the hosting website's private settings. They are never in GitHub.

Uses: **Neon** (free database) and **Render** (free web hosting). Both free plans have limits; see the last section.

## Part A. Database (Neon)
1. Go to https://neon.com and sign up with Google.
2. Click **Create project**. Name: `supertech`. Click **Create**.
3. On the project page click **Connect**. Copy the **connection string** (it starts with `postgresql://`). Keep it in a private note. This is your `DATABASE_URL`.

## Part B. Web service (Render)
1. Go to https://render.com and sign up with GitHub.
2. Click **New +** then **Web Service**.
3. Choose **Public Git Repository** and paste `https://github.com/muhdsinanch9098/supertech-sales-dashboard`. Click **Connect**.
4. Name: `supertech-sales`. Language: **Docker**. Branch: `main`. Instance type: **Free**.
5. Open **Environment Variables** and add these. Leave `GOOGLE_REDIRECT_URI` and `FRONTEND_URL` for Part D.
   - `DATABASE_URL` = the Neon string from Part A
   - `SECRET_KEY` = a long random text (make one: `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
   - `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` = from Google Cloud
   - `ALLOWED_EMAILS` = `shibunsaffer@gmail.com`
6. Click **Create Web Service** and wait until it says **Live**. Copy the address at the top, like `https://supertech-sales.onrender.com`.

## Part C. Tell Render its own address
1. In Render open **Environment** and add:
   - `FRONTEND_URL` = `https://supertech-sales.onrender.com` (your real address, no slash at the end)
   - `GOOGLE_REDIRECT_URI` = `https://supertech-sales.onrender.com/api/auth/google/callback`
2. Click **Save**. Render restarts the service.

## Part D. Google Cloud
1. Google Cloud Console, **Google Auth Platform**, **Clients**, open your web client.
2. Under **Authorized redirect URIs** click **Add URI** and paste the same `GOOGLE_REDIRECT_URI` as above. Click **Save**.
3. **Audience**, **Test users**: make sure `shibunsaffer@gmail.com` is listed.

## Part E. Test
1. Open `https://<your-address>/api/health`. It must show `{"status":"ok"}`.
2. Open the main address. Sign in with an allowed Gmail.
3. The hosted database starts empty. Go to **Upload Reports** and upload the Excel file once.
4. Send the manager the address.

## Limits of the free plans (checked on the providers' pages, 17 Dec 2026)
- Render free web service sleeps after 15 minutes without visitors. The next visit takes about one minute to wake up. It has 750 free hours a month.
- Render may restart a free service at any time, and files saved on it are lost. Uploaded Excel files are only kept until you confirm the import. Uploaded data that has been confirmed is saved in the database. Upload and confirm in one go.
- Neon free: 1 GB per project; the database also sleeps after 5 minutes idle, so the first page can be slow.
- Do not use Render's own free Postgres: it expires after 30 days.
- Plans can change. Check the pricing pages before relying on them.
