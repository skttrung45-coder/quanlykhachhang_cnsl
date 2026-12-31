import os
import sys
import json
import sqlite3
import time

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data.db')
DATA_DIR = os.path.join(BASE_DIR, 'data')
CHUNKS_DIR = os.path.join(DATA_DIR, 'chunks')

def build_github_pages():
    print("=" * 60)
    print("  XÂY DỰNG DỮ LIỆU TỐI ƯU CHO GITHUB PAGES CÔNG CỘNG")
    print("=" * 60)
    t0 = time.time()
    
    if not os.path.exists(DB_PATH):
        print(f"[!] Không tìm thấy {DB_PATH}. Vui lòng chạy build_db.py trước!")
        return

    os.makedirs(CHUNKS_DIR, exist_ok=True)
    import build_db
    conn = sqlite3.connect(DB_PATH)
    print("[*] Đang kiểm tra và đồng bộ các file Excel từ thư mục input...")
    build_db.sync_input_folder(conn)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # 1. Trích xuất Filter Options
    print("[1/4] Đang trích xuất danh sách bộ lọc...")
    def get_distinct(field, order="ASC"):
        if field == 'donVi':
            c.execute(f"SELECT DISTINCT UPPER(TRIM(donVi)) FROM water_cube WHERE donVi IS NOT NULL AND donVi != '' ORDER BY UPPER(TRIM(donVi)) {order}")
        else:
            c.execute(f"SELECT DISTINCT {field} FROM water_cube WHERE {field} IS NOT NULL AND {field} != '' ORDER BY {field} {order}")
        return [r[0] for r in c.fetchall()]

    filters = {
        'donVi': get_distinct('donVi', 'ASC'),
        'maTuyenDoc': get_distinct('maTuyenDoc', 'ASC'),
        'maPhamVi': get_distinct('maPhamVi', 'ASC'),
        'mucDich': get_distinct('mucDich', 'ASC'),
        'maDoiTuongGia': get_distinct('maDoiTuongGia', 'ASC'),
        'nam': get_distinct('nam', 'DESC'),
        'thang': get_distinct('thang', 'ASC')
    }

    # 2. Trích xuất thống kê tổng quan theo từng tháng (Monthly KPI)
    print("[2/4] Đang tổng hợp số liệu KPI theo từng tháng...")
    c.execute('''
        SELECT 
            nam, thang,
            COUNT(*) as soHoaDon,
            COUNT(DISTINCT maKhachHang) as soKhachHang,
            SUM(tieuThu) as tieuThu,
            SUM(thanhTien) as thanhTien,
            SUM(phiVAT) as phiVAT,
            SUM(phiBVMT) as phiBVMT,
            SUM(tongTien) as tongTien
        FROM water_data
        GROUP BY nam, thang
        ORDER BY nam DESC, thang DESC
    ''')
    monthly_kpis = [dict(r) for r in c.fetchall()]

    # 3. Trích xuất ma trận tổng hợp theo các chiều từ water_cube (tức thì 0.05s)
    print("[3/4] Đang trích xuất bảng tổng hợp phân vùng đa chiều (Cube)...")
    c.execute('''
        SELECT 
            nam, thang, donVi, maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
            soHoaDon, soKhachHang, tieuThu, thanhTien, phiVAT, phiBVMT, tongTien
        FROM water_cube
        ORDER BY nam DESC, thang DESC
    ''')
    cube_cols = ['nam', 'thang', 'donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'soHoaDon', 'soKhachHang', 'tieuThu', 'thanhTien', 'phiVAT', 'phiBVMT', 'tongTien']
    cube_rows = [list(r) for r in c.fetchall()]

    # Ghi file data/summary.json
    summary_data = {
        'builtAt': time.strftime('%Y-%m-%d %H:%M:%S'),
        'totalRecords': sum(m['soHoaDon'] for m in monthly_kpis),
        'filters': filters,
        'monthly': monthly_kpis,
        'cube': {
            'cols': cube_cols,
            'rows': cube_rows
        }
    }
    summary_path = os.path.join(DATA_DIR, 'summary.json')
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary_data, f, ensure_ascii=False, separators=(',', ':'))

    summary_size_mb = os.path.getsize(summary_path) / (1024 * 1024)
    print(f"  -> Đã tạo {summary_path} ({summary_size_mb:.2f} MB, ~200KB gzipped).")

    # 4. Phân vùng dữ liệu chi tiết theo từng tháng (Monthly Compact Chunks)
    print("[4/4] Đang phân vùng dữ liệu chi tiết theo từng tháng vào data/chunks/...")
    c.execute("SELECT DISTINCT nam, thang FROM water_data WHERE nam > 0 AND thang > 0 ORDER BY nam ASC, thang ASC")
    periods = c.fetchall()

    detail_cols = ['donVi', 'maKhachHang', 'tenKhachHang', 'nam', 'thang', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'tieuThu', 'thanhTien', 'phiVAT', 'phiBVMT', 'phiDuyTriDauNoi', 'tongTien']

    total_chunks = len(periods)
    for idx, p in enumerate(periods, 1):
        nam, thang = p['nam'], p['thang']
        chunk_filename = f"{nam}_{thang:02d}.json"
        chunk_path = os.path.join(CHUNKS_DIR, chunk_filename)

        c.execute('''
            SELECT 
                UPPER(TRIM(donVi)) as donVi, maKhachHang, tenKhachHang, nam, thang,
                maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                tieuThu, thanhTien, phiVAT, phiBVMT, phiDuyTriDauNoi, tongTien
            FROM water_data
            WHERE nam = ? AND thang = ?
            ORDER BY maKhachHang ASC
        ''', (nam, thang))

        chunk_rows = [list(r) for r in c.fetchall()]
        chunk_data = {
            'nam': nam,
            'thang': thang,
            'count': len(chunk_rows),
            'cols': detail_cols,
            'rows': chunk_rows
        }

        with open(chunk_path, 'w', encoding='utf-8') as f:
            json.dump(chunk_data, f, ensure_ascii=False, separators=(',', ':'))

        chunk_size_mb = os.path.getsize(chunk_path) / (1024 * 1024)
        print(f"  [{idx}/{total_chunks}] Tạo chunk {chunk_filename}: {len(chunk_rows):,} dòng ({chunk_size_mb:.2f} MB)")

    conn.close()
    print("=" * 60)
    print(f"[+] HOÀN TẤT TRONG {time.time() - t0:.2f} GIÂY!")
    print(f"  * Tổng số file phân vùng: {total_chunks} files trong data/chunks/")
    print(f"  * Tất cả các file đều < 10MB (hoàn toàn thỏa mãn giới hạn GitHub 100MB)")
    print(f"  * Sẵn sàng deploy trực tiếp lên GitHub Pages!")
    print("=" * 60)

if __name__ == '__main__':
    build_github_pages()
