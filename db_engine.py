import os
import sys
import sqlite3

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.db')

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def build_where_clause(payload, prefix=""):
    conditions = []
    params = []

    def add_in(field, key, is_int=False):
        vals = payload.get(key)
        if vals and isinstance(vals, list) and len(vals) > 0:
            if is_int:
                vals = [int(v) for v in vals if str(v).isdigit()]
                if not vals:
                    return
            placeholders = ','.join(['?'] * len(vals))
            conditions.append(f"{prefix}{field} IN ({placeholders})")
            params.extend(vals)

    add_in('donVi', 'donVi')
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


_FILTER_OPTIONS_CACHE = None

def get_filter_options(payload=None):
    global _FILTER_OPTIONS_CACHE
    is_empty_payload = not payload or all(not payload.get(k) for k in ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'nam', 'thang'])
    
    if is_empty_payload and _FILTER_OPTIONS_CACHE is not None:
        return _FILTER_OPTIONS_CACHE

    conn = get_connection()
    c = conn.cursor()
    try:
        where_sql, params = build_where_clause(payload) if (payload and not is_empty_payload) else ("", [])

        
        def fetch_distinct(field, order_asc=True):
            order = "ASC" if order_asc else "DESC"
            sql = f"SELECT DISTINCT {field} FROM water_data {where_sql} AND {field} IS NOT NULL AND {field} != '' ORDER BY {field} {order}" if where_sql else f"SELECT DISTINCT {field} FROM water_data WHERE {field} IS NOT NULL AND {field} != '' ORDER BY {field} {order}"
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
    conn = get_connection()
    c = conn.cursor()
    try:
        where_sql, params = build_where_clause(payload)

        # 1. Summary aggregations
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
        c.execute(f"SELECT DISTINCT nam FROM water_data {where_sql} AND nam > 0 ORDER BY nam DESC" if where_sql else "SELECT DISTINCT nam FROM water_data WHERE nam > 0 ORDER BY nam DESC", params)
        available_years = [r[0] for r in c.fetchall()]

        year_now = available_years[0] if len(available_years) > 0 else 0
        year_prev = available_years[1] if len(available_years) > 1 else 0

        months_now = []
        if year_now > 0:
            m_sql = f"SELECT DISTINCT thang FROM water_data {where_sql} AND nam = ? AND thang > 0 ORDER BY thang ASC" if where_sql else "SELECT DISTINCT thang FROM water_data WHERE nam = ? AND thang > 0 ORDER BY thang ASC"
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
            group_expr = "CASE WHEN thang <= 6 THEN '6 Tháng đầu năm (H1)' ELSE '6 Tháng cuối năm (H2)' END" if group_col == 'banNien' else group_col
            
            # Subquery to aggregate values
            # Handle comparable filter for YoY
            comp_where = where_sql
            comp_params = list(params)
            if yoy_metadata and months_now:
                # filter year_prev to only include months_now
                m_placeholders = ','.join(['?'] * len(months_now))
                cond_prev = f"(nam != ? OR thang IN ({m_placeholders}))"
                comp_where = (comp_where + f" AND {cond_prev}") if comp_where else f"WHERE {cond_prev}"
                comp_params.extend([year_prev] + months_now)

            # Determine max month for customer counting
            max_m_expr = "nam || '_' || " + group_expr if group_col == 'banNien' else ("nam" if group_col != 'thang' else "nam || '_' || thang")
            
            # Query grouped totals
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

        # 4. Detail Records (Pagination)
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

        return {
            'summary': summary,
            'grouped_records': stat_grouped,
            'detail_records': detail_records,
            'yoy_metadata': yoy_metadata,
            'total_detail': tong_hoa_don,
            'currentPage': page,
            'totalPages': total_pages
        }
    finally:
        conn.close()

def query_customer_changes(payload):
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

        # Customers appearing strictly before Period B
        sql_earlier = f'''
            SELECT DISTINCT maKhachHang
            FROM water_data
            WHERE (nam < ? OR (nam = ? AND thang < ?)) {dv_cond}
        '''
        c.execute(sql_earlier, [nam_b, nam_b, thang_b] + dv_params)
        earlier_customers = set(r[0] for r in c.fetchall() if r[0])

        new_customers = []
        reinstated_customers = []
        cancelled_customers = []

        for code, r in kh_b.items():
            if code not in kh_a:
                if code in earlier_customers:
                    reinstated_customers.append(r)
                else:
                    new_customers.append(r)

        for code, r in kh_a.items():
            if code not in kh_b:
                cancelled_customers.append(r)

        limit = None if payload.get('isExport') else 100
        return {
            'totalA': len(kh_a),
            'totalB': len(kh_b),
            'newCount': len(new_customers),
            'reinstatedCount': len(reinstated_customers),
            'cancelledCount': len(cancelled_customers),
            'newCustomers': new_customers[:limit] if limit else new_customers,
            'reinstatedCustomers': reinstated_customers[:limit] if limit else reinstated_customers,
            'cancelledCustomers': cancelled_customers[:limit] if limit else cancelled_customers
        }
    finally:
        conn.close()

def query_top_volume_changes(payload):
    conn = get_connection()
    c = conn.cursor()
    try:
        conditions = []
        params = []
        for f in ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia']:
            vals = payload.get(f)
            if vals and isinstance(vals, list) and len(vals) > 0:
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
                    pct = ((sl_b - sl_a) / sl_a) * 100 if sl_a > 0 else 999999.0
                    results.append({
                        'maKhachHang': code,
                        'tenKhachHang': ten_kh,
                        'donVi': don_vi,
                        'mucDich': muc_dich,
                        'maTuyenDoc': ma_tuyen,
                        'slA': sl_a,
                        'slB': sl_b,
                        'delta': delta,
                        'pct': pct,
                        'isNew': is_new
                    })
            elif mode == 'decrease':
                drop = sl_a - sl_b
                if drop > 0 and drop >= min_vol:
                    pct = ((sl_a - sl_b) / sl_a) * 100 if sl_a > 0 else 0.0
                    results.append({
                        'maKhachHang': code,
                        'tenKhachHang': ten_kh,
                        'donVi': don_vi,
                        'mucDich': muc_dich,
                        'maTuyenDoc': ma_tuyen,
                        'slA': sl_a,
                        'slB': sl_b,
                        'delta': -drop,
                        'drop': drop,
                        'pct': pct
                    })

        if sort_by == 'percent':
            results.sort(key=lambda x: x['pct'], reverse=True)
        else:
            if mode == 'increase':
                results.sort(key=lambda x: x['delta'], reverse=True)
            else:
                results.sort(key=lambda x: x['drop'], reverse=True)

        top_n = len(results) if payload.get('isExport') else (int(payload.get('topN')) if payload.get('topN') else 20)
        sliced = results[:top_n]

        total_vol_diff = 0.0
        sum_pct = 0.0
        max_pct = 0.0
        count_pct = 0

        for r in results:
            v = r['delta'] if mode == 'increase' else r['drop']
            total_vol_diff += v
            if not r.get('isNew'):
                sum_pct += r['pct']
                if r['pct'] > max_pct:
                    max_pct = r['pct']
                count_pct += 1

        avg_pct = (sum_pct / count_pct) if count_pct > 0 else 0.0

        return {
            'mode': mode,
            'totalFound': len(results),
            'totalVolDiff': total_vol_diff,
            'avgPct': avg_pct,
            'maxPct': max_pct,
            'records': sliced
        }
    finally:
        conn.close()
