import os
import sys
import json
import sqlite3
import time
from flask import Flask, request, jsonify, send_from_directory

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

import db_engine

app = Flask(__name__, static_folder='.', static_url_path='')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data.db')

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

@app.route('/api/sync', methods=['POST'])
def api_sync():
    try:
        # Trigger build_db or check for new input files
        import build_db
        conn = db_engine.get_connection()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM water_data")
        count = c.fetchone()[0]
        conn.close()
        return jsonify({
            'status': 'ok',
            'message': f'Hệ thống đang hoạt động với {count:,} dòng dữ liệu SQLite.',
            'rowCount': count
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def run_server():
    port = 8000
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
        
    print("=" * 60)
    print("  HỆ THỐNG QUẢN LÝ THỐNG KÊ HÓA ĐƠN NƯỚC - LOCALHOST ENGINE")
    print(f"  * Database SQLite: data.db ({os.path.getsize(DB_PATH) / (1024*1024):.2f} MB)")
    print(f"  * Web Server URL : http://localhost:{port}")
    print("=" * 60)
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)

if __name__ == '__main__':
    run_server()
