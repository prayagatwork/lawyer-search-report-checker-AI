import ExcelJS from 'exceljs';
import { sql } from '../lib/db.js';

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
  header.eachCell(cell => {
    cell.border = { bottom: { style: 'thin', color: { argb: 'FF06675F' } } };
  });
  worksheet.eachRow((row, rowNumber) => {
    if (rowNumber > 1 && rowNumber % 2 === 0) {
      row.eachCell(cell => {
        cell.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FFF3F7F7' } };
      });
    }
    row.alignment = { vertical: 'top', wrapText: true };
  });
}

export default async function handler(req, res) {
  try {
    res.setHeader('Cache-Control', 'no-store');
    if (req.method !== 'GET') return res.status(405).json({ error: 'Method not allowed' });

    const search = String(req.query.q || '').trim().toLowerCase();
    const month = String(req.query.month || '').trim();
    if (search.length > 120) return res.status(400).json({ error: 'Search is too long' });
    if (month && !/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) {
      return res.status(400).json({ error: 'Invalid month' });
    }
    const pattern = `%${search}%`;

    const files = await sql`
      SELECT
        f.id AS sr_no,
        f.created_at,
        f.bank_name,
        f.applicant_name,
        COALESCE(e.name, '') AS employee_name,
        COALESCE((
          SELECT json_agg(
            json_build_object(
              'type', u.type,
              'note', u.note,
              'by', e2.name,
              'at', u.created_at
            )
            ORDER BY u.created_at
          )
          FROM updates u
          JOIN employees e2 ON e2.id = u.employee_id
          WHERE u.file_id = f.id
        ), '[]'::json) AS updates
      FROM files f
      LEFT JOIN employees e ON e.id = f.employee_id
      WHERE (
        ${search} = ''
        OR lower(f.bank_name) LIKE ${pattern}
        OR lower(f.applicant_name) LIKE ${pattern}
        OR lower(COALESCE(e.name, '')) LIKE ${pattern}
      )
      AND (
        ${month} = ''
        OR to_char(f.created_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM') = ${month}
      )
      ORDER BY f.id DESC
    `;

    const workbook = new ExcelJS.Workbook();
    workbook.creator = 'File Tracker';
    workbook.created = new Date();
    workbook.modified = new Date();

    const fileSheet = workbook.addWorksheet('Files');
    fileSheet.columns = [
      { header: 'Sr No', key: 'sr_no', width: 10 },
      { header: 'Created Date', key: 'created_at', width: 18, style: { numFmt: 'dd mmm yyyy' } },
      { header: 'Bank Name', key: 'bank_name', width: 24 },
      { header: 'Applicant Name', key: 'applicant_name', width: 26 },
      { header: 'Assigned Employee', key: 'employee_name', width: 24 },
      { header: 'Updates', key: 'update_count', width: 12 },
      { header: 'Latest Type', key: 'latest_type', width: 14 },
      { header: 'Latest Note', key: 'latest_note', width: 42 },
      { header: 'Latest Updated By', key: 'latest_by', width: 22 },
      { header: 'Latest Update Date', key: 'latest_at', width: 22, style: { numFmt: 'dd mmm yyyy hh:mm AM/PM' } }
    ];

    files.forEach(file => {
      const updates = Array.isArray(file.updates) ? file.updates : [];
      const latest = updates.at(-1);
      fileSheet.addRow({
        sr_no: file.sr_no,
        created_at: excelDate(file.created_at),
        bank_name: file.bank_name,
        applicant_name: file.applicant_name,
        employee_name: file.employee_name,
        update_count: updates.length,
        latest_type: latest?.type || '',
        latest_note: latest?.note || '',
        latest_by: latest?.by || '',
        latest_at: excelDate(latest?.at)
      });
    });
    styleSheet(fileSheet);

    const updateSheet = workbook.addWorksheet('Updates');
    updateSheet.columns = [
      { header: 'File Sr No', key: 'sr_no', width: 12 },
      { header: 'Bank Name', key: 'bank_name', width: 24 },
      { header: 'Applicant Name', key: 'applicant_name', width: 26 },
      { header: 'Assigned Employee', key: 'employee_name', width: 24 },
      { header: 'Update Type', key: 'type', width: 14 },
      { header: 'Note', key: 'note', width: 44 },
      { header: 'Updated By', key: 'by', width: 22 },
      { header: 'Update Date', key: 'at', width: 22, style: { numFmt: 'dd mmm yyyy hh:mm AM/PM' } }
    ];
    files.forEach(file => {
      const updates = Array.isArray(file.updates) ? file.updates : [];
      updates.forEach(update => updateSheet.addRow({
        sr_no: file.sr_no,
        bank_name: file.bank_name,
        applicant_name: file.applicant_name,
        employee_name: file.employee_name,
        type: update.type,
        note: update.note || '',
        by: update.by,
        at: excelDate(update.at)
      }));
    });
    styleSheet(updateSheet);

    const buffer = await workbook.xlsx.writeBuffer();
    const suffix = month || 'all-months';
    res.setHeader('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
    res.setHeader('Content-Disposition', `attachment; filename="file-tracker-${suffix}.xlsx"`);
    res.setHeader('Content-Length', buffer.byteLength);
    return res.status(200).send(Buffer.from(buffer));
  } catch (error) {
    console.error(error);
    return res.status(500).json({ error: 'Could not create the Excel file' });
  }
}
