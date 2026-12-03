import { sql, init } from '../lib/db.js';

export default async function handler(req, res) {
  try {
    res.setHeader('Cache-Control', 'no-store');
    const token = req.headers['x-token'];
    if (!token) return res.status(401).json({ error: 'Invalid employee link' });
    await init();

    const me = await sql`SELECT id, name FROM employees WHERE token = ${token} AND active = TRUE`;
    if (!me.length) return res.status(401).json({ error: 'Invalid employee link' });
    const emp = me[0];

    if (req.method === 'GET') {
      const files = await sql`
        SELECT f.id AS sr_no, f.created_at, f.bank_name, f.applicant_name,
          COALESCE((SELECT json_agg(json_build_object('type', u.type, 'note', u.note, 'by', e3.name, 'at', u.created_at) ORDER BY u.created_at)
                    FROM updates u JOIN employees e3 ON e3.id = u.employee_id
                    WHERE u.file_id = f.id), '[]'::json) AS updates
        FROM files f WHERE f.employee_id = ${emp.id}
        ORDER BY f.id DESC`;
      return res.json({ employee: emp.name, files });
    }

    if (req.method === 'POST') {
      const { file_id, type, note } = req.body || {};
      const fid = parseInt(file_id, 10);
      const cleanNote = String(note || '').trim();
      if (!fid || !['Query', 'Report'].includes(type)) return res.status(400).json({ error: 'Choose Query or Report' });
      if (cleanNote.length > 500) return res.status(400).json({ error: 'Keep the note under 500 characters' });
      const r = await sql`
        INSERT INTO updates (file_id, employee_id, type, note)
        SELECT ${fid}::int, ${emp.id}::int, ${type}, ${cleanNote}
        WHERE EXISTS (SELECT 1 FROM files WHERE id = ${fid} AND employee_id = ${emp.id})
        RETURNING id, created_at`;
      if (!r.length) return res.status(403).json({ error: 'This file is not assigned to you' });
      return res.json({ ok: true, update_id: r[0].id, created_at: r[0].created_at });
    }

    res.status(405).json({ error: 'Method not allowed' });
  } catch (e) {
    console.error(e);
    res.status(500).json({ error: 'Server error' });
  }
}
