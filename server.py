import os
import sys
import json
import csv
import io
import sqlite3
import time
from flask import Flask, request, jsonify, send_from_directory, Response, stream_with_context

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

import db_engine

app = Flask(__name__, static_folder='.', static_url_path='')
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # Giới hạn 500MB cho mỗi lần tải lên

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data.db')
UPLOAD_TMP_DIR = os.path.join(BASE_DIR, '.upload_tmp')

import gzip

@app.after_request
def compress_and_cache_response(response):
    # Không lưu cache cứng cho HTML/JS/CSS để trình duyệt luôn nhận giao diện mới nhất
    if request.path == '/' or request.path.endswith(('.html', '.js', '.css')):
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    elif request.path.endswith(('.ico', '.woff2', '.png', '.jpg')):
        response.headers['Cache-Control'] = 'public, max-age=3600'
    
    # Nén Gzip tự động nếu client hỗ trợ và response đủ lớn (> 500 bytes)
    if response.status_code < 200 or response.status_code >= 300 or response.direct_passthrough or response.is_streamed:
        return response
    
    accept_encoding = request.headers.get('Accept-Encoding', '')
    if 'gzip' not in accept_encoding.lower():
        return response

    content_type = response.headers.get('Content-Type', '')
    if any(t in content_type for t in ['application/json', 'text/html', 'text/javascript', 'application/javascript', 'text/css']):
        data = response.get_data()
        if len(data) >= 500:
            compressed = gzip.compress(data, compresslevel=6)
            response.set_data(compressed)
            response.headers['Content-Encoding'] = 'gzip'
            response.headers['Content-Length'] = len(compressed)
            response.headers['Vary'] = 'Accept-Encoding'

    return response

@app.route('/')
def index():
    return send_from_directory(BASE_DIR, 'index.html')

@app.route('/<path:filename>')
def static_files(filename):
    return send_from_directory(BASE_DIR, filename)

@app.route('/api/status', methods=['GET'])
def api_status():
    try:
        conn = db_engine.get_connection()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM water_data")
        count = c.fetchone()[0]
        conn.close()
        
        db_size_mb = os.path.getsize(DB_PATH) / (1024 * 1024) if os.path.exists(DB_PATH) else 0
        return jsonify({
            'status': 'ok',
            'server': 'Python SQLite Localhost Engine',
            'totalRecords': count,
            'dbSizeMB': round(db_size_mb, 2)
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/filter-options', methods=['GET', 'POST'])
def api_filter_options():
    try:
        payload = request.get_json(silent=True) or {}
        options = db_engine.get_filter_options(payload)
        return jsonify(options)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/query', methods=['POST'])
def api_query():
    try:
        payload = request.get_json(force=True) or {}
        res = db_engine.query_water_data(payload)
        return jsonify(res)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/customer-changes', methods=['POST'])
def api_customer_changes():
    try:
        payload = request.get_json(force=True) or {}
        res = db_engine.query_customer_changes(payload)
        return jsonify(res)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/top-growth', methods=['POST'])
def api_top_growth():
    try:
        payload = request.get_json(force=True) or {}
        res = db_engine.query_top_volume_changes(payload)
        return jsonify(res)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/zero-volume-check', methods=['POST'])
def api_zero_volume_check():
    try:
        payload = request.get_json(force=True) or {}
        res = db_engine.query_zero_volume_customers(payload)
        return jsonify(res)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/summary-matrix', methods=['POST'])
def api_summary_matrix():
    try:
        payload = request.get_json(silent=True) or {}
        rows = db_engine.query_summary_matrix(payload)
        return jsonify({'rows': rows})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/export-detail-csv', methods=['POST'])
def api_export_detail_csv():
    try:
        payload = request.get_json(silent=True) or {}
        headers = [
            "Năm", "Tháng", "Mã đơn vị", "Mã tuyến đọc", "Mã phạm vi",
            "Mã khách hàng", "Tên khách hàng", "Mục đích", "Mã đối tượng giá",
            "Sản lượng (m³)", "Thành tiền", "Thuế VAT", "Phí BVMT",
            "Phí duy trì đấu nối", "Tổng tiền"
        ]

        def generate():
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(headers)
            yield '\ufeff' + buf.getvalue()
            buf.seek(0)
            buf.truncate(0)
            for batch in db_engine.iter_detail_rows_for_export(payload):
                for r in batch:
                    writer.writerow([
                        r[0], r[1], r[2] or '', r[3] or '', r[4] or '',
                        r[5] or '', r[6] or '', r[7] or '', r[8] or '',
                        r[9] or 0, r[10] or 0, r[11] or 0, r[12] or 0,
                        r[13] or 0, r[14] or 0
                    ])
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate(0)

        return Response(
            stream_with_context(generate()),
            mimetype='text/csv; charset=utf-8',
            headers={
                'Content-Disposition': 'attachment; filename="bao_cao_chi_tiet.csv"',
                'Cache-Control': 'no-cache, no-store, must-revalidate'
            }
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/sync', methods=['POST'])
def api_sync():
    try:
        import build_db
        payload = request.get_json(silent=True) or {}
        force = payload.get('force', False)
        with build_db.DB_WRITE_LOCK:
            conn = db_engine.get_connection()
            try:
                new_synced = build_db.sync_input_folder(conn, force=force)
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM water_data")
                count = c.fetchone()[0]
            finally:
                conn.close()
        return jsonify({
            'status': 'ok',
            'newSynced': new_synced,
            'message': f'Đồng bộ hoàn tất! Đã cập nhật {new_synced} file. Tổng cộng: {count:,} dòng dữ liệu.',
            'rowCount': count
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/upload', methods=['POST'])
def api_upload():
    """
    Nhận một hoặc nhiều file Excel (.xlsb/.xlsx/.xls) từ web (multipart field 'files'),
    lưu vào input/<năm>/<tháng>.<ext> và cập nhật ngay vào SQLite data.db.
    Tham số tuỳ chọn (form): nam, thang -> ép Năm/Tháng nếu file không có thông tin này.
    """
    import tempfile
    import build_db

    files = [f for f in request.files.getlist('files') if f and f.filename]
    if not files:
        return jsonify({'status': 'error', 'error': 'Không có file nào được gửi lên.'}), 400

    override_year = request.form.get('nam', default=0, type=int) or 0
    override_month = request.form.get('thang', default=0, type=int) or 0
    if override_month and not (1 <= override_month <= 12):
        return jsonify({'status': 'error', 'error': 'Tháng không hợp lệ (1-12).'}), 400

    os.makedirs(UPLOAD_TMP_DIR, exist_ok=True)
    results = []
    t0 = time.time()
    try:
        with build_db.DB_WRITE_LOCK:
            conn = db_engine.get_connection()
            try:
                for f in files:
                    name = f.filename
                    ext = os.path.splitext(name)[1].lower()
                    if ext not in build_db.EXCEL_EXTS:
                        results.append({'file': name, 'status': 'error',
                                        'message': 'Chỉ hỗ trợ file .xlsb, .xlsx, .xls'})
                        continue
                    fd, tmp_path = tempfile.mkstemp(suffix=ext, dir=UPLOAD_TMP_DIR)
                    os.close(fd)
                    try:
                        f.save(tmp_path)
                        info = build_db.import_uploaded_file(conn, tmp_path, name, override_year, override_month)
                        periods_txt = ', '.join(f"{p['thang']:02d}/{p['nam']}" for p in info['periods'])
                        print(f"[+] Upload: {name} -> input/{info['relPath']} ({info['rows']:,} dòng, kỳ {periods_txt})")
                        results.append({'file': name, 'status': 'ok', **info})
                    except Exception as ex:
                        import traceback
                        traceback.print_exc()
                        results.append({'file': name, 'status': 'error', 'message': str(ex)})
                    finally:
                        if os.path.exists(tmp_path):
                            os.remove(tmp_path)

                ok_count = sum(1 for r in results if r['status'] == 'ok')
                if ok_count:
                    build_db.finalize_after_import(conn)
                total = conn.execute("SELECT COUNT(*) FROM water_data").fetchone()[0]
            finally:
                conn.close()

        return jsonify({
            'status': 'ok' if ok_count else 'error',
            'imported': ok_count,
            'failed': len(results) - ok_count,
            'results': results,
            'totalRecords': total,
            'elapsedSec': round(time.time() - t0, 2),
        }), (200 if ok_count else 400)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'status': 'error', 'error': str(e), 'results': results}), 500

def run_server():
    port = 8000
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
        
    # Tự động kiểm tra và đồng bộ input folder khi khởi động
    try:
        import build_db
        with build_db.DB_WRITE_LOCK:
            conn = db_engine.get_connection()
            new_synced = build_db.sync_input_folder(conn)
            conn.close()
        if new_synced > 0:
            print(f"  * Đã tự động đồng bộ {new_synced} file mới/cập nhật từ thư mục input!")
    except Exception as e:
        print(f"  [!] Lỗi kiểm tra đồng bộ input khi khởi động: {e}")

    print("=" * 60)
    print("  HỆ THỐNG QUẢN LÝ THỐNG KÊ HÓA ĐƠN NƯỚC - LOCALHOST ENGINE")
    print(f"  * Database SQLite: data.db ({os.path.getsize(DB_PATH) / (1024*1024):.2f} MB)")
    print(f"  * Web Server URL : http://localhost:{port}")
    print("=" * 60)
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)

if __name__ == '__main__':
    run_server()
