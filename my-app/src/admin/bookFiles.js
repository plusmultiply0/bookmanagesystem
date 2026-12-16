export const bookColumns = {
    name: '书名', isbn: 'ISBN', author: '作者', type: '分类', publish: '出版社',
    pubdate: '出版日期', price: '定价', number: '可借库存', intro: '内容简介',
};

function download(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
}

export async function saveRows(rows, fields, filename, format = 'xlsx') {
    if (format === 'json') {
        download(new Blob([JSON.stringify(rows, null, 2)], { type: 'application/json' }), filename + '.json');
        return;
    }
    const keys = Object.keys(fields);
    const cells = [Object.values(fields), ...rows.map(r => keys.map(k => r[k] ?? ''))];
    if (format === 'csv') {
        const quote = v => '"' + String(v).replace(/^[\s]*[=+@-]/, "'$&").replace(/"/g, '""') + '"';
        const csv = cells.map(row => row.map(quote).join(',')).join('\r\n');
        download(new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' }), filename + '.csv');
        return;
    }
    const { utils, write } = await import('xlsx');
    const workbook = utils.book_new();
    const sheet = utils.aoa_to_sheet(cells);
    sheet['!cols'] = keys.map(k => ({ wch: ['intro', 'reason', 'name', 'loan_id'].includes(k) ? 38 : 20 }));
    utils.book_append_sheet(workbook, sheet, '数据');
    download(new Blob([write(workbook, { bookType: 'xlsx', type: 'array' })]), filename + '.xlsx');
}

export async function parseBooks(file) {
    if (!file || file.size > 12 * 1024 * 1024) throw Error('请选择 12 MB 以内的书目文件');
    const ext = file.name.split('.').pop().toLowerCase();
    if (ext === 'json') {
        const rows = JSON.parse((await file.text()).replace(/^\uFEFF/, ''));
        if (!Array.isArray(rows)) throw Error('JSON 须为图书数组，请参考模板');
        return rows;
    }
    if (!['csv', 'xlsx'].includes(ext)) throw Error('请选择 XLSX、CSV 或 JSON 文件');
    const { read, utils, SSF } = await import('xlsx');
    const csv = ext === 'csv';
    const wb = read(csv ? (await file.text()).replace(/^\uFEFF/, '') : await file.arrayBuffer(), {
        type: csv ? 'string' : 'array', raw: true, cellNF: true, sheetRows: 2002, sheets: 0,
    });
    const sheet = wb.Sheets[wb.SheetNames[0]];
    if (!sheet?.['!ref'] || sheet['!fullref'] || utils.decode_range(sheet['!ref']).e.c > 200)
        throw Error('请检查首张工作表，单批最多 2000 条，尽量使用导入模板');
    // Excel 日期是序号，不经过本地时区或午夜舍入。
    for (const cell of Object.values(sheet)) {
        if (cell?.t !== 'n' || !cell.z || !SSF.is_date(cell.z)) continue;
        const date = SSF.parse_date_code(cell.v, { date1904: !!wb.Workbook?.WBProps?.date1904 });
        if (!date) throw Error('请检查 Excel 日期字段');
        const pad = n => String(n).padStart(2, '0');
        cell.t = 's';
        cell.v = [date.y, pad(date.m), pad(date.d)].join('-');
    }
    const [header, ...rows] = utils.sheet_to_json(sheet, { header: 1, blankrows: false, defval: '' });
    const fields = new Map(Object.entries(bookColumns).flatMap(([k, label]) => [[label, k], [k, k]]));
    fields.set('库存', 'number').set('价格', 'price').set('简介', 'intro');
    const keys = (header || []).map(label => fields.get(String(label).trim())).filter(Boolean);
    if (!['isbn', 'name', 'author', 'number'].every(k => keys.includes(k)) || new Set(keys).size !== keys.length)
        throw Error('请核对表头，书名、ISBN、作者和可借库存为必填列，每列只能出现一次');
    return rows.map(row => {
        const item = {};
        header.forEach((label, i) => {
            const field = fields.get(String(label).trim());
            const v = row[i];
            if (!field) return;
            item[field] = String(v ?? '').trim();
        });
        return item;
    });
}
