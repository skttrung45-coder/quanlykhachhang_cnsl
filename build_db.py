import os
import re
import sys
import json
import sqlite3
import time
import threading

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data.db')
DATA_JSON_PATH = os.path.join(BASE_DIR, 'data.json')
INPUT_DIR = os.path.join(BASE_DIR, 'input')

EXCEL_EXTS = ('.xlsb', '.xlsx', '.xls')
TEXT_COLS = ['donVi', 'maKhachHang', 'tenKhachHang', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia']
NUM_COLS = ['tieuThu', 'thanhTien', 'phiVAT', 'phiBVMT', 'phiDuyTriDauNoi', 'tongTien']
REQ_COLS = ['donVi', 'maKhachHang', 'tenKhachHang', 'nam', 'thang', 'maTuyenDoc', 'maPhamVi',
            'mucDich', 'maDoiTuongGia'] + NUM_COLS

# Khoá ghi dùng chung: đảm bảo chỉ một tiến trình (đồng bộ / upload) ghi vào SQLite tại một thời điểm
DB_WRITE_LOCK = threading.Lock()

# Bảng ánh xạ tên cột Excel (chữ thường) -> tên cột chuẩn trong SQLite
COLUMN_ALIASES = {
    'donVi': ['donvi', 'đơn vị', 'đv'],
    'maKhachHang': ['makhachhang', 'mã khách hàng', 'mã kh', 'ma_kh'],
    'tenKhachHang': ['tenkhachhang', 'tên khách hàng', 'tên kh', 'ten_kh'],
    'nam': ['nam', 'năm'],
    'thang': ['thang', 'tháng'],
    'maTuyenDoc': ['matuyendoc', 'mã tuyến đọc', 'mã tuyến', 'tuyến đọc', 'tuyen', 'tuyến'],
    'maPhamVi': ['maphamvi', 'mã phạm vi', 'phạm vi'],
    'mucDich': ['mucdich', 'mục đích sd', 'mục đích sử dụng', 'mục đích'],
    'maDoiTuongGia': ['madoituonggia', 'mã đối tượng giá', 'đối tượng giá', 'mức giá'],
    'tieuThu': ['tieuthu', 'tiêu thụ', 'sản lượng', 'sl'],
    'thanhTien': ['thanhtien', 'thành tiền'],
    'phiVAT': ['phivat', 'phí vat', 'vat'],
    'phiBVMT': ['phibvmt', 'phí bvmt', 'bvmt', 'phí bảo vệ môi trường'],
    'phiDuyTriDauNoi': ['phiduytridaunoi', 'phí duy trì đấu nối'],
    'tongTien': ['tongtien', 'tổng tiền', 'tổng cộng'],
}
_ALIAS_LOOKUP = {alias: std for std, aliases in COLUMN_ALIASES.items() for alias in aliases}


def init_db(conn):
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS water_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            donVi TEXT,
            maKhachHang TEXT,
            tenKhachHang TEXT,
            nam INTEGER,
            thang INTEGER,
            maTuyenDoc TEXT,
            maPhamVi TEXT,
            mucDich TEXT,
            maDoiTuongGia TEXT,
            tieuThu REAL DEFAULT 0,
            thanhTien REAL DEFAULT 0,
            phiVAT REAL DEFAULT 0,
            phiBVMT REAL DEFAULT 0,
            phiDuyTriDauNoi REAL DEFAULT 0,
            tongTien REAL DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS _sync_meta (
            file_path TEXT PRIMARY KEY,
            mtime REAL,
            file_size INTEGER DEFAULT 0,
            row_count INTEGER,
            imported_at TEXT
        )
    ''')
    
    # Check and migrate file_size column if missing in older schema
    try:
        cursor.execute("PRAGMA table_info(_sync_meta)")
        cols = [c[1] for c in cursor.fetchall()]
        if 'file_size' not in cols:
            cursor.execute("ALTER TABLE _sync_meta ADD COLUMN file_size INTEGER DEFAULT 0")
    except Exception as e:
        print(f"[!] Canh bao cap nhat schema _sync_meta: {e}")

    cursor.execute('CREATE INDEX IF NOT EXISTS idx_nam_thang_donvi ON water_data(nam, thang, donVi)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_nam_thang_makh ON water_data(nam, thang, maKhachHang)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_nam_desc_thang_desc_makh_asc ON water_data(nam DESC, thang DESC, maKhachHang ASC)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_makhachhang ON water_data(maKhachHang)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_matuyendoc ON water_data(maTuyenDoc)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_mucdich ON water_data(mucDich)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_madoituong ON water_data(maDoiTuongGia)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_maphamvi ON water_data(maPhamVi)')

    # Bảng tổng hợp đa chiều (Pre-aggregated Cube Table) - tăng tốc truy vấn KPI & Phân nhóm > 300x
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS water_cube (
            nam INTEGER,
            thang INTEGER,
            donVi TEXT,
            maTuyenDoc TEXT,
            maPhamVi TEXT,
            mucDich TEXT,
            maDoiTuongGia TEXT,
            soHoaDon INTEGER,
            soKhachHang INTEGER,
            tieuThu REAL DEFAULT 0,
            thanhTien REAL DEFAULT 0,
            phiVAT REAL DEFAULT 0,
            phiBVMT REAL DEFAULT 0,
            phiDuyTriDauNoi REAL DEFAULT 0,
            tongTien REAL DEFAULT 0
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cube_nam_thang ON water_cube(nam, thang)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cube_donvi ON water_cube(donVi)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cube_tuyen ON water_cube(maTuyenDoc)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cube_mucdich ON water_cube(mucDich)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cube_doituong ON water_cube(maDoiTuongGia)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_cube_phamvi ON water_cube(maPhamVi)')
    conn.commit()


def sync_cube_for_periods(conn, periods=None):
    """Cập nhật bảng water_cube: nếu periods=None thì tính lại toàn bộ, nếu có periods thì cập nhật vi sai."""
    cursor = conn.cursor()
    if periods is None:
        cursor.execute("DELETE FROM water_cube")
        cursor.execute("""
            INSERT INTO water_cube (
                nam, thang, donVi, maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                soHoaDon, soKhachHang, tieuThu, thanhTien, phiVAT, phiBVMT, phiDuyTriDauNoi, tongTien
            )
            SELECT 
                nam, thang, UPPER(TRIM(donVi)) as donVi, maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                COUNT(1) as soHoaDon,
                COUNT(DISTINCT maKhachHang) as soKhachHang,
                SUM(tieuThu) as tieuThu,
                SUM(thanhTien) as thanhTien,
                SUM(phiVAT) as phiVAT,
                SUM(phiBVMT) as phiBVMT,
                SUM(phiDuyTriDauNoi) as phiDuyTriDauNoi,
                SUM(tongTien) as tongTien
            FROM water_data
            GROUP BY nam, thang, UPPER(TRIM(donVi)), maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia
        """)
    else:
        for y, m in periods:
            cursor.execute("DELETE FROM water_cube WHERE nam = ? AND thang = ?", (y, m))
            cursor.execute("""
                INSERT INTO water_cube (
                    nam, thang, donVi, maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                    soHoaDon, soKhachHang, tieuThu, thanhTien, phiVAT, phiBVMT, phiDuyTriDauNoi, tongTien
                )
                SELECT 
                    nam, thang, UPPER(TRIM(donVi)) as donVi, maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                    COUNT(1) as soHoaDon,
                    COUNT(DISTINCT maKhachHang) as soKhachHang,
                    SUM(tieuThu) as tieuThu,
                    SUM(thanhTien) as thanhTien,
                    SUM(phiVAT) as phiVAT,
                    SUM(phiBVMT) as phiBVMT,
                    SUM(phiDuyTriDauNoi) as phiDuyTriDauNoi,
                    SUM(tongTien) as tongTien
                FROM water_data
                WHERE nam = ? AND thang = ?
                GROUP BY nam, thang, UPPER(TRIM(donVi)), maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia
            """, (y, m))
    conn.commit()


def import_from_json(conn, json_path):
    print(f"[*] Đang đọc dữ liệu từ {json_path}...")
    t0 = time.time()
    
    with open(json_path, 'r', encoding='utf-8') as f:
        records = json.load(f)
        
    print(f"[*] Đã đọc {len(records):,} bản ghi từ JSON trong {time.time() - t0:.2f}s. Đang nạp vào SQLite...")
    t1 = time.time()
    
    cursor = conn.cursor()
    cursor.execute("PRAGMA synchronous = OFF")
    cursor.execute("PRAGMA journal_mode = MEMORY")
    cursor.execute("PRAGMA cache_size = 100000")
    
    cursor.execute("DELETE FROM water_data")
    
    batch_size = 50000
    rows = []
    inserted = 0
    
    for r in records:
        rows.append((
            (r.get('donVi') or '').strip().upper(),
            (r.get('maKhachHang') or '').strip(),
            (r.get('tenKhachHang') or '').strip(),
            int(r.get('nam') or 0),
            int(r.get('thang') or 0),
            (r.get('maTuyenDoc') or '').strip(),
            (r.get('maPhamVi') or '').strip(),
            (r.get('mucDich') or '').strip(),
            (r.get('maDoiTuongGia') or '').strip(),
            float(r.get('tieuThu') or 0.0),
            float(r.get('thanhTien') or 0.0),
            float(r.get('phiVAT') or 0.0),
            float(r.get('phiBVMT') or 0.0),
            float(r.get('phiDuyTriDauNoi') or 0.0),
            float(r.get('tongTien') or 0.0)
        ))
        
        if len(rows) >= batch_size:
            cursor.executemany('''
                INSERT INTO water_data (
                    donVi, maKhachHang, tenKhachHang, nam, thang,
                    maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                    tieuThu, thanhTien, phiVAT, phiBVMT, phiDuyTriDauNoi, tongTien
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', rows)
            inserted += len(rows)
            print(f"  -> Đã chèn {inserted:,} / {len(records):,} dòng...")
            rows = []
            
    if rows:
        cursor.executemany('''
            INSERT INTO water_data (
                donVi, maKhachHang, tenKhachHang, nam, thang,
                maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                tieuThu, thanhTien, phiVAT, phiBVMT, phiDuyTriDauNoi, tongTien
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', rows)
        inserted += len(rows)
        
    conn.commit()
    print(f"[+] Hoàn tất nạp {inserted:,} bản ghi vào SQLite trong {time.time() - t1:.2f}s!")
    
    # Tạo lại chỉ mục
    print("[*] Đang tối ưu hoá cơ sở dữ liệu và chỉ mục (ANALYZE)...")
    cursor.execute("ANALYZE")
    conn.commit()
    print(f"[+] Kích thước file data.db: {os.path.getsize(DB_PATH) / (1024*1024):.2f} MB")


# ==========================================================
# CHUYỂN ĐỔI FILE EXCEL (.xlsb/.xlsx/.xls) -> SQLITE
# ==========================================================

def extract_period_from_path(rel_path):
    """Đoán năm/tháng từ đường dẫn, ví dụ '2026/09.xlsb' hoặc '2021/1_rutgon_converted.xlsb' -> (2026, 9)."""
    normalized = (rel_path or '').replace('\\', '/')
    year_match = re.search(r'(?:^|/)(20\d\d)(?:/|_|-|\b)', normalized) or re.search(r'\b(20\d\d)\b', normalized)
    year = int(year_match.group(1)) if year_match else 0
    basename = os.path.basename(normalized)
    month_match = re.search(r'(?:^|[^\d])(\d{1,2})\.(?:xls|xlsx|xlsb)$', basename, re.IGNORECASE)
    month = int(month_match.group(1)) if month_match else 0
    if not (1 <= month <= 12):
        leading_match = re.match(r'^(\d{1,2})(?:[_\-\s.]|$)', basename)
        month = int(leading_match.group(1)) if leading_match else 0
    if not (1 <= month <= 12):
        month = 0
    return year, month


def _has_calamine():
    try:
        import python_calamine  # noqa: F401
        return True
    except ImportError:
        return False


def read_excel_normalized(full_path, forced_year=0, forced_month=0):
    """Đọc file Excel và chuẩn hoá về đúng 15 cột của bảng water_data với kiểu dữ liệu thống nhất."""
    import pandas as pd

    lower = full_path.lower()
    df = None
    if _has_calamine():
        try:
            df = pd.read_excel(full_path, engine='calamine')
        except Exception as e:
            print(f"[!] calamine đọc {full_path} lỗi ({e}), chuyển sang engine dự phòng...")
    if df is None:
        engine = 'pyxlsb' if lower.endswith('.xlsb') else None
        df = pd.read_excel(full_path, engine=engine)

    # Chuẩn hoá tên cột
    rename_map = {}
    for col in df.columns:
        std = _ALIAS_LOOKUP.get(str(col).strip().lower())
        if std:
            rename_map[col] = std
    df = df.rename(columns=rename_map)
    df = df.loc[:, ~df.columns.duplicated()]

    for c in REQ_COLS:
        if c not in df.columns:
            df[c] = None
    df = df[REQ_COLS].copy()

    # Cột văn bản: bỏ NaN, cắt khoảng trắng, bỏ đuôi '.0' do Excel lưu số
    for c in TEXT_COLS:
        s = df[c].astype(object).where(df[c].notna(), '')
        s = s.astype(str).str.strip().str.replace(r'^(\d+)\.0$', r'\1', regex=True)
        df[c] = s.replace({'nan': '', 'NaN': '', 'None': '', 'NONE': '', 'NAN': ''})
    df['donVi'] = df['donVi'].str.upper()

    # Năm / tháng: ưu tiên dữ liệu trong file, thiếu thì lấy từ tên file
    nam = pd.to_numeric(df['nam'], errors='coerce').fillna(0).astype(int)
    thang = pd.to_numeric(df['thang'], errors='coerce').fillna(0).astype(int)
    df['nam'] = nam.where(nam > 0, int(forced_year or 0))
    df['thang'] = thang.where((thang >= 1) & (thang <= 12), int(forced_month or 0))

    for c in NUM_COLS:
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0.0).astype(float)

    # Bỏ các dòng trống hoàn toàn (thường là dòng thừa cuối sheet)
    has_text = (df['donVi'] != '') | (df['maKhachHang'] != '') | (df['tenKhachHang'] != '')
    has_value = (df['tieuThu'] != 0) | (df['tongTien'] != 0)
    df = df[has_text | has_value].reset_index(drop=True)
    return df


def get_periods(df):
    """Danh sách (năm, tháng) hợp lệ có trong DataFrame."""
    pairs = df.loc[(df['nam'] > 0) & (df['thang'] > 0), ['nam', 'thang']].drop_duplicates()
    return sorted((int(y), int(m)) for y, m in pairs.itertuples(index=False))


def import_dataframe(conn, df, rel_path, mtime, file_size):
    """Thay thế toàn bộ dữ liệu của các kỳ (năm/tháng) có trong df bằng dữ liệu mới. Không tự commit khi lỗi."""
    cursor = conn.cursor()
    periods = get_periods(df)
    try:
        for y, m in periods:
            cursor.execute("DELETE FROM water_data WHERE nam = ? AND thang = ?", (y, m))
        df.to_sql('water_data', conn, if_exists='append', index=False, chunksize=20000)
        cursor.execute("""
            INSERT OR REPLACE INTO _sync_meta (file_path, mtime, file_size, row_count, imported_at)
            VALUES (?, ?, ?, ?, datetime('now', 'localtime'))
        """, (rel_path, mtime, file_size, len(df)))
        conn.commit()
        # Đồng bộ vi sai bảng water_cube cho các kỳ tương ứng (cực nhanh ~0.1s)
        sync_cube_for_periods(conn, periods)
    except Exception:
        conn.rollback()
        raise
    return periods


def scan_input_files():
    """Quét thư mục input/, trả về list (rel_path, full_path, mtime, file_size) đã sắp xếp."""
    file_list = []
    if not os.path.exists(INPUT_DIR):
        return file_list
    for root, dirs, files in os.walk(INPUT_DIR):
        dirs[:] = [d for d in dirs if not d.startswith(('.', '_'))]
        for file in files:
            if file.lower().endswith(EXCEL_EXTS) and not file.startswith('~$'):
                rel_dir = os.path.relpath(root, INPUT_DIR)
                rel_path = file if rel_dir == '.' else os.path.join(rel_dir, file).replace('\\', '/')
                full_path = os.path.join(root, file)
                file_list.append((rel_path, full_path, os.path.getmtime(full_path), os.path.getsize(full_path)))
    file_list.sort(key=lambda x: x[0])
    return file_list


def write_list_json(file_list=None):
    if file_list is None:
        file_list = scan_input_files()
    list_json_path = os.path.join(INPUT_DIR, 'list.json')
    try:
        os.makedirs(INPUT_DIR, exist_ok=True)
        with open(list_json_path, 'w', encoding='utf-8') as f:
            json.dump([x[0] for x in file_list], f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[!] Lỗi ghi input/list.json: {e}")


def finalize_after_import(conn):
    """Chạy sau khi có dữ liệu mới: đảm bảo water_cube đầy đủ + tối ưu chỉ mục + xoá cache của web server."""
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(1) FROM water_cube")
    cube_count = cursor.fetchone()[0]
    if cube_count == 0:
        sync_cube_for_periods(conn)
    cursor.execute("ANALYZE")
    conn.commit()
    try:
        import db_engine
        db_engine.clear_cache()
    except Exception:
        pass


def sync_input_folder(conn, force=False):
    init_db(conn)
    cursor = conn.cursor()

    if not os.path.exists(INPUT_DIR):
        print(f"[!] Thư mục {INPUT_DIR} không tồn tại.")
        return 0

    file_list = scan_input_files()
    write_list_json(file_list)

    # Check existing _sync_meta
    cursor.execute("SELECT file_path, mtime, file_size, row_count FROM _sync_meta")
    synced_meta = {}
    for r in cursor.fetchall():
        synced_meta[r[0]] = {
            'mtime': r[1],
            'file_size': r[2] if r[2] is not None else 0,
            'row_count': r[3] if r[3] is not None else 0
        }

    # Check existing distinct nam, thang in water_data
    cursor.execute("SELECT nam, thang, COUNT(*) FROM water_data GROUP BY nam, thang")
    db_counts = {(r[0], r[1]): r[2] for r in cursor.fetchall()}

    new_synced = 0
    for rel_path, full_path, mtime, file_size in file_list:
        forced_year, forced_month = extract_period_from_path(rel_path)
        meta = synced_meta.get(rel_path)

        needs_sync = False
        reason = ""
        if force:
            needs_sync = True
            reason = "buộc đồng bộ (--force)"
        elif not meta:
            needs_sync = True
            reason = "file mới chưa có trong _sync_meta"
        elif meta.get('row_count', 0) <= 0:
            needs_sync = True
            reason = "file chưa có dữ liệu hợp lệ (row_count = 0)"
        elif forced_year > 0 and forced_month > 0 and db_counts.get((forced_year, forced_month), 0) <= 0:
            needs_sync = True
            reason = f"chưa có dữ liệu tháng {forced_month}/{forced_year} trong database"
        elif abs(mtime - meta.get('mtime', 0)) > 0.001:
            needs_sync = True
            reason = "file đã thay đổi (thời gian sửa đổi mới)"
        elif file_size != meta.get('file_size', 0):
            needs_sync = True
            reason = f"kích thước file thay đổi (cũ: {meta.get('file_size')}, mới: {file_size})"

        if needs_sync:
            print(f"[*] Phát hiện file cần đồng bộ ({reason}): {rel_path}. Đang nạp vào SQLite...")
            try:
                df = read_excel_normalized(full_path, forced_year, forced_month)
                import_dataframe(conn, df, rel_path, mtime, file_size)
                print(f"[+] Đã đồng bộ thành công {len(df):,} dòng từ file {rel_path}!")
                new_synced += 1
            except Exception as ex:
                import traceback
                print(f"[!] Lỗi khi đồng bộ file {rel_path}: {ex}")
                traceback.print_exc()

    if new_synced > 0:
        finalize_after_import(conn)
        print(f"[+] Hoàn tất đồng bộ {new_synced} file mới/cập nhật vào SQLite!")

    return new_synced


def _safe_filename(name):
    name = os.path.basename((name or '').replace('\\', '/'))
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')
    return name or 'upload.xlsb'


def import_uploaded_file(conn, temp_path, original_name, override_year=0, override_month=0):
    """
    Nạp một file Excel được tải lên từ web:
      1. Đọc & chuẩn hoá dữ liệu, xác định năm/tháng (cột nam/thang -> tên file -> giá trị chọn trên web)
      2. Lưu file vào input/<năm>/<tháng>.<ext> (ghi đè nếu đã có)
      3. Thay thế dữ liệu kỳ tương ứng trong SQLite
    """
    init_db(conn)
    safe_name = _safe_filename(original_name)
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in EXCEL_EXTS:
        raise ValueError(f"Định dạng không hỗ trợ: {ext or '(không có)'}. Chỉ nhận .xlsb, .xlsx, .xls")

    name_year, name_month = extract_period_from_path(safe_name)
    forced_year = int(override_year or 0) or name_year
    forced_month = int(override_month or 0) or name_month

    df = read_excel_normalized(temp_path, forced_year, forced_month)
    if df.empty:
        raise ValueError("File không có dòng dữ liệu hợp lệ.")
    if override_year:
        df['nam'] = int(override_year)
    if override_month:
        df['thang'] = int(override_month)

    periods = get_periods(df)
    if not periods:
        raise ValueError("Không xác định được Năm/Tháng. Hãy đặt tên file dạng 2026_10.xlsb hoặc chọn Năm/Tháng trước khi nạp.")

    years = sorted({y for y, _ in periods})
    if len(periods) == 1:
        y, m = periods[0]
        rel_path = f"{y}/{m:02d}{ext}"
    elif len(years) == 1:
        rel_path = f"{years[0]}/{safe_name}"
    else:
        rel_path = f"uploads/{safe_name}"

    dest_path = os.path.join(INPUT_DIR, *rel_path.split('/'))
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    replaced = os.path.exists(dest_path)

    # Gỡ các file cùng kỳ nhưng khác đuôi (vd: 09.xlsx khi nạp 09.xlsb) để tránh dữ liệu chồng chéo
    stem = os.path.splitext(dest_path)[0]
    cursor = conn.cursor()
    for other_ext in EXCEL_EXTS:
        other_path = stem + other_ext
        if other_ext != ext and os.path.exists(other_path):
            os.remove(other_path)
            other_rel = os.path.splitext(rel_path)[0] + other_ext
            cursor.execute("DELETE FROM _sync_meta WHERE file_path = ?", (other_rel,))
            replaced = True

    import shutil
    shutil.move(temp_path, dest_path)
    mtime = os.path.getmtime(dest_path)
    file_size = os.path.getsize(dest_path)

    import_dataframe(conn, df, rel_path, mtime, file_size)
    write_list_json()

    return {
        'relPath': rel_path,
        'rows': int(len(df)),
        'periods': [{'nam': y, 'thang': m} for y, m in periods],
        'replaced': replaced,
    }


def rebuild_from_input(conn):
    """Chuyển đổi toàn bộ file Excel trong input/ thành SQLite (xoá dữ liệu cũ và nạp lại từ đầu)."""
    files = scan_input_files()
    if not files:
        return False
    print(f"[*] Đang chuyển đổi {len(files)} file Excel trong input/ sang SQLite data.db...")
    t0 = time.time()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM water_data")
    cursor.execute("DELETE FROM water_cube")
    cursor.execute("DELETE FROM _sync_meta")
    conn.commit()
    synced = sync_input_folder(conn, force=True)
    print("[*] Đang thu gọn file database (VACUUM)...")
    conn.execute("VACUUM")
    count = conn.execute("SELECT COUNT(*) FROM water_data").fetchone()[0]
    print(f"[+] Đã chuyển đổi {synced}/{len(files)} file -> {count:,} dòng trong {time.time() - t0:.1f}s "
          f"({os.path.getsize(DB_PATH) / (1024*1024):.2f} MB)")
    return True


def main():
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM water_data")
        count = cursor.fetchone()[0]

        if '--from-json' in sys.argv and os.path.exists(DATA_JSON_PATH):
            # Chế độ cũ: nạp từ data.json
            import_from_json(conn, DATA_JSON_PATH)
        elif '--rebuild' in sys.argv or '--force' in sys.argv or count == 0:
            # Chuyển đổi toàn bộ thư mục input/ sang SQLite
            if not rebuild_from_input(conn) and os.path.exists(DATA_JSON_PATH):
                print("[i] Thư mục input/ trống, dùng data.json thay thế...")
                import_from_json(conn, DATA_JSON_PATH)
            return
        else:
            print(f"[i] Cơ sở dữ liệu SQLite data.db đã có {count:,} bản ghi.")

        # Tự động đồng bộ các file Excel mới/đã thay đổi trong input/
        resync = '--resync' in sys.argv
        sync_input_folder(conn, force=resync)
    finally:
        conn.close()

if __name__ == '__main__':
    main()

