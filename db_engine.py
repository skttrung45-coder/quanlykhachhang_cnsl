import os
import sys
import json
import sqlite3
import collections
import threading

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data.db')

# In-Memory LRU Cache cho các truy vấn API
_QUERY_CACHE = collections.OrderedDict()
_CACHE_MAX_SIZE = 128
_CACHE_LOCK = threading.Lock()
_FILTER_OPTIONS_CACHE = None


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    # Tối ưu hóa phần cứng SQLite: RAM cache 64MB, bộ nhớ ảo 256MB, WAL mode, bảng tạm trong RAM
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA cache_size = -64000")
    conn.execute("PRAGMA mmap_size = 268435456")
    conn.execute("PRAGMA temp_store = MEMORY")
    return conn


def _cache_key(prefix, payload):
    try:
        return prefix + ":" + json.dumps(payload or {}, sort_keys=True, ensure_ascii=False)
    except Exception:
        return None


def clear_cache():
    global _FILTER_OPTIONS_CACHE, _QUERY_CACHE
    _FILTER_OPTIONS_CACHE = None
    with _CACHE_LOCK:
        _QUERY_CACHE.clear()


def _is_cube_ready(conn):
    try:
        c = conn.cursor()
        c.execute("SELECT COUNT(1) FROM water_cube")
        r = c.fetchone()
        return bool(r and r[0] > 0)
    except Exception:
        return False


def build_where_clause(payload, prefix=""):
    conditions = []
    params = []

    def add_in(field, key, is_int=False, to_upper=False):
        vals = payload.get(key)
        if vals and isinstance(vals, list) and len(vals) > 0:
            if is_int:
                vals = [int(v) for v in vals if str(v).isdigit()]
                if not vals:
                    return
            elif to_upper:
                vals = [str(v).strip().upper() for v in vals if v]
                if not vals:
                    return
            placeholders = ','.join(['?'] * len(vals))
            conditions.append(f"{prefix}{field} IN ({placeholders})")
            params.extend(vals)

    add_in('donVi', 'donVi', to_upper=True)
    add_in('maTuyenDoc', 'maTuyenDoc')
    add_in('maPhamVi', 'maPhamVi')
    add_in('mucDich', 'mucDich')
    add_in('maDoiTuongGia', 'maDoiTuongGia')
    add_in('nam', 'nam', is_int=True)
    add_in('thang', 'thang', is_int=True)

    search_term = payload.get('searchTerm')
    if search_term and search_term.strip():
        term = f"%{search_term.strip().lower()}%"
        conditions.append(f"(LOWER({prefix}maKhachHang) LIKE ? OR LOWER({prefix}tenKhachHang) LIKE ?)")
        params.extend([term, term])

    where_sql = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    return where_sql, params


def get_filter_options(payload=None):
    global _FILTER_OPTIONS_CACHE
    is_empty_payload = not payload or all(not payload.get(k) for k in ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'nam', 'thang', 'searchTerm'])
    
    if is_empty_payload and _FILTER_OPTIONS_CACHE is not None:
        return _FILTER_OPTIONS_CACHE

    conn = get_connection()
    c = conn.cursor()
    try:
        where_sql, params = build_where_clause(payload) if (payload and not is_empty_payload) else ("", [])
        has_search = bool(payload and payload.get('searchTerm'))
        target_table = "water_data" if (has_search or not _is_cube_ready(conn)) else "water_cube"

        def fetch_distinct(field, order_asc=True):
            order = "ASC" if order_asc else "DESC"
            if field == 'donVi':
                sql = f"SELECT DISTINCT UPPER(TRIM(donVi)) FROM {target_table} {where_sql} AND donVi IS NOT NULL AND donVi != '' ORDER BY UPPER(TRIM(donVi)) {order}" if where_sql else f"SELECT DISTINCT UPPER(TRIM(donVi)) FROM {target_table} WHERE donVi IS NOT NULL AND donVi != '' ORDER BY UPPER(TRIM(donVi)) {order}"
            else:
                sql = f"SELECT DISTINCT {field} FROM {target_table} {where_sql} AND {field} IS NOT NULL AND {field} != '' ORDER BY {field} {order}" if where_sql else f"SELECT DISTINCT {field} FROM {target_table} WHERE {field} IS NOT NULL AND {field} != '' ORDER BY {field} {order}"
            c.execute(sql, params)
            return [r[0] for r in c.fetchall()]

        options = {
            'donVi': fetch_distinct('donVi', True),
            'maTuyenDoc': fetch_distinct('maTuyenDoc', True),
            'maPhamVi': fetch_distinct('maPhamVi', True),
            'mucDich': fetch_distinct('mucDich', True),
            'maDoiTuongGia': fetch_distinct('maDoiTuongGia', True),
            'nam': fetch_distinct('nam', False),
            'thang': fetch_distinct('thang', True)
        }
        if is_empty_payload:
            _FILTER_OPTIONS_CACHE = options
        return options
    finally:
        conn.close()


def query_water_data(payload):
    ckey = _cache_key('q', payload)
    if ckey:
        with _CACHE_LOCK:
            if ckey in _QUERY_CACHE:
                _QUERY_CACHE.move_to_end(ckey)
                return _QUERY_CACHE[ckey]

    conn = get_connection()
    c = conn.cursor()
    try:
        where_sql, params = build_where_clause(payload)
        has_search = bool(payload.get('searchTerm'))
        use_cube = (not has_search) and _is_cube_ready(conn)

        # 1. Summary aggregations
        if use_cube:
            summary_sql = f'''
                SELECT 
                    COALESCE(SUM(soHoaDon), 0) as tongHoaDon,
                    COALESCE(SUM(tieuThu), 0) as tongSanLuong,
                    COALESCE(SUM(thanhTien), 0) as tongThanhTien,
                    COALESCE(SUM(phiVAT), 0) as tongVAT,
                    COALESCE(SUM(phiBVMT), 0) as tongPhiBVMT,
                    COALESCE(SUM(tongTien), 0) as tongTien
                FROM water_cube
                {where_sql}
            '''
        else:
            summary_sql = f'''
                SELECT 
                    COUNT(*) as tongHoaDon,
                    COALESCE(SUM(tieuThu), 0) as tongSanLuong,
                    COALESCE(SUM(thanhTien), 0) as tongThanhTien,
                    COALESCE(SUM(phiVAT), 0) as tongVAT,
                    COALESCE(SUM(phiBVMT), 0) as tongPhiBVMT,
                    COALESCE(SUM(tongTien), 0) as tongTien
                FROM water_data
                {where_sql}
            '''
        c.execute(summary_sql, params)
        sum_row = c.fetchone()
        
        tong_hoa_don = sum_row['tongHoaDon'] or 0
        tong_san_luong = float(sum_row['tongSanLuong'] or 0)
        tong_thanh_tien = float(sum_row['tongThanhTien'] or 0)
        tong_vat = float(sum_row['tongVAT'] or 0)
        tong_bvmt = float(sum_row['tongPhiBVMT'] or 0)
        tong_tien = float(sum_row['tongTien'] or 0)

        # Count unique customers in max month of each year in result
        tong_khach_hang = 0
        if tong_hoa_don > 0:
            if use_cube:
                w_where_sql, w_params = build_where_clause(payload, 'w.')
                c.execute(f'''
                    WITH max_months AS (
                        SELECT nam, MAX(thang) AS max_m
                        FROM water_cube
                        {where_sql}
                        GROUP BY nam
                    )
                    SELECT COALESCE(SUM(w.soKhachHang), 0)
                    FROM water_cube w
                    JOIN max_months m ON w.nam = m.nam AND w.thang = m.max_m
                    {w_where_sql}
                ''', params + w_params)
                kh_row = c.fetchone()
                tong_khach_hang = kh_row[0] if kh_row else 0
            else:
                w_where_sql, w_params = build_where_clause(payload, 'w.')
                c.execute(f'''
                    WITH max_months AS (
                        SELECT nam, MAX(thang) AS max_m
                        FROM water_data
                        {where_sql}
                        GROUP BY nam
                    )
                    SELECT COUNT(DISTINCT w.maKhachHang)
                    FROM water_data w
                    JOIN max_months m ON w.nam = m.nam AND w.thang = m.max_m
                    {w_where_sql}
                ''', params + w_params)
                kh_row = c.fetchone()
                tong_khach_hang = kh_row[0] if kh_row else 0

        summary = {
            'tongSảnLượng': tong_san_luong,
            'tongThànhTiền': tong_thanh_tien,
            'tongVAT': tong_vat,
            'tongPhíBVMT': tong_bvmt,
            'tongTiền': tong_tien,
            'tongKháchHàng': tong_khach_hang,
            'tongHóaĐơn': tong_hoa_don
        }

        # 2. YoY metadata
        yoy_metadata = None
        source_tbl = "water_cube" if use_cube else "water_data"
        c.execute(f"SELECT DISTINCT nam FROM {source_tbl} {where_sql} AND nam > 0 ORDER BY nam DESC" if where_sql else f"SELECT DISTINCT nam FROM {source_tbl} WHERE nam > 0 ORDER BY nam DESC", params)
        available_years = [r[0] for r in c.fetchall()]

        year_now = available_years[0] if len(available_years) > 0 else 0
        year_prev = available_years[1] if len(available_years) > 1 else 0

        months_now = []
        if year_now > 0:
            m_sql = f"SELECT DISTINCT thang FROM {source_tbl} {where_sql} AND nam = ? AND thang > 0 ORDER BY thang ASC" if where_sql else f"SELECT DISTINCT thang FROM {source_tbl} WHERE nam = ? AND thang > 0 ORDER BY thang ASC"
            c.execute(m_sql, params + [year_now])
            months_now = [r[0] for r in c.fetchall()]

        if year_now > 0 and year_prev > 0 and len(months_now) > 0:
            yoy_metadata = {
                'year_now': year_now,
                'year_prev': year_prev,
                'months_now': months_now
            }

        # 3. Grouped statistics
        valid_groups = ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'nam', 'thang', 'banNien']
        group_col = payload.get('groupBy', 'donVi')
        if group_col not in valid_groups:
            group_col = 'donVi'

        stat_grouped = []
        if tong_hoa_don > 0:
            group_expr = "CASE WHEN thang <= 6 THEN '6 Tháng đầu năm (H1)' ELSE '6 Tháng cuối năm (H2)' END" if group_col == 'banNien' else ("UPPER(TRIM(donVi))" if group_col == 'donVi' else group_col)
            
            comp_where = where_sql
            comp_params = list(params)
            if yoy_metadata and months_now:
                m_placeholders = ','.join(['?'] * len(months_now))
                cond_prev = f"(nam != ? OR thang IN ({m_placeholders}))"
                comp_where = (comp_where + f" AND {cond_prev}") if comp_where else f"WHERE {cond_prev}"
                comp_params.extend([year_prev] + months_now)

            if use_cube:
                group_expr_b = "UPPER(TRIM(b.donVi))" if group_col == 'donVi' else ("CASE WHEN b.thang <= 6 THEN '6 Tháng đầu năm (H1)' ELSE '6 Tháng cuối năm (H2)' END" if group_col == 'banNien' else f"b.{group_col}")
                
                group_query = f'''
                    WITH totals AS (
                        SELECT 
                            {group_expr} AS grp_val,
                            nam,
                            SUM(tieuThu) as tieuThu,
                            SUM(thanhTien) as thanhTien,
                            SUM(tongTien) as tongTien
                        FROM water_cube
                        {comp_where}
                        GROUP BY grp_val, nam
                    ),
                    max_months AS (
                        SELECT {group_expr} AS grp_val, nam, MAX(thang) AS max_m
                        FROM water_cube
                        {comp_where}
                        GROUP BY grp_val, nam
                    ),
                    cust_counts AS (
                        SELECT 
                            mm.grp_val,
                            mm.nam,
                            SUM(b.soKhachHang) as soKhachHang
                        FROM max_months mm
                        JOIN water_cube b ON {group_expr_b} = mm.grp_val AND b.nam = mm.nam AND b.thang = mm.max_m
                        GROUP BY mm.grp_val, mm.nam
                    )
                    SELECT 
                        t.grp_val,
                        t.nam,
                        t.tieuThu,
                        t.thanhTien,
                        t.tongTien,
                        COALESCE(c.soKhachHang, 0) as soKhachHang
                    FROM totals t
                    LEFT JOIN cust_counts c ON t.grp_val = c.grp_val AND t.nam = c.nam
                    ORDER BY t.nam ASC, t.grp_val ASC
                '''
                c.execute(group_query, comp_params + comp_params)
            else:
                group_query = f'''
                    WITH base AS (
                        SELECT 
                            {group_expr} AS grp_val,
                            nam,
                            thang,
                            maKhachHang,
                            tieuThu,
                            thanhTien,
                            tongTien
                        FROM water_data
                        {comp_where}
                    ),
                    max_months AS (
                        SELECT grp_val, nam, MAX(thang) AS max_m
                        FROM base
                        GROUP BY grp_val, nam
                    ),
                    totals AS (
                        SELECT 
                            grp_val,
                            nam,
                            SUM(tieuThu) as tieuThu,
                            SUM(thanhTien) as thanhTien,
                            SUM(tongTien) as tongTien
                        FROM base
                        GROUP BY grp_val, nam
                    ),
                    cust_counts AS (
                        SELECT 
                            b.grp_val,
                            b.nam,
                            COUNT(DISTINCT b.maKhachHang) as soKhachHang
                        FROM base b
                        JOIN max_months mm ON b.grp_val = mm.grp_val AND b.nam = mm.nam AND b.thang = mm.max_m
                        GROUP BY b.grp_val, b.nam
                    )
                    SELECT 
                        t.grp_val,
                        t.nam,
                        t.tieuThu,
                        t.thanhTien,
                        t.tongTien,
                        COALESCE(c.soKhachHang, 0) as soKhachHang
                    FROM totals t
                    LEFT JOIN cust_counts c ON t.grp_val = c.grp_val AND t.nam = c.nam
                    ORDER BY t.nam ASC, t.grp_val ASC
                '''
                c.execute(group_query, comp_params)
            group_rows = c.fetchall()

            raw_stat = []
            for r in group_rows:
                raw_stat.append({
                    group_col: r['grp_val'],
                    'nam': r['nam'],
                    'tieuThu': float(r['tieuThu'] or 0),
                    'thanhTien': float(r['thanhTien'] or 0),
                    'tongTien': float(r['tongTien'] or 0),
                    'soKhachHang': r['soKhachHang'] or 0
                })

            if group_col != 'nam' and yoy_metadata:
                pivot = {}
                for g in raw_stat:
                    g_val = g[group_col]
                    if g_val not in pivot:
                        pivot[g_val] = { group_col: g_val }
                    if g['nam'] == year_now:
                        pivot[g_val]['soKhachHang'] = g['soKhachHang']
                        pivot[g_val]['tieuThu'] = g['tieuThu']
                        pivot[g_val]['thanhTien'] = g['thanhTien']
                        pivot[g_val]['tongTien'] = g['tongTien']
                        pivot[g_val]['hasDataNow'] = True
                    elif g['nam'] == year_prev:
                        pivot[g_val]['soKhachHang_prev'] = g['soKhachHang']
                        pivot[g_val]['tieuThu_prev'] = g['tieuThu']
                        pivot[g_val]['thanhTien_prev'] = g['thanhTien']
                        pivot[g_val]['tongTien_prev'] = g['tongTien']
                        pivot[g_val]['hasDataPrev'] = True

                res_list = list(pivot.values())
                if group_col == 'thang':
                    res_list = [p for p in res_list if p.get('hasDataNow')]

                for p in res_list:
                    p.setdefault('soKhachHang', 0)
                    p.setdefault('tieuThu', 0.0)
                    p.setdefault('thanhTien', 0.0)
                    p.setdefault('tongTien', 0.0)
                    p.setdefault('soKhachHang_prev', 0)
                    p.setdefault('tieuThu_prev', 0.0)
                    p.setdefault('thanhTien_prev', 0.0)
                    p.setdefault('tongTien_prev', 0.0)
                    if group_col == 'thang':
                        p['nam'] = year_now

                if group_col == 'thang':
                    res_list.sort(key=lambda x: int(x.get(group_col) or 0))
                else:
                    res_list.sort(key=lambda x: str(x.get(group_col) or ''))
                stat_grouped = res_list
            else:
                stat_grouped = raw_stat

        # 4. Detail Records (Pagination) - Được tăng tốc bằng idx_nam_desc_thang_desc_makh_asc (0.5ms)
        page_size = int(payload.get('pageSize') or 100)
        page = int(payload.get('page') or 1)
        limit = int(payload.get('limit')) if payload.get('limit') is not None else page_size
        offset = int(payload.get('offset')) if payload.get('offset') is not None else (page - 1) * page_size

        detail_records = []
        if limit > 0:
            detail_sql = f'''
                SELECT 
                    donVi, maKhachHang, tenKhachHang, nam, thang,
                    maTuyenDoc, maPhamVi, mucDich, maDoiTuongGia,
                    tieuThu, thanhTien, phiVAT, phiBVMT, phiDuyTriDauNoi, tongTien
                FROM water_data
                {where_sql}
                ORDER BY nam DESC, thang DESC, maKhachHang ASC
                LIMIT ? OFFSET ?
            '''
            c.execute(detail_sql, params + [limit, offset])
            for r in c.fetchall():
                detail_records.append(dict(r))

        total_pages = max(1, (tong_hoa_don + page_size - 1) // page_size)

        result = {
            'summary': summary,
            'grouped_records': stat_grouped,
            'detail_records': detail_records,
            'yoy_metadata': yoy_metadata,
            'total_detail': tong_hoa_don,
            'currentPage': page,
            'totalPages': total_pages
        }

        if ckey:
            with _CACHE_LOCK:
                _QUERY_CACHE[ckey] = result
                if len(_QUERY_CACHE) > _CACHE_MAX_SIZE:
                    _QUERY_CACHE.popitem(last=False)

        return result
    finally:
        conn.close()


def query_customer_changes(payload):
    ckey = _cache_key('cust_changes', payload)
    if ckey:
        with _CACHE_LOCK:
            if ckey in _QUERY_CACHE:
                _QUERY_CACHE.move_to_end(ckey)
                return _QUERY_CACHE[ckey]

    conn = get_connection()
    c = conn.cursor()
    try:
        don_vi = payload.get('donVi', [])
        nam_a = int(payload.get('namA') or 2025)
        thang_a = [int(m) for m in payload.get('thangA', []) if str(m).isdigit()]
        nam_b = int(payload.get('namB') or 2026)
        thang_b = int(payload.get('thangB') or 1)

        dv_cond = ""
        dv_params = []
        if don_vi:
            don_vi = [str(d).strip().upper() for d in don_vi if d]
            dv_cond = f"AND donVi IN ({','.join(['?']*len(don_vi))})"
            dv_params = don_vi

        # Period A customers
        thang_a_placeholders = ','.join(['?']*len(thang_a)) if thang_a else '0'
        sql_a = f'''
            SELECT 
                maKhachHang, 
                MAX(tenKhachHang) as tenKhachHang, 
                MAX(donVi) as donVi, 
                MAX(mucDich) as mucDich, 
                MAX(maTuyenDoc) as maTuyenDoc, 
                MAX(tieuThu) as tieuThu,
                MAX(thanhTien) as thanhTien,
                MAX(tongTien) as tongTien,
                MAX(nam) as nam,
                MAX(thang) as thang
            FROM water_data
            WHERE nam = ? AND thang IN ({thang_a_placeholders}) {dv_cond}
            GROUP BY maKhachHang
        '''
        c.execute(sql_a, [nam_a] + (thang_a if thang_a else [0]) + dv_params)
        kh_a = {r['maKhachHang']: dict(r) for r in c.fetchall() if r['maKhachHang']}

        # Period B customers
        sql_b = f'''
            SELECT 
                maKhachHang, 
                MAX(tenKhachHang) as tenKhachHang, 
                MAX(donVi) as donVi, 
                MAX(mucDich) as mucDich, 
                MAX(maTuyenDoc) as maTuyenDoc, 
                MAX(tieuThu) as tieuThu,
                MAX(thanhTien) as thanhTien,
                MAX(tongTien) as tongTien,
                MAX(nam) as nam,
                MAX(thang) as thang
            FROM water_data
            WHERE nam = ? AND thang = ? {dv_cond}
            GROUP BY maKhachHang
        '''
        c.execute(sql_b, [nam_b, thang_b] + dv_params)
        kh_b = {r['maKhachHang']: dict(r) for r in c.fetchall() if r['maKhachHang']}

        # Candidates in Period B but not in Period A
        missing_in_a = [code for code in kh_b if code not in kh_a]
        
        # Chỉ kiểm tra các khách hàng ứng viên đối với các kỳ trước thông qua idx_makhachhang (~1ms thay vì quét toàn bộ 1.6M dòng)
        earlier_customers = set()
        if missing_in_a:
            chunk_size = 500
            for i in range(0, len(missing_in_a), chunk_size):
                chunk = missing_in_a[i:i + chunk_size]
                ph = ','.join(['?'] * len(chunk))
                sql_earlier = f'''
                    SELECT DISTINCT maKhachHang
                    FROM water_data
                    WHERE maKhachHang IN ({ph}) AND (nam < ? OR (nam = ? AND thang < ?)) {dv_cond}
                '''
                c.execute(sql_earlier, chunk + [nam_b, nam_b, thang_b] + dv_params)
                for r in c.fetchall():
                    if r[0]:
                        earlier_customers.add(r[0])

        new_customers = []
        reinstated_customers = []
        cancelled_customers = []

        for code in missing_in_a:
            r = kh_b[code]
            if code in earlier_customers:
                reinstated_customers.append(r)
            else:
                new_customers.append(r)

        for code, r in kh_a.items():
            if code not in kh_b:
                cancelled_customers.append(r)

        def make_stats(cust_list):
            sl = sum(float(x.get('tieuThu') or 0) for x in cust_list)
            dt = sum(float(x.get('thanhTien') or 0) for x in cust_list)
            return {
                'soKhachHang': len(cust_list),
                'tieuThu': sl,
                'thanhTien': dt
            }

        result = {
            'totalA': len(kh_a),
            'totalB': len(kh_b),
            'countA': len(kh_a),
            'countB': len(kh_b),
            'newCount': len(new_customers),
            'reinstatedCount': len(reinstated_customers),
            'cancelledCount': len(cancelled_customers),
            'diffCount': len(kh_b) - len(kh_a),
            'statsA': make_stats(list(kh_a.values())),
            'statsB': make_stats(list(kh_b.values())),
            'newCustomers': new_customers,
            'reinstatedCustomers': reinstated_customers,
            'cancelledCustomers': cancelled_customers,
            'statsNew': make_stats(new_customers),
            'statsReinstated': make_stats(reinstated_customers),
            'statsCancelled': make_stats(cancelled_customers)
        }

        if ckey:
            with _CACHE_LOCK:
                _QUERY_CACHE[ckey] = result
                if len(_QUERY_CACHE) > _CACHE_MAX_SIZE:
                    _QUERY_CACHE.popitem(last=False)

        return result
    finally:
        conn.close()


def query_top_volume_changes(payload):
    ckey = _cache_key('top_growth', payload)
    if ckey:
        with _CACHE_LOCK:
            if ckey in _QUERY_CACHE:
                _QUERY_CACHE.move_to_end(ckey)
                return _QUERY_CACHE[ckey]

    conn = get_connection()
    c = conn.cursor()
    try:
        conditions = []
        params = []
        for f in ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia']:
            vals = payload.get(f)
            if vals and isinstance(vals, list) and len(vals) > 0:
                if f == 'donVi':
                    vals = [str(v).strip().upper() for v in vals if v]
                conditions.append(f"{f} IN ({','.join(['?']*len(vals))})")
                params.extend(vals)

        extra_where = (" AND " + " AND ".join(conditions)) if conditions else ""

        nam_a = int(payload.get('namA') or 2025)
        thang_a = payload.get('thangA') or []
        if not isinstance(thang_a, list):
            thang_a = [thang_a]
        thang_a = [int(x) for x in thang_a if str(x).isdigit()]

        nam_b = int(payload.get('namB') or 2026)
        thang_b = payload.get('thangB') or []
        if not isinstance(thang_b, list):
            thang_b = [thang_b]
        thang_b = [int(x) for x in thang_b if str(x).isdigit()]

        ph_a = ','.join(['?']*len(thang_a)) if thang_a else '0'
        sql_a = f'''
            SELECT 
                maKhachHang, 
                MAX(tenKhachHang) as tenKhachHang,
                MAX(donVi) as donVi,
                MAX(mucDich) as mucDich,
                MAX(maTuyenDoc) as maTuyenDoc,
                COALESCE(SUM(tieuThu), 0) as tieuThu
            FROM water_data
            WHERE nam = ? AND thang IN ({ph_a}) {extra_where}
            GROUP BY maKhachHang
        '''
        c.execute(sql_a, [nam_a] + (thang_a if thang_a else [0]) + params)
        map_a = {r['maKhachHang']: dict(r) for r in c.fetchall() if r['maKhachHang']}

        ph_b = ','.join(['?']*len(thang_b)) if thang_b else '0'
        sql_b = f'''
            SELECT 
                maKhachHang, 
                MAX(tenKhachHang) as tenKhachHang,
                MAX(donVi) as donVi,
                MAX(mucDich) as mucDich,
                MAX(maTuyenDoc) as maTuyenDoc,
                COALESCE(SUM(tieuThu), 0) as tieuThu
            FROM water_data
            WHERE nam = ? AND thang IN ({ph_b}) {extra_where}
            GROUP BY maKhachHang
        '''
        c.execute(sql_b, [nam_b] + (thang_b if thang_b else [0]) + params)
        map_b = {r['maKhachHang']: dict(r) for r in c.fetchall() if r['maKhachHang']}

        all_codes = set(map_a.keys()).union(set(map_b.keys()))
        mode = payload.get('mode', 'increase')
        min_vol = float(payload.get('minVolume') or 0)
        sort_by = payload.get('sortBy', 'percent')

        results = []
        for code in all_codes:
            item_a = map_a.get(code)
            item_b = map_b.get(code)
            sl_a = item_a['tieuThu'] if item_a else 0.0
            sl_b = item_b['tieuThu'] if item_b else 0.0

            ten_kh = (item_b['tenKhachHang'] if item_b else '') or (item_a['tenKhachHang'] if item_a else '')
            don_vi = (item_b['donVi'] if item_b else '') or (item_a['donVi'] if item_a else '')
            muc_dich = (item_b['mucDich'] if item_b else '') or (item_a['mucDich'] if item_a else '')
            ma_tuyen = (item_b['maTuyenDoc'] if item_b else '') or (item_a['maTuyenDoc'] if item_a else '')

            delta = sl_b - sl_a

            if mode == 'increase':
                if delta > 0 and delta >= min_vol:
                    is_new = (sl_a == 0)
                    pct = 999999.0 if is_new else ((delta / sl_a) * 100.0)
                    results.append({
                        'maKhachHang': code,
                        'tenKhachHang': ten_kh,
                        'donVi': don_vi,
                        'mucDich': muc_dich,
                        'maTuyenDoc': ma_tuyen,
                        'sl_A': sl_a,
                        'sl_B': sl_b,
                        'delta': delta,
                        'pct': pct,
                        'isNew': is_new
                    })
            else:
                drop = sl_a - sl_b
                if drop > 0 and drop >= min_vol:
                    is_cancelled = (sl_b == 0)
                    pct = 100.0 if is_cancelled else ((drop / sl_a) * 100.0)
                    results.append({
                        'maKhachHang': code,
                        'tenKhachHang': ten_kh,
                        'donVi': don_vi,
                        'mucDich': muc_dich,
                        'maTuyenDoc': ma_tuyen,
                        'sl_A': sl_a,
                        'sl_B': sl_b,
                        'drop': drop,
                        'pct': pct,
                        'isCancelled': is_cancelled
                    })

        if sort_by == 'percent':
            results.sort(key=lambda x: (-(x.get('pct') or 0), -(x.get('delta') if mode == 'increase' else x.get('drop'))))
        else:
            results.sort(key=lambda x: (-(x.get('delta') if mode == 'increase' else x.get('drop')), -(x.get('pct') or 0)))

        top_n = int(payload.get('topN') or 50)
        sliced = results[:top_n]

        total_vol_diff = 0
        sum_pct = 0
        max_pct = 0
        count_pct = 0

        for r in results:
            v = r['delta'] if mode == 'increase' else r['drop']
            total_vol_diff += v
            if not r.get('isNew'):
                p = r['pct']
                sum_pct += p
                if p > max_pct:
                    max_pct = p
                count_pct += 1

        avg_pct = (sum_pct / count_pct) if count_pct > 0 else 0

        res_obj = {
            'mode': mode,
            'totalFound': len(results),
            'totalVolDiff': total_vol_diff,
            'avgPct': avg_pct,
            'maxPct': max_pct,
            'records': sliced
        }

        if ckey:
            with _CACHE_LOCK:
                _QUERY_CACHE[ckey] = res_obj
                if len(_QUERY_CACHE) > _CACHE_MAX_SIZE:
                    _QUERY_CACHE.popitem(last=False)

        return res_obj
    finally:
        conn.close()


def _shift_year_month(nam, thang, delta_months):
    total = int(nam) * 12 + (int(thang) - 1) + int(delta_months)
    y = total // 12
    m = (total % 12) + 1
    return y, m


def query_zero_volume_customers(payload):
    """
    Quy trình 2 bước:
      - Bước 1: Tìm danh sách khách hàng có sản lượng bằng 0 liên tiếp trong 3 tháng (T1, T2, T3).
      - Bước 2: So sánh danh sách vừa tìm được với Tổng danh sách khách hàng của tháng thứ 4 (T4):
          + Nếu CÓ trong tổng danh sách KH tháng thứ 4 -> tính là KH có phát sinh sản lượng (dù SL T4 = 0 hay > 0)
          + Nếu KHÔNG CÓ trong tổng danh sách KH tháng thứ 4 -> tính là KH bị hủy
    """
    ckey = _cache_key('zero_vol_4m_v3', payload)
    if ckey:
        with _CACHE_LOCK:
            if ckey in _QUERY_CACHE:
                _QUERY_CACHE.move_to_end(ckey)
                return _QUERY_CACHE[ckey]

    conn = get_connection()
    c = conn.cursor()
    try:
        # Cho phép truyền từ tháng T1 (nam1, thang1) hoặc truyền tháng T4 (nam4, thang4)
        if payload.get('nam1') and payload.get('thang1'):
            y1 = int(payload.get('nam1'))
            m1 = int(payload.get('thang1'))
            y2, m2 = _shift_year_month(y1, m1, 1)
            y3, m3 = _shift_year_month(y1, m1, 2)
            if payload.get('nam4') and payload.get('thang4'):
                y4 = int(payload.get('nam4'))
                m4 = int(payload.get('thang4'))
            else:
                y4, m4 = _shift_year_month(y1, m1, 3)
        else:
            y4 = int(payload.get('nam') or payload.get('nam4') or 2026)
            m4 = int(payload.get('thang') or payload.get('thang4') or 9)
            y1, m1 = _shift_year_month(y4, m4, -3)
            y2, m2 = _shift_year_month(y4, m4, -2)
            y3, m3 = _shift_year_month(y4, m4, -1)

        search_term = (payload.get('searchTerm') or '').strip().lower()

        periods = [
            {'nam': y1, 'thang': m1, 'label': f"{m1:02d}/{y1}"},
            {'nam': y2, 'thang': m2, 'label': f"{m2:02d}/{y2}"},
            {'nam': y3, 'thang': m3, 'label': f"{m3:02d}/{y3}"},
            {'nam': y4, 'thang': m4, 'label': f"{m4:02d}/{y4}"},
        ]

        # Kiểm tra các kỳ có dữ liệu trong DB không
        missing_periods = []
        for p in periods:
            c.execute("SELECT 1 FROM water_data WHERE nam = ? AND thang = ? LIMIT 1", (p['nam'], p['thang']))
            if not c.fetchone():
                missing_periods.append(p['label'])

        # Bộ lọc phụ (Đơn vị, Tuyến đọc, Phạm vi, Mục đích, Đối tượng giá)
        conditions = []
        filter_params = []
        for f in ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia']:
            vals = payload.get(f)
            if vals and isinstance(vals, list) and len(vals) > 0:
                if f == 'donVi':
                    vals = [str(v).strip().upper() for v in vals if v]
                else:
                    vals = [str(v).strip() for v in vals if v]
                if vals:
                    conditions.append(f"{f} IN ({','.join(['?'] * len(vals))})")
                    filter_params.extend(vals)

        extra_where = (" AND " + " AND ".join(conditions)) if conditions else ""

        # Đếm tổng danh sách khách hàng của tháng thứ 4 (theo bộ lọc nếu có)
        c.execute(
            f"SELECT COUNT(DISTINCT maKhachHang) FROM water_data WHERE nam = ? AND thang = ? AND maKhachHang != '' {extra_where}",
            [y4, m4] + filter_params
        )
        total_m4_all_customers = (c.fetchone() or [0])[0] or 0

        # Bước 1: Tìm danh sách KH có sản lượng = 0 liên tiếp trong 3 tháng T1, T2, T3
        # Bước 2: So sánh danh sách đó với tổng danh sách KH của tháng T4 (m4)
        sql = f'''
            WITH m1 AS (
                SELECT maKhachHang
                FROM water_data
                WHERE nam = ? AND thang = ? AND maKhachHang != '' {extra_where}
                GROUP BY maKhachHang
                HAVING COALESCE(SUM(tieuThu), 0) <= 0
            ),
            m2 AS (
                SELECT maKhachHang
                FROM water_data
                WHERE nam = ? AND thang = ? AND maKhachHang != '' {extra_where}
                GROUP BY maKhachHang
                HAVING COALESCE(SUM(tieuThu), 0) <= 0
            ),
            m3 AS (
                SELECT 
                    maKhachHang,
                    MAX(tenKhachHang) as tenKhachHang,
                    MAX(UPPER(TRIM(donVi))) as donVi,
                    MAX(maTuyenDoc) as maTuyenDoc,
                    MAX(maPhamVi) as maPhamVi,
                    MAX(mucDich) as mucDich,
                    MAX(maDoiTuongGia) as maDoiTuongGia,
                    COALESCE(SUM(phiDuyTriDauNoi), 0) as phiDuyTriT3,
                    COALESCE(SUM(tongTien), 0) as tongTienT3
                FROM water_data
                WHERE nam = ? AND thang = ? AND maKhachHang != '' {extra_where}
                GROUP BY maKhachHang
                HAVING COALESCE(SUM(tieuThu), 0) <= 0
            ),
            zero_3m_list AS (
                SELECT m3.*
                FROM m3
                JOIN m1 ON m3.maKhachHang = m1.maKhachHang
                JOIN m2 ON m3.maKhachHang = m2.maKhachHang
            ),
            m4_total_list AS (
                SELECT 
                    maKhachHang,
                    MAX(tenKhachHang) as tenKhachHang,
                    MAX(UPPER(TRIM(donVi))) as donVi,
                    MAX(maTuyenDoc) as maTuyenDoc,
                    MAX(maPhamVi) as maPhamVi,
                    MAX(mucDich) as mucDich,
                    MAX(maDoiTuongGia) as maDoiTuongGia,
                    COALESCE(SUM(tieuThu), 0) as tieuThu,
                    COALESCE(SUM(thanhTien), 0) as thanhTien,
                    COALESCE(SUM(tongTien), 0) as tongTien
                FROM water_data
                WHERE nam = ? AND thang = ? AND maKhachHang != ''
                GROUP BY maKhachHang
            )
            SELECT 
                z.maKhachHang,
                z.tenKhachHang as tenKhachHang3m,
                z.donVi as donVi3m,
                z.maTuyenDoc as maTuyenDoc3m,
                z.maPhamVi as maPhamVi3m,
                z.mucDich as mucDich3m,
                z.maDoiTuongGia as maDoiTuongGia3m,
                z.phiDuyTriT3,
                z.tongTienT3,
                COALESCE(NULLIF(m4.tenKhachHang, ''), z.tenKhachHang) as tenKhachHang,
                COALESCE(NULLIF(m4.donVi, ''), z.donVi) as donVi,
                COALESCE(NULLIF(m4.maTuyenDoc, ''), z.maTuyenDoc) as maTuyenDoc,
                COALESCE(NULLIF(m4.maPhamVi, ''), z.maPhamVi) as maPhamVi,
                COALESCE(NULLIF(m4.mucDich, ''), z.mucDich) as mucDich,
                COALESCE(NULLIF(m4.maDoiTuongGia, ''), z.maDoiTuongGia) as maDoiTuongGia,
                CASE WHEN m4.maKhachHang IS NOT NULL THEN 1 ELSE 0 END as inM4TotalList,
                COALESCE(m4.tieuThu, 0) as tieuThuM4,
                COALESCE(m4.thanhTien, 0) as thanhTienM4,
                COALESCE(m4.tongTien, 0) as tongTienM4
            FROM zero_3m_list z
            LEFT JOIN m4_total_list m4 ON z.maKhachHang = m4.maKhachHang
        '''
        query_params = (
            [y1, m1] + filter_params +
            [y2, m2] + filter_params +
            [y3, m3] + filter_params +
            [y4, m4]
        )
        c.execute(sql, query_params)
        rows = c.fetchall()

        zero_3m_customers = []
        active_m4 = []
        cancelled_m4 = []
        active_gt_zero_count = 0
        active_eq_zero_count = 0

        for r in rows:
            ma_kh = r['maKhachHang'] or ''
            ten_kh = r['tenKhachHang'] or ''
            if search_term:
                if search_term not in ma_kh.lower() and search_term not in ten_kh.lower():
                    continue

            in_m4 = bool(r['inM4TotalList'])
            sl_m4 = float(r['tieuThuM4'] or 0)
            tt_m4 = float(r['thanhTienM4'] or 0)
            tong_m4 = float(r['tongTienM4'] or 0)

            item_3m = {
                'maKhachHang': ma_kh,
                'tenKhachHang': r['tenKhachHang3m'] or ten_kh,
                'donVi': r['donVi3m'] or '',
                'maTuyenDoc': r['maTuyenDoc3m'] or '',
                'maPhamVi': r['maPhamVi3m'] or '',
                'mucDich': r['mucDich3m'] or '',
                'maDoiTuongGia': r['maDoiTuongGia3m'] or '',
                'slT1': 0,
                'slT2': 0,
                'slT3': 0,
                'phiDuyTriT3': float(r['phiDuyTriT3'] or 0),
                'tongTienT3': float(r['tongTienT3'] or 0),
                'inM4': in_m4,
                'slT4': sl_m4 if in_m4 else None,
                'ketQuaSoSanhM4': 'Có phát sinh sản lượng' if in_m4 else 'Khách hàng hủy'
            }
            zero_3m_customers.append(item_3m)

            item_compare = {
                'maKhachHang': ma_kh,
                'tenKhachHang': ten_kh,
                'donVi': r['donVi'] or '',
                'maTuyenDoc': r['maTuyenDoc'] or '',
                'maPhamVi': r['maPhamVi'] or '',
                'mucDich': r['mucDich'] or '',
                'maDoiTuongGia': r['maDoiTuongGia'] or '',
                'slT1': 0,
                'slT2': 0,
                'slT3': 0,
                'slT4': sl_m4 if in_m4 else None,
                'tieuThu': sl_m4,
                'thanhTien': tt_m4,
                'tongTien': tong_m4,
                'phiDuyTriT3': float(r['phiDuyTriT3'] or 0),
                'tongTienT3': float(r['tongTienT3'] or 0),
            }

            if in_m4:
                # Có trong tổng danh sách khách hàng tháng thứ 4 -> tính là có phát sinh sản lượng (dù SL = 0 hay > 0)
                item_compare['trangThaiM4'] = 'Có phát sinh sản lượng'
                active_m4.append(item_compare)
                if sl_m4 > 0:
                    active_gt_zero_count += 1
                else:
                    active_eq_zero_count += 1
            else:
                # Không có trong tổng danh sách khách hàng tháng thứ 4 -> tính là khách hàng hủy
                item_compare['trangThaiM4'] = 'Khách hàng hủy'
                cancelled_m4.append(item_compare)

        zero_3m_customers.sort(key=lambda x: (x['donVi'], x['maTuyenDoc'], x['maKhachHang']))
        active_m4.sort(key=lambda x: (-x['tieuThu'], x['donVi'], x['maKhachHang']))
        cancelled_m4.sort(key=lambda x: (x['donVi'], x['maTuyenDoc'], x['maKhachHang']))

        total_active_vol = sum(x['tieuThu'] for x in active_m4)
        total_active_thanh_tien = sum(x['thanhTien'] for x in active_m4)
        total_active_tong_tien = sum(x['tongTien'] for x in active_m4)

        res_obj = {
            'periods': periods,
            'missingPeriods': missing_periods,
            'total3mZero': len(zero_3m_customers),
            'totalM4AllCustomers': total_m4_all_customers,
            'activeM4Count': len(active_m4),
            'activeGtZeroCount': active_gt_zero_count,
            'activeEqZeroCount': active_eq_zero_count,
            'activeM4TotalVol': total_active_vol,
            'activeM4TotalThanhTien': total_active_thanh_tien,
            'activeM4TotalTongTien': total_active_tong_tien,
            'cancelledM4Count': len(cancelled_m4),
            'zero3mCustomers': zero_3m_customers,
            'activeM4Customers': active_m4,
            'cancelledM4Customers': cancelled_m4,
        }

        if ckey:
            with _CACHE_LOCK:
                _QUERY_CACHE[ckey] = res_obj
                if len(_QUERY_CACHE) > _CACHE_MAX_SIZE:
                    _QUERY_CACHE.popitem(last=False)

        return res_obj
    finally:
        conn.close()


def query_summary_matrix(payload):
    """Tổng hợp ma trận đơn vị x năm x tháng siêu nhanh từ water_cube (hoặc water_data nếu có searchTerm)."""
    conn = get_connection()
    try:
        c = conn.cursor()
        search_term = (payload.get('searchTerm') or '').strip() if payload else ''
        where_sql, params = build_where_clause(payload or {})
        tbl = 'water_data' if search_term else 'water_cube'
        sql = f'''
            SELECT
                UPPER(TRIM(donVi)) AS donVi,
                nam,
                thang,
                COALESCE(SUM(tieuThu), 0) AS tieuThu,
                COALESCE(SUM(tongTien), 0) AS tongTien
            FROM {tbl}
            {where_sql}
            GROUP BY UPPER(TRIM(donVi)), nam, thang
            ORDER BY nam ASC, thang ASC, donVi ASC
        '''
        c.execute(sql, params)
        return [
            {
                'donVi': r['donVi'] or '',
                'nam': r['nam'],
                'thang': r['thang'],
                'tieuThu': float(r['tieuThu'] or 0),
                'tongTien': float(r['tongTien'] or 0),
            }
            for r in c.fetchall()
        ]
    finally:
        conn.close()


def iter_detail_rows_for_export(payload, batch_size=5000):
    """Generator trả về từng lô bản ghi chi tiết từ SQLite để stream CSV không tốn RAM."""
    conn = get_connection()
    try:
        c = conn.cursor()
        where_sql, params = build_where_clause(payload or {})
        sql = f'''
            SELECT
                nam, thang, UPPER(TRIM(donVi)), maTuyenDoc, maPhamVi,
                maKhachHang, tenKhachHang, mucDich, maDoiTuongGia,
                tieuThu, thanhTien, phiVAT, phiBVMT, phiDuyTriDauNoi, tongTien
            FROM water_data
            {where_sql}
            ORDER BY nam DESC, thang DESC, maKhachHang ASC
        '''
        c.execute(sql, params)
        while True:
            batch = c.fetchmany(batch_size)
            if not batch:
                break
            yield batch
    finally:
        conn.close()
