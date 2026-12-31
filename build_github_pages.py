import os
import re
import sys
import json
import time
import hashlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR = os.path.join(BASE_DIR, 'input')
DATA_DIR = os.path.join(BASE_DIR, 'data')
CHUNKS_DIR = os.path.join(DATA_DIR, 'chunks')
CUBES_DIR = os.path.join(DATA_DIR, 'cubes')
MANIFEST_PATH = os.path.join(DATA_DIR, 'manifest.json')
SUMMARY_PATH = os.path.join(DATA_DIR, 'summary.json')
LIST_JSON_PATH = os.path.join(INPUT_DIR, 'list.json')

EXCEL_EXTS = ('.xlsb', '.xlsx', '.xls')
DETAIL_COLS = [
    'donVi', 'maKhachHang', 'tenKhachHang', 'nam', 'thang',
    'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia',
    'tieuThu', 'thanhTien', 'phiVAT', 'phiBVMT', 'phiDuyTriDauNoi', 'tongTien'
]
CUBE_COLS = [
    'nam', 'thang', 'donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia',
    'soHoaDon', 'soKhachHang', 'tieuThu', 'thanhTien', 'phiVAT', 'phiBVMT', 'tongTien'
]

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
_TRAILING_DOT_ZERO_RE = re.compile(r'^(\d+)\.0$')
_BAD_TEXT = {'nan', 'NaN', 'None', 'NONE', 'NAN'}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def extract_period_from_path(rel_path):
    """Đoán năm/tháng từ đường dẫn, vd: '2026/09.xlsb' hoặc '2021/1_rutgon_converted.xlsb'."""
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


def scan_input_files():
    """Quét thư mục input/, trả về list (rel_path, full_path, size) đã sắp xếp."""
    result = []
    if not os.path.exists(INPUT_DIR):
        return result
    for root, dirs, files in os.walk(INPUT_DIR):
        dirs[:] = sorted(d for d in dirs if not d.startswith(('.', '_')))
        for fname in sorted(files):
            if fname.lower().endswith(EXCEL_EXTS) and not fname.startswith('~$'):
                rel_dir = os.path.relpath(root, INPUT_DIR)
                rel_path = fname if rel_dir == '.' else os.path.join(rel_dir, fname).replace('\\', '/')
                full_path = os.path.join(root, fname)
                result.append((rel_path, full_path, os.path.getsize(full_path)))
    result.sort(key=lambda x: x[0])
    return result


def write_list_json(file_entries):
    os.makedirs(INPUT_DIR, exist_ok=True)
    new_list = [x[0] for x in file_entries]
    if os.path.exists(LIST_JSON_PATH):
        try:
            with open(LIST_JSON_PATH, 'r', encoding='utf-8') as f:
                if json.load(f) == new_list:
                    return False
        except Exception:
            pass
    with open(LIST_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(new_list, f, indent=2, ensure_ascii=False)
    return True


def _clean_text(val, upper=False):
    if val is None:
        return ''
    if isinstance(val, float):
        if val != val:  # NaN
            return ''
        if val.is_integer():
            s = str(int(val))
        else:
            s = str(val).strip()
    elif isinstance(val, int):
        s = str(val)
    else:
        s = str(val).strip()
    if s in _BAD_TEXT:
        return ''
    if '.' in s and s.endswith('.0'):
        s = _TRAILING_DOT_ZERO_RE.sub(r'\1', s)
    return s.upper() if upper else s


def _clean_num(val):
    if val is None or val == '':
        return 0
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        if val != val:  # NaN
            return 0
        return int(val) if val.is_integer() else round(val, 4)
    try:
        s = str(val).strip().replace(',', '')
        if not s:
            return 0
        f = float(s)
        if f != f:
            return 0
        return int(f) if f.is_integer() else round(f, 4)
    except Exception:
        return 0


def _clean_int(val, fallback=0):
    if val is None or val == '':
        return fallback
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    if isinstance(val, float):
        if val != val:
            return fallback
        return int(val)
    try:
        return int(float(str(val).strip()))
    except Exception:
        return fallback


def _read_excel_rows_raw(full_path):
    """Đọc sheet đầu tiên bằng python-calamine (cực nhanh), tự động fallback pyxlsb / openpyxl."""
    lower = full_path.lower()
    # 1. Primary: python-calamine (Rust, releases GIL)
    try:
        from python_calamine import CalamineWorkbook
        wb = CalamineWorkbook.from_path(full_path)
        return wb.get_sheet_by_index(0).to_python()
    except Exception as e:
        print(f"  [!] calamine lỗi với {os.path.basename(full_path)} ({e}), dùng engine dự phòng...")

    # 2. Fallback for .xlsb: pyxlsb
    if lower.endswith('.xlsb'):
        import pyxlsb
        rows = []
        with pyxlsb.open_workbook(full_path) as wb:
            with wb.get_sheet(1) as sheet:
                for row in sheet.rows():
                    rows.append([c.v for c in row])
        return rows

    # 3. Fallback for .xlsx: openpyxl
    if lower.endswith('.xlsx'):
        import openpyxl
        wb = openpyxl.load_workbook(full_path, read_only=True, data_only=True)
        try:
            ws = wb.worksheets[0]
            return [list(r) for r in ws.iter_rows(values_only=True)]
        finally:
            wb.close()

    raise RuntimeError(f"Không thể đọc file Excel: {full_path}")


def parse_excel_file(rel_path, full_path):
    """Đọc & chuẩn hoá 1 file Excel -> dict { 'rel_path', 'periods': { 'YYYY_MM': [rows...] }, 'row_count' }."""
    raw_rows = _read_excel_rows_raw(full_path)
    if not raw_rows:
        return {'rel_path': rel_path, 'periods': {}, 'row_count': 0}

    headers = raw_rows[0]
    col_idx = {}
    for idx, h in enumerate(headers):
        if h is None:
            continue
        std = _ALIAS_LOOKUP.get(str(h).strip().lower())
        if std and std not in col_idx:
            col_idx[std] = idx

    i_dv = col_idx.get('donVi')
    i_mkh = col_idx.get('maKhachHang')
    i_tkh = col_idx.get('tenKhachHang')
    i_nam = col_idx.get('nam')
    i_thang = col_idx.get('thang')
    i_td = col_idx.get('maTuyenDoc')
    i_pv = col_idx.get('maPhamVi')
    i_md = col_idx.get('mucDich')
    i_dtg = col_idx.get('maDoiTuongGia')
    i_tt = col_idx.get('tieuThu')
    i_tht = col_idx.get('thanhTien')
    i_vat = col_idx.get('phiVAT')
    i_bvmt = col_idx.get('phiBVMT')
    i_dt = col_idx.get('phiDuyTriDauNoi')
    i_tong = col_idx.get('tongTien')

    forced_year, forced_month = extract_period_from_path(rel_path)
    by_period = defaultdict(list)
    total = 0

    for row in raw_rows[1:]:
        n = len(row)
        if n == 0:
            continue

        dv = _clean_text(row[i_dv], upper=True) if (i_dv is not None and i_dv < n) else ''
        mkh = _clean_text(row[i_mkh]) if (i_mkh is not None and i_mkh < n) else ''
        tkh = _clean_text(row[i_tkh]) if (i_tkh is not None and i_tkh < n) else ''
        tieu_thu = _clean_num(row[i_tt]) if (i_tt is not None and i_tt < n) else 0
        tong_tien = _clean_num(row[i_tong]) if (i_tong is not None and i_tong < n) else 0

        if not dv and not mkh and not tkh and tieu_thu == 0 and tong_tien == 0:
            continue

        nam = _clean_int(row[i_nam], 0) if (i_nam is not None and i_nam < n) else 0
        if nam <= 0:
            nam = forced_year
        thang = _clean_int(row[i_thang], 0) if (i_thang is not None and i_thang < n) else 0
        if not (1 <= thang <= 12):
            thang = forced_month

        if nam <= 0 or not (1 <= thang <= 12):
            continue

        td = _clean_text(row[i_td]) if (i_td is not None and i_td < n) else ''
        pv = _clean_text(row[i_pv]) if (i_pv is not None and i_pv < n) else ''
        md = _clean_text(row[i_md]) if (i_md is not None and i_md < n) else ''
        dtg = _clean_text(row[i_dtg]) if (i_dtg is not None and i_dtg < n) else ''
        thanh_tien = _clean_num(row[i_tht]) if (i_tht is not None and i_tht < n) else 0
        phi_vat = _clean_num(row[i_vat]) if (i_vat is not None and i_vat < n) else 0
        phi_bvmt = _clean_num(row[i_bvmt]) if (i_bvmt is not None and i_bvmt < n) else 0
        phi_duy_tri = _clean_num(row[i_dt]) if (i_dt is not None and i_dt < n) else 0

        pkey = f"{nam}_{thang:02d}"
        by_period[pkey].append([
            dv, mkh, tkh, nam, thang,
            td, pv, md, dtg,
            tieu_thu, thanh_tien, phi_vat, phi_bvmt, phi_duy_tri, tong_tien
        ])
        total += 1

    return {'rel_path': rel_path, 'periods': dict(by_period), 'row_count': total}


def _round_compact(v):
    if isinstance(v, int):
        return v
    r = round(v, 4)
    return int(r) if r.is_integer() else r


def write_period_artifacts(pkey, rows):
    """Ghi data/chunks/<pkey>.json và data/cubes/<pkey>.json, trả về (chunk_version, chunk_bytes)."""
    nam_str, thang_str = pkey.split('_')
    nam, thang = int(nam_str), int(thang_str)

    # Sắp xếp theo maKhachHang tăng dần
    rows.sort(key=lambda r: r[1])

    # 1. Write monthly chunk
    chunk_data = {
        'nam': nam,
        'thang': thang,
        'count': len(rows),
        'cols': DETAIL_COLS,
        'rows': rows
    }
    chunk_bytes = json.dumps(chunk_data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    chunk_version = hashlib.sha256(chunk_bytes).hexdigest()[:8]
    chunk_path = os.path.join(CHUNKS_DIR, f"{pkey}.json")
    with open(chunk_path, 'wb') as f:
        f.write(chunk_bytes)

    # 2. Compute exact monthly KPI & cube
    kh_set = set()
    sum_tt = 0.0
    sum_tht = 0.0
    sum_vat = 0.0
    sum_bvmt = 0.0
    sum_tong = 0.0
    cube_map = {}  # key -> [count, kh_set, tt, tht, vat, bvmt, tong]

    for r in rows:
        dv, mkh, td, pv, md, dtg = r[0], r[1], r[5], r[6], r[7], r[8]
        tt, tht, vat, bvmt, tong = r[9], r[10], r[11], r[12], r[14]
        kh_set.add(mkh)
        sum_tt += tt
        sum_tht += tht
        sum_vat += vat
        sum_bvmt += bvmt
        sum_tong += tong

        ckey = (dv, td, pv, md, dtg)
        acc = cube_map.get(ckey)
        if acc is None:
            cube_map[ckey] = [1, {mkh}, tt, tht, vat, bvmt, tong]
        else:
            acc[0] += 1
            acc[1].add(mkh)
            acc[2] += tt
            acc[3] += tht
            acc[4] += vat
            acc[5] += bvmt
            acc[6] += tong

    monthly = {
        'nam': nam,
        'thang': thang,
        'soHoaDon': len(rows),
        'soKhachHang': len(kh_set),
        'tieuThu': _round_compact(sum_tt),
        'thanhTien': _round_compact(sum_tht),
        'phiVAT': _round_compact(sum_vat),
        'phiBVMT': _round_compact(sum_bvmt),
        'tongTien': _round_compact(sum_tong),
    }

    cube_rows = []
    for (dv, td, pv, md, dtg), acc in sorted(cube_map.items()):
        cube_rows.append([
            nam, thang, dv, td, pv, md, dtg,
            acc[0], len(acc[1]),
            _round_compact(acc[2]),
            _round_compact(acc[3]),
            _round_compact(acc[4]),
            _round_compact(acc[5]),
            _round_compact(acc[6]),
        ])

    cube_data = {
        'nam': nam,
        'thang': thang,
        'monthly': monthly,
        'cubeRows': cube_rows
    }
    cube_path = os.path.join(CUBES_DIR, f"{pkey}.json")
    with open(cube_path, 'w', encoding='utf-8') as f:
        json.dump(cube_data, f, ensure_ascii=False, separators=(',', ':'))

    return chunk_version, len(chunk_bytes)


def assemble_summary(manifest, built_at):
    """Tổng hợp data/summary.json từ các file nhỏ trong data/cubes/ (~0.15s)."""
    monthly_list = []
    cube_rows = []
    s_dv = set()
    s_td = set()
    s_pv = set()
    s_md = set()
    s_dtg = set()
    s_nam = set()
    s_thang = set()

    for pkey in sorted(manifest['chunks'].keys(), reverse=True):
        cube_path = os.path.join(CUBES_DIR, f"{pkey}.json")
        if not os.path.exists(cube_path):
            continue
        with open(cube_path, 'r', encoding='utf-8') as f:
            cdata = json.load(f)
        monthly_list.append(cdata['monthly'])
        for r in cdata['cubeRows']:
            cube_rows.append(r)
            s_nam.add(r[0])
            s_thang.add(r[1])
            if r[2]:
                s_dv.add(r[2])
            if r[3]:
                s_td.add(r[3])
            if r[4]:
                s_pv.add(r[4])
            if r[5]:
                s_md.add(r[5])
            if r[6]:
                s_dtg.add(r[6])

    monthly_list.sort(key=lambda m: (m['nam'], m['thang']), reverse=True)
    cube_rows.sort(key=lambda r: (r[0], r[1]), reverse=True)

    filters = {
        'donVi': sorted(s_dv),
        'maTuyenDoc': sorted(s_td),
        'maPhamVi': sorted(s_pv),
        'mucDich': sorted(s_md),
        'maDoiTuongGia': sorted(s_dtg),
        'nam': sorted(s_nam, reverse=True),
        'thang': sorted(s_thang),
    }

    chunk_versions = {k: v['version'] for k, v in sorted(manifest['chunks'].items())}
    summary_data = {
        'builtAt': built_at,
        'totalRecords': sum(m['soHoaDon'] for m in monthly_list),
        'fileCount': len(manifest['files']),
        'filters': filters,
        'monthly': monthly_list,
        'chunkVersions': chunk_versions,
        'cube': {
            'cols': CUBE_COLS,
            'rows': cube_rows
        }
    }
    with open(SUMMARY_PATH, 'w', encoding='utf-8') as f:
        json.dump(summary_data, f, ensure_ascii=False, separators=(',', ':'))

    return summary_data, os.path.getsize(SUMMARY_PATH)


def load_manifest():
    if not os.path.exists(MANIFEST_PATH):
        return None
    try:
        with open(MANIFEST_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get('version') == 2:
            return data
    except Exception:
        pass
    return None


def cleanup_orphaned_files(directory, valid_keys):
    removed = 0
    if not os.path.exists(directory):
        return removed
    for fname in os.listdir(directory):
        if fname.endswith('.json'):
            key = fname[:-5]
            if key not in valid_keys:
                os.remove(os.path.join(directory, fname))
                removed += 1
    return removed


def build_github_pages(force=False):
    t0 = time.time()
    print("=" * 64)
    print("  ĐỒNG BỘ NHANH DỮ LIỆU GITHUB PAGES (SHA-256 INCREMENTAL)")
    print("=" * 64)

    os.makedirs(CHUNKS_DIR, exist_ok=True)
    os.makedirs(CUBES_DIR, exist_ok=True)

    file_entries = scan_input_files()
    list_updated = write_list_json(file_entries)
    if list_updated:
        print(f"[*] Đã cập nhật input/list.json ({len(file_entries)} file).")

    current_map = {}
    for rel_path, full_path, size in file_entries:
        current_map[rel_path] = {
            'full_path': full_path,
            'size': size,
            'sha256': sha256_file(full_path)
        }

    prev_manifest = None if force else load_manifest()
    prev_files = prev_manifest.get('files', {}) if prev_manifest else {}
    prev_chunks = prev_manifest.get('chunks', {}) if prev_manifest else {}

    # Detect added / modified / deleted files
    changed_files = []
    deleted_files = []
    unchanged_files = []

    for rel_path, info in current_map.items():
        old = prev_files.get(rel_path)
        if not old or old.get('sha256') != info['sha256']:
            changed_files.append(rel_path)
        else:
            unchanged_files.append(rel_path)

    for rel_path in prev_files:
        if rel_path not in current_map:
            deleted_files.append(rel_path)

    # Detect missing chunk/cube artifacts
    missing_periods = set()
    if prev_manifest:
        for pkey in prev_chunks:
            if not os.path.exists(os.path.join(CHUNKS_DIR, f"{pkey}.json")) or \
               not os.path.exists(os.path.join(CUBES_DIR, f"{pkey}.json")):
                missing_periods.add(pkey)

    # Fast no-op exit
    if prev_manifest and not changed_files and not deleted_files and not missing_periods and os.path.exists(SUMMARY_PATH):
        print(f"[+] Tất cả {len(current_map)} file trong input/ đã đồng bộ (không có thay đổi). ({time.time() - t0:.2f}s)")
        return

    print(
        f"[*] Quét {len(current_map)} file trong {time.time() - t0:.2f}s | "
        f"Mới/Sửa: {len(changed_files)} | Xoá: {len(deleted_files)} | "
        f"Bỏ qua (không đổi): {len(unchanged_files)}"
    )
    if missing_periods:
        print(f"[*] Phát hiện {len(missing_periods)} kỳ thiếu artifact: {sorted(missing_periods)}")

    # Track affected periods from deleted files & old versions of changed files & missing artifacts
    affected_periods = set(missing_periods)
    for rel_path in deleted_files:
        for pkey in prev_files.get(rel_path, {}).get('periods', []):
            affected_periods.add(pkey)
    for rel_path in changed_files:
        if rel_path in prev_files:
            for pkey in prev_files[rel_path].get('periods', []):
                affected_periods.add(pkey)

    # Step 1: Parse changed files in parallel
    parsed_results = {}
    if changed_files:
        workers = min(4, max(1, os.cpu_count() or 2), len(changed_files))
        print(f"[1/3] Đang đọc {len(changed_files)} file Excel thay đổi ({workers} luồng, calamine)...")
        with ThreadPoolExecutor(max_workers=workers) as ex:
            future_map = {
                ex.submit(parse_excel_file, rp, current_map[rp]['full_path']): rp
                for rp in changed_files
            }
            done_cnt = 0
            for fut in as_completed(future_map):
                rp = future_map[fut]
                res = fut.result()
                parsed_results[rp] = res
                for pkey in res['periods']:
                    affected_periods.add(pkey)
                done_cnt += 1
                if done_cnt == len(changed_files) or done_cnt % 10 == 0:
                    print(f"  -> Đã đọc {done_cnt}/{len(changed_files)} file ({rp}: {res['row_count']:,} dòng)")

    # Step 2: Build new manifest['files'] metadata and find untouched files sharing affected periods
    new_files_meta = {}
    for rel_path in sorted(current_map.keys()):
        if rel_path in parsed_results:
            res = parsed_results[rel_path]
            new_files_meta[rel_path] = {
                'sha256': current_map[rel_path]['sha256'],
                'size': current_map[rel_path]['size'],
                'rowCount': res['row_count'],
                'periods': sorted(res['periods'].keys()),
            }
        else:
            new_files_meta[rel_path] = prev_files[rel_path]

    # Map period -> list of source files
    period_sources = defaultdict(list)
    for rel_path, meta in new_files_meta.items():
        for pkey in meta.get('periods', []):
            period_sources[pkey].append(rel_path)

    # Parse any untouched file that also contributes to an affected period
    extra_files = []
    for pkey in sorted(affected_periods):
        for rp in period_sources.get(pkey, []):
            if rp not in parsed_results and rp not in extra_files:
                extra_files.append(rp)

    if extra_files:
        workers = min(4, max(1, os.cpu_count() or 2), len(extra_files))
        print(f"[*] Đọc bổ sung {len(extra_files)} file dùng chung kỳ bị ảnh hưởng...")
        with ThreadPoolExecutor(max_workers=workers) as ex:
            future_map = {
                ex.submit(parse_excel_file, rp, current_map[rp]['full_path']): rp
                for rp in extra_files
            }
            for fut in as_completed(future_map):
                res = fut.result()
                parsed_results[res['rel_path']] = res

    # Step 3: Write updated chunks & cubes for affected periods
    new_chunks_meta = dict(prev_chunks)
    sorted_affected = sorted(affected_periods)
    updated_count = 0
    removed_count = 0

    print(f"[2/3] Đang cập nhật {len(sorted_affected)} kỳ bị ảnh hưởng vào data/chunks/ & data/cubes/...")
    for idx, pkey in enumerate(sorted_affected, 1):
        sources = sorted(period_sources.get(pkey, []))
        if not sources:
            for d in (CHUNKS_DIR, CUBES_DIR):
                p = os.path.join(d, f"{pkey}.json")
                if os.path.exists(p):
                    os.remove(p)
            new_chunks_meta.pop(pkey, None)
            removed_count += 1
            print(f"  [-] Xoá kỳ {pkey} (không còn file nguồn)")
            continue

        merged_rows = []
        for rp in sources:
            merged_rows.extend(parsed_results[rp]['periods'].get(pkey, []))

        chunk_ver, chunk_bytes = write_period_artifacts(pkey, merged_rows)
        new_chunks_meta[pkey] = {
            'version': chunk_ver,
            'rowCount': len(merged_rows),
            'sources': sources,
        }
        updated_count += 1
        if idx == len(sorted_affected) or idx % 10 == 0 or len(sorted_affected) <= 15:
            print(f"  [{idx}/{len(sorted_affected)}] {pkey}: {len(merged_rows):,} dòng ({chunk_bytes / (1024 * 1024):.2f} MB, v={chunk_ver})")

    # Cleanup orphaned files
    valid_keys = set(new_chunks_meta.keys())
    orph_chunks = cleanup_orphaned_files(CHUNKS_DIR, valid_keys)
    orph_cubes = cleanup_orphaned_files(CUBES_DIR, valid_keys)

    built_at = time.strftime('%Y-%m-%d %H:%M:%S')
    new_manifest = {
        'version': 2,
        'builtAt': built_at,
        'files': new_files_meta,
        'chunks': dict(sorted(new_chunks_meta.items())),
    }

    print("[3/3] Đang tổng hợp data/summary.json & data/manifest.json...")
    summary_data, summary_size = assemble_summary(new_manifest, built_at)
    with open(MANIFEST_PATH, 'w', encoding='utf-8') as f:
        json.dump(new_manifest, f, ensure_ascii=False, separators=(',', ':'))

    elapsed = time.time() - t0
    print("=" * 64)
    print(f"[+] HOÀN TẤT TRONG {elapsed:.2f} GIÂY!")
    print(f"  * Tổng số file input: {len(new_files_meta)} (đọc mới: {len(parsed_results)}, bỏ qua: {len(new_files_meta) - len(parsed_results)})")
    print(f"  * Kỳ dữ liệu: {len(new_chunks_meta)} (cập nhật: {updated_count}, xoá: {removed_count + orph_chunks + orph_cubes})")
    print(f"  * Tổng số dòng: {summary_data['totalRecords']:,}")
    print(f"  * data/summary.json: {summary_size / (1024 * 1024):.2f} MB")
    print("=" * 64)


if __name__ == '__main__':
    force_flag = ('--force' in sys.argv) or ('--rebuild' in sys.argv)
    build_github_pages(force=force_flag)
