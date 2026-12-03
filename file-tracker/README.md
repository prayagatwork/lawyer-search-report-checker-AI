# File tracker (Vercel + Neon)

## Setup
1. Create a free project at https://neon.tech and copy the connection string.
2. Push this folder to a GitHub repo and import it in Vercel (or run `npx vercel`).
3. In Vercel > Project > Settings > Environment Variables add:
   - DATABASE_URL = your Neon connection string
4. Deploy. Tables are created automatically on first request.

## Links
- Boss:     https://YOUR-APP.vercel.app/ or https://YOUR-APP.vercel.app/boss
- Employee: created inside the boss page (Employees > Add employee > Copy link)

## File statuses and archive

- Files are grouped by creation month in both workspaces.
- The latest employee update determines the status: no update is **Active**, `Query` is **Query**, and `Report` is **Submitted**.
- The boss can still download a filtered Excel workbook from the file toolbar.
- The final boss-page panel downloads a complete ZIP archive before clearing file records. It requires the exact phrase `download and clear`, verifies that the archive still matches the current file count, and clears files, updates, and assignment history in one transaction. Employee accounts and private links are retained.
