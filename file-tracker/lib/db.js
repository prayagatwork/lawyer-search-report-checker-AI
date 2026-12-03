import { neon } from '@neondatabase/serverless';

export const sql = neon(process.env.DATABASE_URL);

let ready;
// Creates the tables on first request. Safe to run repeatedly.
export function init() {
  if (!ready) {
    ready = (async () => {
      await sql`CREATE TABLE IF NOT EXISTS employees (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL,
        token TEXT NOT NULL UNIQUE,
        active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
      )`;
      await sql`CREATE TABLE IF NOT EXISTS files (
        id SERIAL PRIMARY KEY,
        bank_name TEXT NOT NULL,
        applicant_name TEXT NOT NULL,
        employee_id INT REFERENCES employees(id),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
      )`;
      await sql`CREATE TABLE IF NOT EXISTS assignments (
        id SERIAL PRIMARY KEY,
        file_id INT NOT NULL REFERENCES files(id),
        employee_id INT NOT NULL REFERENCES employees(id),
        assigned_at TIMESTAMPTZ NOT NULL DEFAULT now()
      )`;
      await sql`CREATE TABLE IF NOT EXISTS updates (
        id SERIAL PRIMARY KEY,
        file_id INT NOT NULL REFERENCES files(id),
        employee_id INT NOT NULL REFERENCES employees(id),
        type TEXT NOT NULL CHECK (type IN ('Query','Report')),
        note TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
      )`;
    })().catch((e) => { ready = null; throw e; });
  }
  return ready;
}
