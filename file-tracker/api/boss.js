import { randomUUID } from 'node:crypto';
import { sql, init } from '../lib/db.js';

export default async function handler(req, res) {
  try {
    res.setHeader('Cache-Control', 'no-store');
    await init();

    if (req.method === 'GET') {
      const files = await sql`
        SELECT f.id AS sr_no, f.created_at, f.bank_name, f.applicant_name,
               f.employee_id, e.name AS employee_name,
          COALESCE((SELECT json_agg(json_build_object('employee_id', e2.id, 'employee', e2.name, 'at', a.assigned_at) ORDER BY a.assigned_at)
                    FROM assignments a JOIN employees e2 ON e2.id = a.employee_id
                    WHERE a.file_id = f.id), '[]'::json) AS history,
          COALESCE((SELECT json_agg(json_build_object('type', u.type, 'note', u.note, 'by', e3.name, 'at', u.created_at) ORDER BY u.created_at)
                    FROM updates u JOIN employees e3 ON e3.id = u.employee_id
                    WHERE u.file_id = f.id), '[]'::json) AS updates
        FROM files f LEFT JOIN employees e ON e.id = f.employee_id
        ORDER BY f.id DESC`;
      const employees = await sql`SELECT id, name, token, active FROM employees ORDER BY name`;
      const next = await sql`SELECT COALESCE(MAX(id),0)+1 AS next FROM files`;
      return res.json({ files, employees, nextSrNo: next[0].next });
    }

    if (req.method === 'POST') {
      const b = req.body || {};

      if (b.action === 'addFile') {
        const bank = (b.bank_name || '').trim();
        const applicant = (b.applicant_name || '').trim();
        const emp = parseInt(b.employee_id, 10);
        if (!bank) return res.status(400).json({ error: 'Bank name is required' });
        if (!applicant) return res.status(400).json({ error: 'Applicant name is required' });
        if (!emp) return res.status(400).json({ error: 'Assigned employee is required' });
        const r = await sql`
          WITH nf AS (
            INSERT INTO files (bank_name, applicant_name, employee_id)
            SELECT ${bank}, ${applicant}, id
            FROM employees
            WHERE id = ${emp} AND active = TRUE
            RETURNING id, employee_id
          )
          INSERT INTO assignments (file_id, employee_id)
          SELECT id, employee_id FROM nf RETURNING file_id`;
        if (!r.length) return res.status(400).json({ error: 'Choose an active employee' });
        return res.json({ ok: true, sr_no: r[0].file_id });
      }

      if (b.action === 'reassign') {
        const file = parseInt(b.file_id, 10);
        const emp = parseInt(b.employee_id, 10);
        if (!file || !emp) return res.status(400).json({ error: 'Missing data' });
        const cur = await sql`SELECT employee_id FROM files WHERE id = ${file}`;
        if (!cur.length) return res.status(404).json({ error: 'File not found' });
        if (cur[0].employee_id === emp) return res.status(400).json({ error: 'Already assigned to this employee' });
        const employee = await sql`SELECT id FROM employees WHERE id = ${emp} AND active = TRUE`;
        if (!employee.length) return res.status(400).json({ error: 'Choose an active employee' });
        await sql`
          WITH u AS (UPDATE files SET employee_id = ${emp} WHERE id = ${file} RETURNING id)
          INSERT INTO assignments (file_id, employee_id) SELECT id, ${emp}::int FROM u`;
        return res.json({ ok: true });
      }

      if (b.action === 'addEmployee') {
        const name = (b.name || '').trim();
        if (!name) return res.status(400).json({ error: 'Name is required' });
        if (name.length > 120) return res.status(400).json({ error: 'Keep the employee name under 120 characters' });
        await sql`INSERT INTO employees (name, token) VALUES (${name}, ${randomUUID().replace(/-/g, '')})`;
        return res.json({ ok: true });
      }

      if (b.action === 'toggleEmployee') {
        const id = parseInt(b.id, 10);
        if (!id) return res.status(400).json({ error: 'Invalid employee' });
        const changed = await sql`UPDATE employees SET active = NOT active WHERE id = ${id} RETURNING id`;
        if (!changed.length) return res.status(404).json({ error: 'Employee not found' });
        return res.json({ ok: true });
      }

      return res.status(400).json({ error: 'Unknown action' });
    }

    res.status(405).json({ error: 'Method not allowed' });
  } catch (e) {
    console.error(e);
    res.status(500).json({ error: 'Server error' });
  }
}
