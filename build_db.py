import os
import sys
import json
import sqlite3
import time

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')


DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.db')
DATA_JSON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.json')
INPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'input')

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
            row_count INTEGER,
            imported_at TEXT
        )
    ''')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_nam_thang_donvi ON water_data(nam, thang, donVi)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_nam_thang_makh ON water_data(nam, thang, maKhachHang)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_makhachhang ON water_data(maKhachHang)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_matuyendoc ON water_data(maTuyenDoc)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_mucdich ON water_data(mucDich)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_madoituong ON water_data(maDoiTuongGia)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_maphamvi ON water_data(maPhamVi)')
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

def sync_input_folder(conn):
    cursor = conn.cursor()
    init_db(conn)
    
    file_list = []
    if not os.path.exists(INPUT_DIR):
        print(f"[!] Thư mục {INPUT_DIR} không tồn tại.")
        return 0
        
    for root, dirs, files in os.walk(INPUT_DIR):
        for file in files:
            if file.endswith(('.xlsb', '.xlsx', '.xls')):
                rel_dir = os.path.relpath(root, INPUT_DIR)
                rel_path = file if rel_dir == '.' else os.path.join(rel_dir, file).replace('\\', '/')
                full_path = os.path.join(root, file)
                mtime = os.path.getmtime(full_path)
                file_list.append((rel_path, full_path, mtime))
                
    file_list.sort(key=lambda x: x[0])
    
    # Update input/list.json
    list_json_path = os.path.join(INPUT_DIR, 'list.json')
    try:
        with open(list_json_path, 'w', encoding='utf-8') as f:
            json.dump([x[0] for x in file_list], f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[!] Lỗi ghi input/list.json: {e}")
        
    # Check _sync_meta
    cursor.execute("SELECT file_path, mtime FROM _sync_meta")
    synced_files = {r[0]: r[1] for r in cursor.fetchall()}
    
    # If _sync_meta is empty but water_data has records (from initial JSON import),
    # populate _sync_meta so it doesn't duplicate existing files!
    cursor.execute("SELECT COUNT(*) FROM water_data")
    existing_count = cursor.fetchone()[0]
    if len(synced_files) == 0 and existing_count > 0:
        for rel_path, full_path, mtime in file_list:
            cursor.execute("INSERT OR REPLACE INTO _sync_meta (file_path, mtime, row_count, imported_at) VALUES (?, ?, ?, datetime('now'))",
                           (rel_path, mtime, 0))
        conn.commit()
        print(f"[i] Đã khởi tạo danh sách đồng bộ _sync_meta cho {len(file_list)} file Excel hiện có.")
        return 0

    new_synced = 0
    for rel_path, full_path, mtime in file_list:
        if rel_path not in synced_files or mtime > synced_files[rel_path]:
            print(f"[*] Phát hiện file Excel mới/cập nhật: {rel_path}. Đang nạp vào SQLite...")
            try:
                import pandas as pd
                engine = 'pyxlsb' if rel_path.endswith('.xlsb') else None
                df = pd.read_excel(full_path, engine=engine)
                
                # Normalize column names
                rename_map = {}
                for col in df.columns:
                    col_lower = str(col).strip().lower()
                    if col_lower in ['donvi', 'đơn vị', 'đv']: rename_map[col] = 'donVi'
                    elif col_lower in ['makhachhang', 'mã khách hàng', 'mã kh', 'ma_kh']: rename_map[col] = 'maKhachHang'
                    elif col_lower in ['tenkhachhang', 'tên khách hàng', 'tên kh', 'ten_kh']: rename_map[col] = 'tenKhachHang'
                    elif col_lower in ['nam', 'năm']: rename_map[col] = 'nam'
                    elif col_lower in ['thang', 'tháng']: rename_map[col] = 'thang'
                    elif col_lower in ['matuyendoc', 'mã tuyến đọc', 'mã tuyến', 'tuyến đọc']: rename_map[col] = 'maTuyenDoc'
                    elif col_lower in ['maphamvi', 'mã phạm vi', 'phạm vi']: rename_map[col] = 'maPhamVi'
                    elif col_lower in ['mucdich', 'mục đích sd', 'mục đích sử dụng', 'mục đích']: rename_map[col] = 'mucDich'
                    elif col_lower in ['madoituonggia', 'mã đối tượng giá', 'đối tượng giá', 'mức giá']: rename_map[col] = 'maDoiTuongGia'
                    elif col_lower in ['tieuthu', 'tiêu thụ', 'sản lượng', 'sl']: rename_map[col] = 'tieuThu'
                    elif col_lower in ['thanhtien', 'thành tiền']: rename_map[col] = 'thanhTien'
                    elif col_lower in ['phivat', 'phí vat', 'vat']: rename_map[col] = 'phiVAT'
                    elif col_lower in ['phibvmt', 'phí bvmt', 'bvmt', 'phí bảo vệ môi trường']: rename_map[col] = 'phiBVMT'
                    elif col_lower in ['phiduytridaunoi', 'phí duy trì đấu nối']: rename_map[col] = 'phiDuyTriDauNoi'
                    elif col_lower in ['tongtien', 'tổng tiền', 'tổng cộng']: rename_map[col] = 'tongTien'
                    
                df = df.rename(columns=rename_map)
                
                # Extract year/month from path if missing
                import re
                year_match = re.search(r'(?:^|/)(20\d\d)(?:/|_|-|\b)', rel_path.replace('\\', '/'))
                forced_year = int(year_match.group(1)) if year_match else 0
                month_match = re.search(r'(?:^|[^\d])(\d{1,2})\.(?:xls|xlsx|xlsb)$', os.path.basename(rel_path), re.IGNORECASE)
                forced_month = int(month_match.group(1)) if month_match else 0
                
                if 'nam' not in df.columns or df['nam'].isnull().all():
                    df['nam'] = forced_year
                if 'thang' not in df.columns or df['thang'].isnull().all():
                    df['thang'] = forced_month
                    
                # Clean and ensure required columns
                req_cols = ['donVi', 'maKhachHang', 'tenKhachHang', 'nam', 'thang', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'tieuThu', 'thanhTien', 'phiVAT', 'phiBVMT', 'phiDuyTriDauNoi', 'tongTien']
                for c in req_cols:
                    if c not in df.columns:
                        df[c] = 0.0 if c in ['tieuThu', 'thanhTien', 'phiVAT', 'phiBVMT', 'phiDuyTriDauNoi', 'tongTien'] else (forced_year if c == 'nam' else (forced_month if c == 'thang' else ''))
                        
                df = df[req_cols].fillna({'donVi': '', 'maKhachHang': '', 'tenKhachHang': '', 'maTuyenDoc': '', 'maPhamVi': '', 'mucDich': '', 'maDoiTuongGia': '', 'tieuThu': 0, 'thanhTien': 0, 'phiVAT': 0, 'phiBVMT': 0, 'phiDuyTriDauNoi': 0, 'tongTien': 0, 'nam': forced_year, 'thang': forced_month})
                
                # Delete old records of this year/month if re-syncing
                years_in_df = df['nam'].unique()
                months_in_df = df['thang'].unique()
                for y in years_in_df:
                    for m in months_in_df:
                        cursor.execute("DELETE FROM water_data WHERE nam = ? AND thang = ?", (int(y), int(m)))
                        
                # Insert new records
                df.to_sql('water_data', conn, if_exists='append', index=False)
                cursor.execute("INSERT OR REPLACE INTO _sync_meta (file_path, mtime, row_count, imported_at) VALUES (?, ?, ?, datetime('now'))",
                               (rel_path, mtime, len(df)))
                conn.commit()
                print(f"[+] Đã đồng bộ thành công {len(df):,} dòng từ file {rel_path}!")
                new_synced += 1
            except Exception as ex:
                print(f"[!] Lỗi khi đồng bộ file {rel_path}: {ex}")
                
    if new_synced > 0:
        cursor.execute("ANALYZE")
        conn.commit()
        print(f"[+] Hoàn tất đồng bộ {new_synced} file mới vào SQLite!")
        
    return new_synced

def main():
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM water_data")
        count = cursor.fetchone()[0]
        
        force = '--force' in sys.argv or count == 0
        if force:
            if os.path.exists(DATA_JSON_PATH):
                import_from_json(conn, DATA_JSON_PATH)
            else:
                print(f"[!] Không tìm thấy file {DATA_JSON_PATH}")
        else:
            print(f"[i] Cơ sở dữ liệu SQLite data.db đã có {count:,} bản ghi.")
            
        # Tự động đồng bộ các file Excel mới trong input/
        sync_input_folder(conn)
    finally:
        conn.close()

if __name__ == '__main__':
    main()

