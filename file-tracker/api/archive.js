import ExcelJS from 'exceljs';
import JSZip from 'jszip';
import { sql, init } from '../lib/db.js';

const CONFIRMATION = 'download and clear';
const IST_OFFSET_MS = 330 * 60 * 1000;
const excelDate = value => value ? new Date(new Date(value).getTime() + IST_OFFSET_MS) : null;

function styleSheet(worksheet) {
  worksheet.views = [{ state: 'frozen', ySplit: 1 }];
  worksheet.autoFilter = {
    from: { row: 1, column: 1 },
    to: { row: 1, column: worksheet.columnCount }
  };
  const header = worksheet.getRow(1);
  header.height = 24;
  header.font = { bold: true, color: { argb: 'FFFFFFFF' } };
  header.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF087C72' } };
  header.alignment = { vertical: 'middle' };
  worksheet.eachRow((row, rowNumber) => {
    if (rowNumber > 1 && rowNumber % 2 === 0) {
      row.eachCell(cell => {
        cell.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FFF3F7F7' } };
      });
    }
    row.alignment = { vertical: 'top', wrapText: true };
  });
}

function addRows(workbook, name, columns, rows) {
  const sheet = workbook.addWorksheet(name);
  sheet.columns = columns;
  rows.forEach(row => sheet.addRow(row));
  styleSheet(sheet);
}

async function buildArchive() {
  const [files, updates, assignments, employees, snapshot] = await sql.transaction(tx => [
    tx`SELECT f.id AS sr_no, f.created_at, f.bank_name, f.applicant_name,
               COALESCE(e.name, '') AS employee_name,
               COALESCE((SELECT u.type FROM updates u WHERE u.file_id = f.id ORDER BY u.created_at DESC, u.id DESC LIMIT 1), '') AS latest_type
        FROM files f LEFT JOIN employees e ON e.id = f.employee_id ORDER BY f.id`,
    tx`SELECT u.id, u.file_id AS sr_no, f.bank_name, f.applicant_name, u.type, u.note,
               e.name AS updated_by, u.created_at
        FROM updates u JOIN files f ON f.id = u.file_id JOIN employees e ON e.id = u.employee_id
        ORDER BY u.created_at, u.id`,
    tx`SELECT a.id, a.file_id AS sr_no, f.bank_name, f.applicant_name,
               e.name AS assigned_to, a.assigned_at
        FROM assignments a JOIN files f ON f.id = a.file_id JOIN employees e ON e.id = a.employee_id
        ORDER BY a.assigned_at, a.id`,
    tx`SELECT e.id, e.name, e.active, e.created_at,
               COUNT(f.id)::int AS currently_assigned_files
        FROM employees e LEFT JOIN files f ON f.employee_id = e.id
        GROUP BY e.id ORDER BY e.name`,
    tx`SELECT md5(
          COALESCE((SELECT string_agg(row_to_json(x)::text, chr(10) ORDER BY x.id) FROM (SELECT * FROM files) x), '') || chr(30) ||
          COALESCE((SELECT string_agg(row_to_json(x)::text, chr(10) ORDER BY x.id) FROM (SELECT * FROM updates) x), '') || chr(30) ||
          COALESCE((SELECT string_agg(row_to_json(x)::text, chr(10) ORDER BY x.id) FROM (SELECT * FROM assignments) x), '')
        ) AS marker`
  ], { isolationLevel: 'RepeatableRead', readOnly: true });

  const updateCounts = new Map();
  updates.forEach(update => updateCounts.set(update.sr_no, (updateCounts.get(update.sr_no) || 0) + 1));
  const workbook = new ExcelJS.Workbook();
  workbook.creator = 'File Tracker';
  workbook.created = new Date();

  addRows(workbook, 'Files', [
    { header: 'Sr No', key: 'sr_no', width: 10 },
    { header: 'Created Date', key: 'created_at', width: 20, style: { numFmt: 'dd mmm yyyy hh:mm AM/PM' } },
    { header: 'Bank Name', key: 'bank_name', width: 25 },
    { header: 'Applicant Name', key: 'applicant_name', width: 27 },
    { header: 'Assigned Employee', key: 'employee_name', width: 24 },
    { header: 'Current Status', key: 'status', width: 16 },
    { header: 'Update Count', key: 'update_count', width: 14 }
  ], files.map(file => ({
    ...file,
    created_at: excelDate(file.created_at),
    status: file.latest_type === 'Query' ? 'Query' : file.latest_type === 'Report' ? 'Submitted' : 'Active',
    update_count: updateCounts.get(file.sr_no) || 0
  })));

  addRows(workbook, 'Updates', [
    { header: 'Update ID', key: 'id', width: 12 },
    { header: 'File Sr No', key: 'sr_no', width: 12 },
    { header: 'Bank Name', key: 'bank_name', width: 25 },
    { header: 'Applicant Name', key: 'applicant_name', width: 27 },
    { header: 'Update Type', key: 'type', width: 15 },
    { header: 'Note', key: 'note', width: 45 },
    { header: 'Updated By', key: 'updated_by', width: 24 },
    { header: 'Update Date', key: 'created_at', width: 22, style: { numFmt: 'dd mmm yyyy hh:mm AM/PM' } }
  ], updates.map(update => ({ ...update, note: update.note || '', created_at: excelDate(update.created_at) })));

  addRows(workbook, 'Assignment History', [
    { header: 'Assignment ID', key: 'id', width: 15 },
    { header: 'File Sr No', key: 'sr_no', width: 12 },
    { header: 'Bank Name', key: 'bank_name', width: 25 },
    { header: 'Applicant Name', key: 'applicant_name', width: 27 },
    { header: 'Assigned To', key: 'assigned_to', width: 24 },
    { header: 'Assigned Date', key: 'assigned_at', width: 22, style: { numFmt: 'dd mmm yyyy hh:mm AM/PM' } }
  ], assignments.map(assignment => ({ ...assignment, assigned_at: excelDate(assignment.assigned_at) })));

  addRows(workbook, 'Employees', [
    { header: 'Employee ID', key: 'id', width: 14 },
    { header: 'Employee Name', key: 'name', width: 28 },
    { header: 'Active', key: 'active', width: 12 },
    { header: 'Created Date', key: 'created_at', width: 22, style: { numFmt: 'dd mmm yyyy hh:mm AM/PM' } },
    { header: 'Currently Assigned Files', key: 'currently_assigned_files', width: 24 }
  ], employees.map(employee => ({ ...employee, active: employee.active ? 'Yes' : 'No', created_at: excelDate(employee.created_at) })));

  const workbookBuffer = await workbook.xlsx.writeBuffer();
  const zip = new JSZip();
  zip.file('file-tracker-complete.xlsx', workbookBuffer);
  zip.file('README.txt', `File Tracker complete archive\nCreated: ${new Date().toISOString()}\nFiles: ${files.length}\nUpdates: ${updates.length}\nAssignments: ${assignments.length}\nEmployees: ${employees.length}\n\nEmployee private-link tokens are intentionally excluded for security.\n`);
  return {
    buffer: await zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE' }),
    fileCount: files.length,
    snapshot: snapshot[0].marker
  };
}

export default async function handler(req, res) {
  try {
    res.setHeader('Cache-Control', 'no-store');
    await init();

    if (req.method === 'GET') {
      const archive = await buildArchive();
      const day = new Date().toISOString().slice(0, 10);
      res.setHeader('Content-Type', 'application/zip');
      res.setHeader('Content-Disposition', `attachment; filename="file-tracker-archive-${day}.zip"`);
      res.setHeader('Content-Length', archive.buffer.byteLength);
      res.setHeader('X-Archive-File-Count', String(archive.fileCount));
      res.setHeader('X-Archive-Snapshot', archive.snapshot);
      return res.status(200).send(archive.buffer);
    }

    if (req.method === 'POST') {
      const confirmation = String(req.body?.confirmation || '');
      const expectedCount = Number(req.body?.expected_file_count);
      const expectedSnapshot = String(req.body?.expected_snapshot || '');
      if (confirmation !== CONFIRMATION) return res.status(400).json({ error: `Type “${CONFIRMATION}” exactly` });
      if (!Number.isSafeInteger(expectedCount) || expectedCount < 0) return res.status(400).json({ error: 'Archive verification is missing' });
      if (!/^[a-f0-9]{32}$/.test(expectedSnapshot)) return res.status(400).json({ error: 'Archive snapshot verification is missing' });

      const results = await sql.transaction(tx => [
        tx`LOCK TABLE files, updates, assignments IN ACCESS EXCLUSIVE MODE`,
        tx`SELECT 1 / CASE WHEN md5(
              COALESCE((SELECT string_agg(row_to_json(x)::text, chr(10) ORDER BY x.id) FROM (SELECT * FROM files) x), '') || chr(30) ||
              COALESCE((SELECT string_agg(row_to_json(x)::text, chr(10) ORDER BY x.id) FROM (SELECT * FROM updates) x), '') || chr(30) ||
              COALESCE((SELECT string_agg(row_to_json(x)::text, chr(10) ORDER BY x.id) FROM (SELECT * FROM assignments) x), '')
            ) = ${expectedSnapshot} AND (SELECT COUNT(*) FROM files) = ${expectedCount} THEN 1 ELSE 0 END AS verified`,
        tx`DELETE FROM updates`,
        tx`DELETE FROM assignments`,
        tx`DELETE FROM files RETURNING id`
      ], { isolationLevel: 'Serializable' });
      const deletedFiles = results[4].length;
      return res.json({ ok: true, cleared_files: deletedFiles });
    }

    return res.status(405).json({ error: 'Method not allowed' });
  } catch (error) {
    console.error(error);
    if (error?.code === '22012') {
      return res.status(409).json({ error: 'Data changed after the archive was prepared. Nothing was cleared; download a new archive and try again.' });
    }
    return res.status(500).json({ error: 'The archive operation could not be completed. No partial clear was kept.' });
  }
}
