// Client-side data engine for Project 4 Github Pages
// ========================
// IndexedDB Helper
// ========================
const DB_NAME = 'WaterDataDB';
const STORE_NAME = 'WaterDataStore';
const DB_VERSION = 2;

window.dbPromise = new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onerror = (event) => reject(event.target.error);
    request.onsuccess = (event) => resolve(event.target.result);
    request.onupgradeneeded = (event) => {
        const db = event.target.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
            db.createObjectStore(STORE_NAME);
        }
        if (!db.objectStoreNames.contains('UserStore')) {
            db.createObjectStore('UserStore');
        }
    };
});

window.saveToIDB = async function(data) {
    try {
        const db = await window.dbPromise;
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([STORE_NAME], 'readwrite');
            const store = transaction.objectStore(STORE_NAME);
            const request = store.put(data, 'allData');
            request.onsuccess = () => resolve();
            request.onerror = (e) => reject(e.target.error);
        });
    } catch (err) {
        console.error("Lỗi khi lưu vào IndexedDB:", err);
    }
};

window.loadFromIDB = async function() {
    try {
        const db = await window.dbPromise;
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([STORE_NAME], 'readonly');
            const store = transaction.objectStore(STORE_NAME);
            const request = store.get('allData');
            request.onsuccess = () => resolve(request.result);
            request.onerror = (e) => reject(e.target.error);
        });
    } catch (err) {
        console.error("Lỗi khi tải từ IndexedDB:", err);
        return null;
    }
};

window.clearIDB = async function() {
    try {
        const db = await window.dbPromise;
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([STORE_NAME], 'readwrite');
            const store = transaction.objectStore(STORE_NAME);
            const request = store.clear();
            request.onsuccess = () => resolve();
            request.onerror = (e) => reject(e.target.error);
        });
    } catch (err) {
        console.error("Lỗi khi xóa IndexedDB:", err);
    }
};

window.saveGithubMetaToIDB = async function(meta) {
    try {
        const db = await window.dbPromise;
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([STORE_NAME], 'readwrite');
            const store = transaction.objectStore(STORE_NAME);
            const request = store.put(meta, 'githubMeta');
            request.onsuccess = () => resolve();
            request.onerror = (e) => reject(e.target.error);
        });
    } catch (err) {
        console.error("Lỗi khi lưu GitHub meta:", err);
    }
};

window.loadGithubMetaFromIDB = async function() {
    try {
        const db = await window.dbPromise;
        return new Promise((resolve, reject) => {
            const transaction = db.transaction([STORE_NAME], 'readonly');
            const store = transaction.objectStore(STORE_NAME);
            const request = store.get('githubMeta');
            request.onsuccess = () => resolve(request.result);
            request.onerror = (e) => reject(e.target.error);
        });
    } catch (err) {
        return null;
    }
};

window.updateGithubSyncUIStatus = function(statusMsg, isError = false) {
    const el = document.getElementById('github-sync-status');
    if (el) {
        el.innerText = statusMsg;
        el.className = isError 
            ? 'text-[11px] text-red-500 font-medium mt-1 block' 
            : 'text-[11px] text-emerald-600 font-medium mt-1 flex items-center gap-1 block';
    }
};

// Helper utilities for data parsing
function getRowVal(r, keys) {
    for (let k of keys) {
        if (r[k] !== undefined && r[k] !== null && r[k] !== "") {
            return r[k];
        }
    }
    return undefined;
}

function parseNum(val) {
    if (val === null || val === undefined || val === '') return 0;
    if (typeof val === 'number') return isNaN(val) ? 0 : val;
    let str = val.toString().trim().replace(/,/g, '');
    let n = parseFloat(str);
    return isNaN(n) ? 0 : n;
}

function parseIntNum(val) {
    let n = parseNum(val);
    return Math.round(n);
}

function extractYearAndMonthFromPath(pathOrName) {
    let year = 0;
    let month = 0;

    const normalized = pathOrName.replace(/\\/g, '/');

    // Extract 4-digit year from directory path or filename (e.g. 2025/01.xlsb -> 2025)
    const yearMatch = normalized.match(/(?:^|\/)(20\d\d)(?:\/|_|-|\b)/);
    if (yearMatch) {
        year = parseInt(yearMatch[1]);
    } else {
        const anyYear = normalized.match(/\b(20\d\d)\b/);
        if (anyYear) year = parseInt(anyYear[1]);
    }

    // Extract month from filename (e.g. 01.xlsb, 1.xlsx)
    const filename = normalized.split('/').pop();
    const monthMatch = filename.match(/(?:^|[^\d])(\d{1,2})\.(?:xls|xlsx|xlsb)$/i);
    if (monthMatch) {
        let m = parseInt(monthMatch[1]);
        if (m >= 1 && m <= 12) month = m;
    }

    return { year, month };
}

function mapExcelRow(r, defaultNam = 0, defaultThang = 0) {
    let donViRaw = getRowVal(r, ['donVi', 'Đơn vị', 'donvi', 'ĐƠN VỊ', 'ĐV']) || "";
    let maKH = getRowVal(r, ['maKhachHang', 'Mã khách hàng', 'Mã KH', 'MA_KH', 'makhachhang']) || "";
    let tenKH = getRowVal(r, ['tenKhachHang', 'Tên khách hàng', 'Tên KH', 'TEN_KH', 'tenkhachhang']) || "";
    
    let nam = parseIntNum(getRowVal(r, ['nam', 'Năm', 'NAM']));
    if (!nam || nam === 0) nam = defaultNam;

    let thang = parseIntNum(getRowVal(r, ['thang', 'Tháng', 'THANG']));
    if (!thang || thang === 0) thang = defaultThang;

    let maTuyen = getRowVal(r, ['maTuyenDoc', 'Mã tuyến đọc', 'Mã tuyến', 'Tuyến đọc', 'matuyendoc']) || "";
    let maPhamVi = getRowVal(r, ['maPhamVi', 'Mã phạm vi', 'Phạm vi', 'maphamvi']) || "";
    let mucDich = getRowVal(r, ['mucDich', 'Mục đích SD', 'Mục đích sử dụng', 'Mục đích', 'mucdich']) || "";
    let maDoiTuongGia = getRowVal(r, ['maDoiTuongGia', 'Mã đối tượng giá', 'Đối tượng giá', 'Mức giá', 'madoituonggia']) || "";
    
    let tieuThu = parseNum(getRowVal(r, ['tieuThu', 'Tiêu thụ', 'Sản lượng', 'SL', 'tieuthu']));
    let thanhTien = parseNum(getRowVal(r, ['thanhTien', 'Thành tiền', 'Thành Tiền', 'thanhtien']));
    let phiVAT = parseNum(getRowVal(r, ['phiVAT', 'Phí VAT', 'VAT', 'phivat']));
    let phiBVMT = parseNum(getRowVal(r, ['phiBVMT', 'Phí BVMT', 'BVMT', 'Phí bảo vệ môi trường', 'phibvmt']));
    let tongTien = parseNum(getRowVal(r, ['tongTien', 'Tổng tiền', 'Tổng cộng', 'TongTien', 'tongtien']));
    
    if (tongTien === 0 && (thanhTien > 0 || phiVAT > 0 || phiBVMT > 0)) {
        tongTien = thanhTien + phiVAT + phiBVMT;
    }

    return {
        donVi: donViRaw.toString().trim().toUpperCase(),
        maKhachHang: maKH.toString().trim(),
        tenKhachHang: tenKH.toString().trim(),
        nam,
        thang,
        maTuyenDoc: maTuyen.toString().trim(),
        maPhamVi: maPhamVi.toString().trim(),
        mucDich: mucDich.toString().trim(),
        maDoiTuongGia: maDoiTuongGia.toString().trim(),
        tieuThu,
        thanhTien,
        phiVAT,
        phiBVMT,
        tongTien
    };
}

// ========================
// Global Data Container
// ========================
window.allData = [];

function getUniqueValues(data, field) {
    const set = new Set();
    for (let i = 0; i < data.length; i++) {
        if (data[i][field]) set.add(data[i][field]);
    }
    return Array.from(set).sort();
}

window.isLocalhostApi = false;
window.isStaticGitHubPages = false;

window.mockApiFilters = async function(payload) {
    if (window.isLocalhostApi) {
        try {
            const res = await fetch('/api/filter-options', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload || {})
            });
            if (res.ok) return await res.json();
        } catch (err) {
            console.warn("Lỗi gọi /api/filter-options, dùng fallback client:", err);
        }
    }

    if (window.staticEngine && window.staticEngine.isAvailable) {
        const filters = window.staticEngine.getFilters(payload);
        if (filters) return filters;
    }

    let filtered = window.allData || [];
    if (payload.donVi && payload.donVi.length) filtered = filtered.filter(r => payload.donVi.includes(r.donVi));
    if (payload.maTuyenDoc && payload.maTuyenDoc.length) filtered = filtered.filter(r => payload.maTuyenDoc.includes(r.maTuyenDoc));
    if (payload.maPhamVi && payload.maPhamVi.length) filtered = filtered.filter(r => payload.maPhamVi.includes(r.maPhamVi));
    if (payload.mucDich && payload.mucDich.length) filtered = filtered.filter(r => payload.mucDich.includes(r.mucDich));
    if (payload.maDoiTuongGia && payload.maDoiTuongGia.length) filtered = filtered.filter(r => payload.maDoiTuongGia.includes(r.maDoiTuongGia));
    if (payload.nam && payload.nam.length) filtered = filtered.filter(r => payload.nam.includes(r.nam));
    if (payload.thang && payload.thang.length) filtered = filtered.filter(r => payload.thang.includes(r.thang));

    return {
        donVi: getUniqueValues(filtered, 'donVi'),
        maTuyenDoc: getUniqueValues(filtered, 'maTuyenDoc'),
        maPhamVi: getUniqueValues(filtered, 'maPhamVi'),
        mucDich: getUniqueValues(filtered, 'mucDich'),
        maDoiTuongGia: getUniqueValues(filtered, 'maDoiTuongGia'),
        nam: getUniqueValues(filtered, 'nam').sort((a,b)=>b-a),
        thang: getUniqueValues(filtered, 'thang').sort((a,b)=>a-b)
    };
};

window.mockApiQuery = async function(payload) {
    if (window.isLocalhostApi) {
        try {
            const res = await fetch('/api/query', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload || {})
            });
            if (res.ok) return await res.json();
        } catch (err) {
            console.warn("Lỗi gọi /api/query, dùng fallback client:", err);
        }
    }

    if (window.staticEngine && window.staticEngine.isAvailable) {
        const res = await window.staticEngine.query(payload);
        if (res) return res;
    }

    let df = window.allData || [];
    let stat_grouped = [];
    let yoy_metadata = null;
    
    if (payload.donVi && payload.donVi.length) df = df.filter(r => payload.donVi.includes(r.donVi));

    if (payload.maTuyenDoc && payload.maTuyenDoc.length) df = df.filter(r => payload.maTuyenDoc.includes(r.maTuyenDoc));
    if (payload.maPhamVi && payload.maPhamVi.length) df = df.filter(r => payload.maPhamVi.includes(r.maPhamVi));
    if (payload.mucDich && payload.mucDich.length) df = df.filter(r => payload.mucDich.includes(r.mucDich));
    if (payload.maDoiTuongGia && payload.maDoiTuongGia.length) df = df.filter(r => payload.maDoiTuongGia.includes(r.maDoiTuongGia));
    if (payload.nam && payload.nam.length) df = df.filter(r => payload.nam.includes(r.nam));
    if (payload.thang && payload.thang.length) df = df.filter(r => payload.thang.includes(r.thang));

    
    if (payload.searchTerm) {
        const term = payload.searchTerm.toLowerCase();
        df = df.filter(r => (r.maKhachHang && r.maKhachHang.toString().toLowerCase().includes(term)) || 
                            (r.tenKhachHang && r.tenKhachHang.toString().toLowerCase().includes(term)));
    }

    let tongSảnLượng = 0, tongThànhTiền = 0, tongVAT = 0, tongPhíBVMT = 0, tongTiền = 0;
    df.forEach(r => {
        tongSảnLượng += parseNum(r.tieuThu);
        tongThànhTiền += parseNum(r.thanhTien);
        tongVAT += parseNum(r.phiVAT);
        tongPhíBVMT += parseNum(r.phiBVMT);
        tongTiền += parseNum(r.tongTien);
    });

    let tongKháchHàng = 0;
    if (df.length > 0) {
        const maxThangPerYear = {};
        df.forEach(r => {
            if (!maxThangPerYear[r.nam] || r.thang > maxThangPerYear[r.nam]) {
                maxThangPerYear[r.nam] = r.thang;
            }
        });
        const dfLastMonthYr = df.filter(r => r.thang === maxThangPerYear[r.nam]);
        const uniqueKH = new Set(dfLastMonthYr.map(r => r.maKhachHang));
        tongKháchHàng = uniqueKH.size;
    }

    const summary = {
        tongSảnLượng, tongThànhTiền, tongVAT, tongPhíBVMT, tongTiền,
        tongKháchHàng, tongHóaĐơn: df.length
    };

    let groupCol = payload.groupBy;
    const validGroups = ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'nam', 'thang', 'banNien'];
    if (!validGroups.includes(groupCol)) groupCol = 'donVi';
    
    const availableYears = Array.from(new Set(df.map(r => r.nam))).filter(y => y > 0).sort((a,b) => b - a);
    let year_now = availableYears[0] || 0;
    let year_prev = availableYears[1] || 0;
    
    // Find months present in year_now (target year)
    let months_now = new Set();
    if (year_now > 0) {
        df.filter(r => r.nam === year_now).forEach(r => {
            if (r.thang > 0) months_now.add(r.thang);
        });
    }

    if (year_now > 0 && year_prev > 0) {
        yoy_metadata = { year_now, year_prev, months_now: Array.from(months_now).sort((a,b)=>a-b) };
    }

    if (df.length > 0) {
        if (groupCol === 'banNien') {
            df = df.map(r => ({...r, banNien: r.thang <= 6 ? '6 Tháng đầu năm (H1)' : '6 Tháng cuối năm (H2)'}));
        }

        // For YoY comparison: filter year_prev rows to ONLY include months present in year_now
        let dfComparable = df;
        if (yoy_metadata && months_now.size > 0) {
            dfComparable = df.filter(r => {
                if (r.nam === year_prev) {
                    return months_now.has(r.thang);
                }
                return true;
            });
        }

        let maxThangCache = {};
        if (groupCol === 'banNien') {
            dfComparable.forEach(r => {
                const key = r.nam + '_' + r.banNien;
                if (!maxThangCache[key] || r.thang > maxThangCache[key]) maxThangCache[key] = r.thang;
            });
        } else if (groupCol !== 'thang') {
            dfComparable.forEach(r => {
                const key = r.nam;
                if (!maxThangCache[key] || r.thang > maxThangCache[key]) maxThangCache[key] = r.thang;
            });
        }

        const groups = {};
        dfComparable.forEach(r => {
            const groupKey = groupCol === 'nam' ? r.nam : (r[groupCol] + '|' + r.nam);
            if (!groups[groupKey]) {
                groups[groupKey] = {
                    [groupCol]: r[groupCol],
                    nam: r.nam,
                    tieuThu: 0, thanhTien: 0, tongTien: 0,
                    khSet: new Set()
                };
            }
            groups[groupKey].tieuThu += parseNum(r.tieuThu);
            groups[groupKey].thanhTien += parseNum(r.thanhTien);
            groups[groupKey].tongTien += parseNum(r.tongTien);
            
            let isMaxMonth = false;
            if (groupCol === 'thang') isMaxMonth = true;
            else if (groupCol === 'banNien') isMaxMonth = (r.thang === maxThangCache[r.nam + '_' + r.banNien]);
            else isMaxMonth = (r.thang === maxThangCache[r.nam]);

            if (isMaxMonth && r.maKhachHang) {
                groups[groupKey].khSet.add(r.maKhachHang);
            }
        });

        let stat_df = Object.values(groups).map(g => {
            g.soKhachHang = g.khSet.size;
            delete g.khSet;
            return g;
        });

        if (groupCol !== 'nam') {
            if (yoy_metadata) {
                const pivot = {};
                stat_df.forEach(g => {
                    const gVal = g[groupCol];
                    if (!pivot[gVal]) pivot[gVal] = { [groupCol]: gVal };
                    
                    if (g.nam === year_now) {
                        pivot[gVal].soKhachHang = g.soKhachHang;
                        pivot[gVal].tieuThu = g.tieuThu;
                        pivot[gVal].thanhTien = g.thanhTien;
                        pivot[gVal].tongTien = g.tongTien;
                        pivot[gVal].hasDataNow = true;
                    } else if (g.nam === year_prev) {
                        pivot[gVal].soKhachHang_prev = g.soKhachHang;
                        pivot[gVal].tieuThu_prev = g.tieuThu;
                        pivot[gVal].thanhTien_prev = g.thanhTien;
                        pivot[gVal].tongTien_prev = g.tongTien;
                        pivot[gVal].hasDataPrev = true;
                    }
                });
                
                let resList = Object.values(pivot);

                // If grouping by month, ONLY include months that exist in year_now (do not show missing future months!)
                if (groupCol === 'thang') {
                    resList = resList.filter(p => p.hasDataNow);
                }

                stat_grouped = resList.map(p => {
                    p.soKhachHang = p.soKhachHang || 0;
                    p.tieuThu = p.tieuThu || 0;
                    p.thanhTien = p.thanhTien || 0;
                    p.tongTien = p.tongTien || 0;
                    p.soKhachHang_prev = p.soKhachHang_prev || 0;
                    p.tieuThu_prev = p.tieuThu_prev || 0;
                    p.thanhTien_prev = p.thanhTien_prev || 0;
                    p.tongTien_prev = p.tongTien_prev || 0;
                    if (groupCol === 'thang') p.nam = year_now;
                    return p;
                });

                if (groupCol === 'thang') stat_grouped.sort((a,b) => a[groupCol] - b[groupCol]);
            } else {
                stat_grouped = stat_df.sort((a,b) => {
                    if (a.nam !== b.nam) return a.nam - b.nam;
                    return a[groupCol] < b[groupCol] ? -1 : 1;
                });
            }
        } else {
            stat_grouped = stat_df.sort((a,b) => a.nam - b.nam);
        }
    }

    const pageSize = payload.pageSize || 100;
    const page = payload.page || 1;
    const limit = payload.limit !== undefined ? payload.limit : pageSize;
    const offset = payload.offset !== undefined ? payload.offset : (page - 1) * pageSize;
    
    const detail_records = df.slice(offset, offset + limit);
    const totalPages = Math.ceil(df.length / pageSize) || 1;

    return {
        summary,
        grouped_records: stat_grouped,
        detail_records,
        yoy_metadata,
        total_detail: df.length,
        currentPage: page,
        totalPages: totalPages
    };
};

window.mockApiCustomerChanges = async function(payload) {
    if (window.isLocalhostApi) {
        try {
            const res = await fetch('/api/customer-changes', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload || {})
            });
            if (res.ok) {
                const data = await res.json();
                if (data) {
                    if (data.totalA === undefined) data.totalA = data.countA ?? 0;
                    if (data.totalB === undefined) data.totalB = data.countB ?? 0;
                    if (data.newCount === undefined) data.newCount = (data.newCustomers ? data.newCustomers.length : 0);
                    if (data.reinstatedCount === undefined) data.reinstatedCount = (data.reinstatedCustomers ? data.reinstatedCustomers.length : 0);
                    if (data.cancelledCount === undefined) data.cancelledCount = (data.cancelledCustomers ? data.cancelledCustomers.length : 0);
                }
                return data;
            }
        } catch (err) {
            console.warn("Lỗi gọi /api/customer-changes, dùng fallback client:", err);
        }
    }

    if (window.staticEngine && window.staticEngine.isAvailable) {
        const res = await window.staticEngine.customerChanges(payload);
        if (res) return res;
    }

    let df = window.allData || [];

    if (payload.donVi && payload.donVi.length) df = df.filter(r => payload.donVi.includes(r.donVi));
    
    const dfA = df.filter(r => r.nam === payload.namA && payload.thangA.includes(r.thang));
    const dfB = df.filter(r => r.nam === payload.namB && payload.thangB === r.thang);
    
    // Set of customer codes appearing in dataset strictly before Period B
    const earlierCustomers = new Set();
    df.forEach(r => {
        if (r.maKhachHang && (r.nam < payload.namB || (r.nam === payload.namB && r.thang < payload.thangB))) {
            earlierCustomers.add(r.maKhachHang);
        }
    });

    // For dfA, group by khachHang, taking max tieuThu (just a proxy for the customer)
    const khA = new Map();
    dfA.forEach(r => {
        if (r.maKhachHang) {
            if (!khA.has(r.maKhachHang)) khA.set(r.maKhachHang, r);
            else if (r.tieuThu > khA.get(r.maKhachHang).tieuThu) khA.set(r.maKhachHang, r);
        }
    });

    const khB = new Map();
    dfB.forEach(r => {
        if (r.maKhachHang) {
            if (!khB.has(r.maKhachHang)) khB.set(r.maKhachHang, r);
            else if (r.tieuThu > khB.get(r.maKhachHang).tieuThu) khB.set(r.maKhachHang, r);
        }
    });

    const totalA = khA.size;
    const totalB = khB.size;
    
    const newCustomers = [];
    const reinstatedCustomers = [];
    const cancelledCustomers = [];
    
    khB.forEach((val, key) => {
        if (!khA.has(key)) {
            // Customer is in Period B but NOT in Period A
            if (earlierCustomers.has(key)) {
                // Appeared in earlier months -> KH lắp lại (Reinstated customer)
                reinstatedCustomers.push(val);
            } else {
                // Never appeared in any earlier month -> KH mới hoàn toàn (Truly new customer)
                newCustomers.push(val);
            }
        }
    });

    khA.forEach((val, key) => {
        if (!khB.has(key)) {
            cancelledCustomers.push(val);
        }
    });
    
    const limit = payload.isExport ? undefined : 100;
    return {
        totalA, totalB,
        newCount: newCustomers.length,
        reinstatedCount: reinstatedCustomers.length,
        cancelledCount: cancelledCustomers.length,
        newCustomers: limit ? newCustomers.slice(0, limit) : newCustomers,
        reinstatedCustomers: limit ? reinstatedCustomers.slice(0, limit) : reinstatedCustomers,
        cancelledCustomers: limit ? cancelledCustomers.slice(0, limit) : cancelledCustomers
    };
};

window.mockApiTopVolumeChanges = async function(payload) {
    if (window.isLocalhostApi) {
        try {
            const res = await fetch('/api/top-growth', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload || {})
            });
            if (res.ok) return await res.json();
        } catch (err) {
            console.warn("Lỗi gọi /api/top-growth, dùng fallback client:", err);
        }
    }

    if (window.staticEngine && window.staticEngine.isAvailable) {
        const res = await window.staticEngine.topVolumeChanges(payload);
        if (res) return res;
    }

    let df = window.allData || [];

    if (payload.donVi && payload.donVi.length) df = df.filter(r => payload.donVi.includes(r.donVi));
    if (payload.maTuyenDoc && payload.maTuyenDoc.length) df = df.filter(r => payload.maTuyenDoc.includes(r.maTuyenDoc));
    if (payload.maPhamVi && payload.maPhamVi.length) df = df.filter(r => payload.maPhamVi.includes(r.maPhamVi));
    if (payload.mucDich && payload.mucDich.length) df = df.filter(r => payload.mucDich.includes(r.mucDich));
    if (payload.maDoiTuongGia && payload.maDoiTuongGia.length) df = df.filter(r => payload.maDoiTuongGia.includes(r.maDoiTuongGia));

    const thangAArr = Array.isArray(payload.thangA) ? payload.thangA : [payload.thangA];
    const thangBArr = Array.isArray(payload.thangB) ? payload.thangB : [payload.thangB];


    const dfA = df.filter(r => r.nam === payload.namA && thangAArr.includes(r.thang));
    const dfB = df.filter(r => r.nam === payload.namB && thangBArr.includes(r.thang));

    const mapA = new Map();
    dfA.forEach(r => {
        if (!r.maKhachHang) return;
        if (!mapA.has(r.maKhachHang)) {
            mapA.set(r.maKhachHang, { tieuThu: 0, tenKhachHang: r.tenKhachHang, donVi: r.donVi, mucDich: r.mucDich, maTuyenDoc: r.maTuyenDoc });
        }
        const item = mapA.get(r.maKhachHang);
        item.tieuThu += parseNum(r.tieuThu);
    });

    const mapB = new Map();
    dfB.forEach(r => {
        if (!r.maKhachHang) return;
        if (!mapB.has(r.maKhachHang)) {
            mapB.set(r.maKhachHang, { tieuThu: 0, tenKhachHang: r.tenKhachHang, donVi: r.donVi, mucDich: r.mucDich, maTuyenDoc: r.maTuyenDoc });
        }
        const item = mapB.get(r.maKhachHang);
        item.tieuThu += parseNum(r.tieuThu);
    });

    const allCustCodes = new Set([...mapA.keys(), ...mapB.keys()]);
    const results = [];

    const mode = payload.mode || 'increase';
    const minVol = parseNum(payload.minVolume) || 0;

    allCustCodes.forEach(code => {
        const itemA = mapA.get(code);
        const itemB = mapB.get(code);

        const slA = itemA ? itemA.tieuThu : 0;
        const slB = itemB ? itemB.tieuThu : 0;

        const tenKH = (itemB ? itemB.tenKhachHang : '') || (itemA ? itemA.tenKhachHang : '');
        const donVi = (itemB ? itemB.donVi : '') || (itemA ? itemA.donVi : '');
        const mucDich = (itemB ? itemB.mucDich : '') || (itemA ? itemA.mucDich : '');
        const maTuyenDoc = (itemB ? itemB.maTuyenDoc : '') || (itemA ? itemA.maTuyenDoc : '');

        const delta = slB - slA;

        if (mode === 'increase') {
            if (delta > 0 && delta >= minVol) {
                let pct = 0;
                let isNew = false;
                if (slA > 0) {
                    pct = ((slB - slA) / slA) * 100;
                } else {
                    isNew = true;
                    pct = 999999;
                }
                results.push({
                    maKhachHang: code,
                    tenKhachHang: tenKH,
                    donVi,
                    mucDich,
                    maTuyenDoc,
                    slA,
                    slB,
                    delta,
                    pct,
                    isNew
                });
            }
        } else if (mode === 'decrease') {
            const drop = slA - slB;
            if (drop > 0 && drop >= minVol) {
                let pct = 0;
                if (slA > 0) {
                    pct = ((slA - slB) / slA) * 100;
                } else {
                    pct = 0;
                }
                results.push({
                    maKhachHang: code,
                    tenKhachHang: tenKH,
                    donVi,
                    mucDich,
                    maTuyenDoc,
                    slA,
                    slB,
                    delta: -drop,
                    drop,
                    pct
                });
            }
        }
    });

    const sortBy = payload.sortBy || 'percent';
    if (sortBy === 'percent') {
        results.sort((a, b) => b.pct - a.pct);
    } else {
        if (mode === 'increase') {
            results.sort((a, b) => b.delta - a.delta);
        } else {
            results.sort((a, b) => b.drop - a.drop);
        }
    }

    const topN = payload.isExport ? results.length : (parseInt(payload.topN) || 20);
    const sliced = results.slice(0, topN);

    let totalVolDiff = 0;
    let sumPct = 0;
    let maxPct = 0;
    let countPct = 0;

    results.forEach(r => {
        const v = mode === 'increase' ? r.delta : r.drop;
        totalVolDiff += v;
        if (!r.isNew) {
            sumPct += r.pct;
            if (r.pct > maxPct) maxPct = r.pct;
            countPct++;
        }
    });

    const avgPct = countPct > 0 ? (sumPct / countPct) : 0;

    return {
        mode,
        totalFound: results.length,
        totalVolDiff,
        avgPct,
        maxPct,
        records: sliced
    };
};

window.mockApiZeroVolumeCheck = async function(payload) {
    if (window.isLocalhostApi) {
        try {
            const res = await fetch('/api/zero-volume-check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload || {})
            });
            if (res.ok) return await res.json();
        } catch (err) {
            console.warn("Lỗi gọi /api/zero-volume-check, dùng fallback client:", err);
        }
    }

    if (window.staticEngine && window.staticEngine.isAvailable) {
        const res = await window.staticEngine.zeroVolumeCheck(payload);
        if (res) return res;
    }

    // Fallback trên dữ liệu bộ nhớ tạm (window.allData)
    let df = window.allData || [];
    const shiftYM = (y, m, delta) => {
        const total = y * 12 + (m - 1) + delta;
        return { nam: Math.floor(total / 12), thang: (total % 12) + 1 };
    };

    let p1, p2, p3, p4;
    if (payload.nam1 && payload.thang1) {
        const nam1 = parseInt(payload.nam1);
        const thang1 = parseInt(payload.thang1);
        p1 = { nam: nam1, thang: thang1 };
        p2 = shiftYM(nam1, thang1, 1);
        p3 = shiftYM(nam1, thang1, 2);
        if (payload.nam4 && payload.thang4) {
            p4 = { nam: parseInt(payload.nam4), thang: parseInt(payload.thang4) };
        } else {
            p4 = shiftYM(nam1, thang1, 3);
        }
    } else {
        const nam4 = parseInt(payload.nam || payload.nam4) || 2026;
        const thang4 = parseInt(payload.thang || payload.thang4) || 9;
        p1 = shiftYM(nam4, thang4, -3);
        p2 = shiftYM(nam4, thang4, -2);
        p3 = shiftYM(nam4, thang4, -1);
        p4 = { nam: nam4, thang: thang4 };
    }

    const minVol = parseNum(payload.minVolume) || 0;
    const searchTerm = (payload.searchTerm || '').trim().toLowerCase();

    const periods = [p1, p2, p3, p4].map(p => ({
        nam: p.nam,
        thang: p.thang,
        label: `${String(p.thang).padStart(2, '0')}/${p.nam}`
    }));

    const checkFilter = (r) => {
        if (payload.donVi && payload.donVi.length && !payload.donVi.includes(r.donVi)) return false;
        if (payload.maTuyenDoc && payload.maTuyenDoc.length && !payload.maTuyenDoc.includes(r.maTuyenDoc)) return false;
        if (payload.maPhamVi && payload.maPhamVi.length && !payload.maPhamVi.includes(r.maPhamVi)) return false;
        if (payload.mucDich && payload.mucDich.length && !payload.mucDich.includes(r.mucDich)) return false;
        if (payload.maDoiTuongGia && payload.maDoiTuongGia.length && !payload.maDoiTuongGia.includes(r.maDoiTuongGia)) return false;
        return true;
    };

    const rowsM1 = df.filter(r => r.nam === p1.nam && r.thang === p1.thang);
    const rowsM2 = df.filter(r => r.nam === p2.nam && r.thang === p2.thang);
    const rowsM3 = df.filter(r => r.nam === p3.nam && r.thang === p3.thang);
    const rowsM4 = df.filter(r => r.nam === p4.nam && r.thang === p4.thang);

    const missingPeriods = [];
    [rowsM1, rowsM2, rowsM3, rowsM4].forEach((arr, idx) => {
        if (!arr || arr.length === 0) missingPeriods.push(periods[idx].label);
    });

    const buildZeroSet = (rows) => {
        const sumMap = new Map();
        rows.forEach(r => {
            if (!r.maKhachHang || !checkFilter(r)) return;
            sumMap.set(r.maKhachHang, (sumMap.get(r.maKhachHang) || 0) + parseNum(r.tieuThu));
        });
        const zeroSet = new Set();
        sumMap.forEach((sl, code) => { if (sl <= 0) zeroSet.add(code); });
        return zeroSet;
    };

    const zeroM1 = buildZeroSet(rowsM1);
    const zeroM2 = buildZeroSet(rowsM2);

    const mapM3 = new Map();
    rowsM3.forEach(r => {
        const code = r.maKhachHang;
        if (!code || !zeroM1.has(code) || !zeroM2.has(code) || !checkFilter(r)) return;
        if (!mapM3.has(code)) {
            mapM3.set(code, {
                maKhachHang: code,
                tenKhachHang: r.tenKhachHang || '',
                donVi: r.donVi || '',
                maTuyenDoc: r.maTuyenDoc || '',
                maPhamVi: r.maPhamVi || '',
                mucDich: r.mucDich || '',
                maDoiTuongGia: r.maDoiTuongGia || '',
                tieuThuT3: 0,
                phiDuyTriT3: 0,
                tongTienT3: 0
            });
        }
        const item = mapM3.get(code);
        item.tieuThuT3 += parseNum(r.tieuThu);
        item.phiDuyTriT3 += parseNum(r.phiDuyTriDauNoi);
        item.tongTienT3 += parseNum(r.tongTien);
    });

    mapM3.forEach((val, code) => {
        if (val.tieuThuT3 > 0) mapM3.delete(code);
    });

    const allM4Codes = new Set();
    const mapM4 = new Map();
    rowsM4.forEach(r => {
        const code = r.maKhachHang;
        if (!code) return;
        if (checkFilter(r)) allM4Codes.add(code);
        if (!mapM3.has(code)) return;
        if (!mapM4.has(code)) {
            mapM4.set(code, {
                tenKhachHang: r.tenKhachHang || '',
                donVi: r.donVi || '',
                maTuyenDoc: r.maTuyenDoc || '',
                maPhamVi: r.maPhamVi || '',
                mucDich: r.mucDich || '',
                maDoiTuongGia: r.maDoiTuongGia || '',
                tieuThu: 0,
                thanhTien: 0,
                tongTien: 0
            });
        }
        const item = mapM4.get(code);
        item.tieuThu += parseNum(r.tieuThu);
        item.thanhTien += parseNum(r.thanhTien);
        item.tongTien += parseNum(r.tongTien);
    });

    const zero3mList = [];
    const activeM4 = [];
    const cancelledM4 = [];
    let activeGtZeroCount = 0;
    let activeEqZeroCount = 0;

    mapM3.forEach((m3, code) => {
        const m4 = mapM4.get(code);
        const tenKH = (m4 && m4.tenKhachHang) || m3.tenKhachHang || '';
        if (searchTerm && !code.toLowerCase().includes(searchTerm) && !tenKH.toLowerCase().includes(searchTerm)) {
            return;
        }
        const present = !!m4;
        const slM4 = present ? m4.tieuThu : 0;
        const ttM4 = present ? m4.thanhTien : 0;
        const tongM4 = present ? m4.tongTien : 0;

        const item = {
            maKhachHang: code,
            tenKhachHang: tenKH,
            donVi: (m4 && m4.donVi) || m3.donVi || '',
            maTuyenDoc: (m4 && m4.maTuyenDoc) || m3.maTuyenDoc || '',
            maPhamVi: (m4 && m4.maPhamVi) || m3.maPhamVi || '',
            mucDich: (m4 && m4.mucDich) || m3.mucDich || '',
            maDoiTuongGia: (m4 && m4.maDoiTuongGia) || m3.maDoiTuongGia || '',
            slT1: 0,
            slT2: 0,
            slT3: 0,
            slT4: present ? slM4 : null,
            tieuThu: slM4,
            thanhTien: ttM4,
            tongTien: tongM4,
            phiDuyTriT3: m3.phiDuyTriT3,
            tongTienT3: m3.tongTienT3,
            presentInM4: present,
            trangThaiM4: !present
                ? 'Khách hàng hủy (Không có trong DS T4)'
                : (slM4 > 0 ? 'Có trong DS T4 - Có phát sinh (SL > 0)' : 'Có trong DS T4 - Có phát sinh (SL = 0)')
        };

        zero3mList.push(item);

        if (!present) {
            cancelledM4.push(item);
        } else {
            // Có trong tổng danh sách khách hàng ở tháng thứ 4 -> tính là có phát sinh dù sản lượng bằng 0
            if (slM4 >= minVol) {
                activeM4.push(item);
                if (slM4 > 0) activeGtZeroCount++;
                else activeEqZeroCount++;
            }
        }
    });

    zero3mList.sort((a, b) => String(a.donVi).localeCompare(String(b.donVi), 'vi') || String(a.maKhachHang).localeCompare(String(b.maKhachHang)));
    activeM4.sort((a, b) => (b.tieuThu - a.tieuThu) || String(a.donVi).localeCompare(String(b.donVi), 'vi'));
    cancelledM4.sort((a, b) => String(a.donVi).localeCompare(String(b.donVi), 'vi') || String(a.maKhachHang).localeCompare(String(b.maKhachHang)));

    let activeM4TotalVol = 0, activeM4TotalThanhTien = 0, activeM4TotalTongTien = 0;
    activeM4.forEach(x => {
        activeM4TotalVol += x.tieuThu;
        activeM4TotalThanhTien += x.thanhTien;
        activeM4TotalTongTien += x.tongTien;
    });

    return {
        periods,
        missingPeriods,
        total3mZero: zero3mList.length,
        totalM4AllCustomers: allM4Codes.size,
        activeM4Count: activeM4.length,
        activeGtZeroCount,
        activeEqZeroCount,
        activeM4TotalVol,
        activeM4TotalThanhTien,
        activeM4TotalTongTien,
        cancelledM4Count: cancelledM4.length,
        zero3mCustomers: zero3mList,
        activeM4Customers: activeM4,
        cancelledM4Customers: cancelledM4
    };
};


function buildMonthlyMatrixSheet(df, valueKey) {
    let years = Array.from(new Set(df.map(r => r.nam))).filter(y => y > 0).sort((a, b) => a - b);
    if (years.length === 0) {
        years = [new Date().getFullYear()];
    }
    
    const headers = ['Tháng', ...years.map(y => `Năm ${y}`)];
    const rows = [headers];
    
    const totalPerYear = {};
    years.forEach(y => { totalPerYear[y] = 0; });

    const aggMap = {};
    for (let m = 1; m <= 12; m++) {
        aggMap[m] = {};
        years.forEach(y => { aggMap[m][y] = 0; });
    }

    df.forEach(r => {
        if (r.nam > 0 && r.thang >= 1 && r.thang <= 12) {
            if (aggMap[r.thang] && aggMap[r.thang][r.nam] !== undefined) {
                aggMap[r.thang][r.nam] += parseNum(r[valueKey]);
            }
        }
    });

    for (let m = 1; m <= 12; m++) {
        const monthStr = `Tháng ${m < 10 ? '0' + m : m}`;
        const row = [monthStr];
        
        years.forEach(y => {
            const val = aggMap[m][y];
            row.push(val);
            totalPerYear[y] += val;
        });
        
        rows.push(row);
    }

    const totalRow = ['Tổng cộng', ...years.map(y => totalPerYear[y])];
    rows.push(totalRow);

    const ws = XLSX.utils.aoa_to_sheet(rows);

    const colWidths = [{ wch: 14 }];
    years.forEach(() => colWidths.push({ wch: 18 }));
    ws['!cols'] = colWidths;

    return ws;
}

function buildDonViMonthlyMatrixSheet(df, valueKey) {
    const donViList = Array.from(new Set(df.map(r => r.donVi).filter(d => d))).sort((a, b) => a.localeCompare(b, 'vi', { numeric: true }));
    
    const headers = ['Đơn vị'];
    for (let m = 1; m <= 12; m++) {
        headers.push(`Tháng ${m < 10 ? '0' + m : m}`);
    }
    headers.push('Tổng');

    const rows = [headers];

    const aggMap = {};
    donViList.forEach(d => {
        aggMap[d] = {};
        for (let m = 1; m <= 12; m++) {
            aggMap[d][m] = 0;
        }
    });

    df.forEach(r => {
        if (r.donVi && aggMap[r.donVi] && r.thang >= 1 && r.thang <= 12) {
            aggMap[r.donVi][r.thang] += parseNum(r[valueKey]);
        }
    });

    const monthTotals = Array(13).fill(0);
    let grandTotal = 0;

    donViList.forEach(d => {
        const row = [d];
        let rowSum = 0;
        for (let m = 1; m <= 12; m++) {
            const val = aggMap[d][m];
            row.push(val);
            rowSum += val;
            monthTotals[m] += val;
        }
        row.push(rowSum);
        grandTotal += rowSum;
        rows.push(row);
    });

    const totalRow = ['Tổng'];
    for (let m = 1; m <= 12; m++) {
        totalRow.push(monthTotals[m]);
    }
    totalRow.push(grandTotal);
    rows.push(totalRow);

    const ws = XLSX.utils.aoa_to_sheet(rows);

    const colWidths = [{ wch: 16 }];
    for (let m = 1; m <= 12; m++) colWidths.push({ wch: 14 });
    colWidths.push({ wch: 16 });
    ws['!cols'] = colWidths;

    return ws;
}

function buildCustomerExportSheet(list, forceVolume) {
    const headers = ["Mã tuyến đọc", "Mã đơn vị", "Mã khách hàng", "Tên khách hàng", "Địa chỉ", "Sản lượng"];
    const rows = (list || []).map(r => ({
        "Mã tuyến đọc": r.maTuyenDoc || "",
        "Mã đơn vị": r.donVi || "",
        "Mã khách hàng": r.maKhachHang || "",
        "Tên khách hàng": r.tenKhachHang || "",
        "Địa chỉ": r.diaChi || "",
        "Sản lượng": forceVolume !== undefined ? forceVolume : (Number(r.tieuThu) || 0)
    }));
    const ws = XLSX.utils.json_to_sheet(rows, { header: headers });
    ws['!cols'] = [
        { wch: 14 }, // Mã tuyến đọc
        { wch: 12 }, // Mã đơn vị
        { wch: 16 }, // Mã khách hàng
        { wch: 28 }, // Tên khách hàng
        { wch: 30 }, // Địa chỉ
        { wch: 14 }  // Sản lượng
    ];
    return ws;
}

const DETAIL_EXPORT_HEADERS = [
    "Năm", "Tháng", "Mã đơn vị", "Mã tuyến đọc", "Mã phạm vi",
    "Mã khách hàng", "Tên khách hàng", "Mục đích", "Mã đối tượng giá",
    "Sản lượng (m³)", "Thành tiền", "Thuế VAT", "Phí BVMT",
    "Phí duy trì đấu nối", "Tổng tiền"
];

function detailRowToExportArray(r) {
    if (Array.isArray(r)) {
        return [
            r[3] || 0, r[4] || 0, r[0] || "", r[5] || "", r[6] || "",
            r[1] || "", r[2] || "", r[7] || "", r[8] || "",
            Number(r[9]) || 0, Number(r[10]) || 0, Number(r[11]) || 0,
            Number(r[12]) || 0, Number(r[13]) || 0, Number(r[14]) || 0
        ];
    }
    return [
        r.nam || 0, r.thang || 0, r.donVi || "", r.maTuyenDoc || "", r.maPhamVi || "",
        r.maKhachHang || "", r.tenKhachHang || "", r.mucDich || "", r.maDoiTuongGia || "",
        Number(r.tieuThu) || 0, Number(r.thanhTien) || 0, Number(r.phiVAT) || 0,
        Number(r.phiBVMT) || 0, Number(r.phiDuyTriDauNoi) || 0, Number(r.tongTien) || 0
    ];
}

function buildDetailExportSheet(list) {
    const aoa = [DETAIL_EXPORT_HEADERS];
    for (let i = 0; i < (list || []).length; i++) {
        aoa.push(detailRowToExportArray(list[i]));
    }
    const ws = XLSX.utils.aoa_to_sheet(aoa);
    ws['!cols'] = [
        { wch: 7 },  // Năm
        { wch: 7 },  // Tháng
        { wch: 11 }, // Mã đơn vị
        { wch: 13 }, // Mã tuyến đọc
        { wch: 14 }, // Mã phạm vi
        { wch: 15 }, // Mã khách hàng
        { wch: 28 }, // Tên khách hàng
        { wch: 11 }, // Mục đích
        { wch: 16 }, // Mã đối tượng giá
        { wch: 14 }, // Sản lượng
        { wch: 15 }, // Thành tiền
        { wch: 13 }, // Thuế VAT
        { wch: 13 }, // Phí BVMT
        { wch: 18 }, // Phí duy trì đấu nối
        { wch: 15 }  // Tổng tiền
    ];
    return ws;
}

function csvEscape(val) {
    if (val === null || val === undefined) return '';
    const s = String(val);
    if (s.includes('"') || s.includes(',') || s.includes('\n') || s.includes('\r')) {
        return '"' + s.replace(/"/g, '""') + '"';
    }
    return s;
}

function formatDetailRowsToCsvChunk(rows) {
    const lines = new Array(rows.length);
    for (let i = 0; i < rows.length; i++) {
        const arr = detailRowToExportArray(rows[i]);
        lines[i] = arr.map(csvEscape).join(',');
    }
    return lines.join('\r\n') + '\r\n';
}

function downloadCsvBlob(parts, filename) {
    const blob = new Blob(['\uFEFF', ...parts], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

window.clientSideExport = async function(basePayload, currentTab) {
    const dateTag = new Date().toISOString().slice(0, 10);
    const filename = currentTab === 'summary' 
        ? `bao_cao_tong_hop_${dateTag}.xlsx` 
        : `bao_cao_chi_tiet_${dateTag}.xlsx`;
        
    let data;
    if (currentTab === 'custchange') {
        const payload = {
            namA: parseInt(document.getElementById('cc-namA').value),
            thangA: activeFilters.cc_thangA,
            namB: parseInt(document.getElementById('cc-namB').value),
            thangB: parseInt(document.getElementById('cc-thangB').value),
            donVi: activeFilters.donVi,
            isExport: true
        };
        const changes = await window.mockApiCustomerChanges(payload);
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, buildCustomerExportSheet(changes.newCustomers), "KH_Moi");
        XLSX.utils.book_append_sheet(wb, buildCustomerExportSheet(changes.reinstatedCustomers), "KH_LapLai");
        XLSX.utils.book_append_sheet(wb, buildCustomerExportSheet(changes.cancelledCustomers, 0), "KH_Huy");
        XLSX.writeFile(wb, "BaoCao_BienDong_KH.xlsx");
        return;
    }

    if (currentTab === 'topgrowth') {
        const payload = {
            namA: parseInt(document.getElementById('tg-namA').value),
            thangA: activeFilters.tg_thangA,
            namB: parseInt(document.getElementById('tg-namB').value),
            thangB: activeFilters.tg_thangB,
            mode: document.getElementById('tg-mode').value,
            topN: parseInt(document.getElementById('tg-topN').value) || 20,
            minVolume: parseNum(document.getElementById('tg-minVolume').value) || 0,
            sortBy: document.getElementById('tg-sortBy').value,
            donVi: activeFilters.donVi,
            maTuyenDoc: activeFilters.maTuyenDoc,
            maPhamVi: activeFilters.maPhamVi,
            mucDich: activeFilters.mucDich,
            maDoiTuongGia: activeFilters.maDoiTuongGia,
            isExport: true
        };
        const res = await window.mockApiTopVolumeChanges(payload);
        const exportRows = res.records.map(r => ({
            "Mã tuyến đọc": r.maTuyenDoc || "",
            "Mã đơn vị": r.donVi || "",
            "Mã khách hàng": r.maKhachHang || "",
            "Tên khách hàng": r.tenKhachHang || "",
            "Địa chỉ": r.diaChi || "",
            "Sản lượng": Number(r.slB !== undefined ? r.slB : r.sl_B) || 0,
            "Sản lượng Kỳ A (m³)": Number(r.slA !== undefined ? r.slA : r.sl_A) || 0,
            "Chênh lệch (m³)": r.delta !== undefined ? r.delta : -(r.drop || 0),
            "Tỷ lệ % Biến động": r.isNew ? "Mới (Kỳ A = 0)" : ((r.pct || 0).toFixed(2) + "%")
        }));
        const wb = XLSX.utils.book_new();
        const ws = XLSX.utils.json_to_sheet(exportRows);
        ws['!cols'] = [{ wch: 14 }, { wch: 12 }, { wch: 16 }, { wch: 28 }, { wch: 30 }, { wch: 14 }, { wch: 18 }, { wch: 16 }, { wch: 18 }];
        XLSX.utils.book_append_sheet(wb, ws, payload.mode === 'increase' ? "Top_Tang_San_Luong" : "Top_Giam_San_Luong");
        XLSX.writeFile(wb, payload.mode === 'increase' ? "BaoCao_Top_Tang_San_Luong.xlsx" : "BaoCao_Top_Giam_San_Luong.xlsx");
        return;
    }

    if (currentTab === 'zerovol') {
        const nam1 = parseInt((document.getElementById('zv-nam1') || {}).value) || 2026;
        const thang1 = parseInt((document.getElementById('zv-thang1') || {}).value) || 6;
        const nam4 = parseInt((document.getElementById('zv-nam4') || {}).value) || 2026;
        const thang4 = parseInt((document.getElementById('zv-thang4') || {}).value) || 9;
        const minVolume = parseNum((document.getElementById('zv-minVolume') || {}).value) || 0;
        const searchTerm = ((document.getElementById('zv-search-input') || {}).value || '').trim();
        const payload = {
            nam1,
            thang1,
            nam4,
            thang4,
            minVolume,
            searchTerm,
            donVi: activeFilters.donVi,
            maTuyenDoc: activeFilters.maTuyenDoc,
            maPhamVi: activeFilters.maPhamVi,
            mucDich: activeFilters.mucDich,
            maDoiTuongGia: activeFilters.maDoiTuongGia,
            isExport: true
        };
        const res = await window.mockApiZeroVolumeCheck(payload);
        const p = res.periods || [
            { label: 'T1' }, { label: 'T2' }, { label: 'T3' }, { label: `${String(thang4).padStart(2, '0')}/${nam4}` }
        ];

        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, buildCustomerExportSheet(res.zero3mCustomers, 0), "B1_DS_KH_3Thang_SL0");
        XLSX.utils.book_append_sheet(wb, buildCustomerExportSheet(res.activeM4Customers), "B2_KH_Co_Phat_Sinh_T4");
        XLSX.utils.book_append_sheet(wb, buildCustomerExportSheet(res.cancelledM4Customers, 0), "B2_KH_Bi_Huy_T4");
        XLSX.writeFile(wb, `BaoCao_KH_3Thang_SL0_${p[0].label.replace('/','-')}_den_${p[2].label.replace('/','-')}_SoSanh_${p[3].label.replace('/','-')}.xlsx`);
        return;
    }

    const EXCEL_MAX_SAFE_ROWS = 250000;
    const wb = XLSX.utils.book_new();
    if (currentTab === 'summary') {
        const hasSearch = !!(basePayload.searchTerm && String(basePayload.searchTerm).trim());
        let dfFiltered = [];
        let q = null;

        if (window.isLocalhostApi && !hasSearch) {
            const [matRes, queryRes] = await Promise.all([
                fetch('/api/summary-matrix', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(basePayload)
                }),
                window.mockApiQuery({ ...basePayload, limit: 0 })
            ]);
            if (matRes.ok) {
                const matData = await matRes.json();
                dfFiltered = matData.rows || [];
            }
            q = queryRes;
        } else if (window.staticEngine && window.staticEngine.isAvailable && !hasSearch) {
            dfFiltered = window.staticEngine.getSummaryMatrixRows(basePayload);
            q = await window.staticEngine.query({ ...basePayload, limit: 0 });
        } else {
            const exportPayload = { ...basePayload, limit: 9999999, offset: 0 };
            q = await window.mockApiQuery(exportPayload);
            dfFiltered = q.detail_records || [];
        }

        const years = Array.from(new Set(dfFiltered.map(r => r.nam))).filter(y => y > 0).sort((a, b) => a - b);

        // 1. Matrix theo đơn vị x tháng cho Sản lượng & Doanh thu
        if (years.length <= 1) {
            const wsSLDonVi = buildDonViMonthlyMatrixSheet(dfFiltered, 'tieuThu');
            XLSX.utils.book_append_sheet(wb, wsSLDonVi, "SL_Theo_Don_Vi");

            const wsDTDonVi = buildDonViMonthlyMatrixSheet(dfFiltered, 'tongTien');
            XLSX.utils.book_append_sheet(wb, wsDTDonVi, "DT_Theo_Don_Vi");
        } else {
            years.forEach(y => {
                const dfYear = dfFiltered.filter(r => r.nam === y);
                const wsSLDonVi = buildDonViMonthlyMatrixSheet(dfYear, 'tieuThu');
                XLSX.utils.book_append_sheet(wb, wsSLDonVi, `SL_Don_Vi_${y}`);

                const wsDTDonVi = buildDonViMonthlyMatrixSheet(dfYear, 'tongTien');
                XLSX.utils.book_append_sheet(wb, wsDTDonVi, `DT_Don_Vi_${y}`);
            });
        }

        // 2. Matrix theo tháng x năm cho Sản lượng & Doanh thu
        const wsSLThang = buildMonthlyMatrixSheet(dfFiltered, 'tieuThu');
        XLSX.utils.book_append_sheet(wb, wsSLThang, "San_Luong_Theo_Thang");

        const wsDTThang = buildMonthlyMatrixSheet(dfFiltered, 'tongTien');
        XLSX.utils.book_append_sheet(wb, wsDTThang, "Doanh_Thu_Theo_Thang");

        // 3. Sheet thống kê gom nhóm chi tiết
        if (q && q.grouped_records && q.grouped_records.length > 0) {
            XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(q.grouped_records), "Tong_Hop_Chi_Tiet");
        }

        XLSX.writeFile(wb, filename);
        return;
    }

    // Export chi tiết hóa đơn (tất cả các tháng/năm khớp bộ lọc)
    const csvFilename = `bao_cao_chi_tiet_${dateTag}.csv`;
    const loadingText = document.getElementById('loading-status-text');
    const loadingBar = document.getElementById('loading-progress-bar');

    if (window.showLoading) window.showLoading('Đang kiểm tra số lượng hóa đơn cần xuất...');
    try {
        if (window.staticEngine && window.staticEngine.isAvailable) {
            const countRes = await window.staticEngine.query({ ...basePayload, limit: 1, page: 1, offset: 0 });
            const totalRows = countRes.total_detail || 0;
            if (totalRows === 0) {
                alert("Không có dữ liệu hóa đơn nào khớp với bộ lọc để xuất.");
                return;
            }

            if (totalRows <= EXCEL_MAX_SAFE_ROWS) {
                const collected = [];
                await window.staticEngine.streamDetailRows(
                    basePayload,
                    (batch) => {
                        for (let i = 0; i < batch.length; i++) collected.push(batch[i]);
                    },
                    (done, total, rowsSoFar) => {
                        if (loadingText) loadingText.innerText = `Đang tổng hợp dữ liệu Excel (${done}/${total} kỳ · ${rowsSoFar.toLocaleString('vi-VN')} dòng)...`;
                        if (loadingBar) loadingBar.style.width = `${Math.round((done / Math.max(1, total)) * 90)}%`;
                    }
                );
                if (loadingText) loadingText.innerText = `Đang tạo file Excel (${collected.length.toLocaleString('vi-VN')} dòng)...`;
                if (loadingBar) loadingBar.style.width = '95%';
                XLSX.utils.book_append_sheet(wb, buildDetailExportSheet(collected), "Chi_Tiet");
                XLSX.writeFile(wb, filename);
            } else {
                const csvParts = [DETAIL_EXPORT_HEADERS.map(csvEscape).join(',') + '\r\n'];
                await window.staticEngine.streamDetailRows(
                    basePayload,
                    (batch) => {
                        csvParts.push(formatDetailRowsToCsvChunk(batch));
                    },
                    (done, total, rowsSoFar) => {
                        if (loadingText) loadingText.innerText = `Dữ liệu lớn (${totalRows.toLocaleString('vi-VN')} dòng) — đang xuất CSV (${done}/${total} kỳ · ${rowsSoFar.toLocaleString('vi-VN')} dòng)...`;
                        if (loadingBar) loadingBar.style.width = `${Math.round((done / Math.max(1, total)) * 95)}%`;
                    }
                );
                if (loadingText) loadingText.innerText = 'Đang tải xuống file CSV...';
                if (loadingBar) loadingBar.style.width = '100%';
                downloadCsvBlob(csvParts, csvFilename);
            }
            return;
        }

        if (window.isLocalhostApi) {
            const countRes = await window.mockApiQuery({ ...basePayload, limit: 0, page: 1, offset: 0 });
            const totalRows = countRes.total_detail || 0;
            if (totalRows === 0) {
                alert("Không có dữ liệu hóa đơn nào khớp với bộ lọc để xuất.");
                return;
            }

            if (totalRows <= EXCEL_MAX_SAFE_ROWS) {
                if (loadingText) loadingText.innerText = `Đang tải ${totalRows.toLocaleString('vi-VN')} dòng từ SQLite...`;
                if (loadingBar) loadingBar.style.width = '50%';
                const fullRes = await window.mockApiQuery({ ...basePayload, limit: totalRows, page: 1, offset: 0 });
                XLSX.utils.book_append_sheet(wb, buildDetailExportSheet(fullRes.detail_records || []), "Chi_Tiet");
                XLSX.writeFile(wb, filename);
            } else {
                if (loadingText) loadingText.innerText = `Dữ liệu lớn (${totalRows.toLocaleString('vi-VN')} dòng) — đang xuất CSV từ SQLite...`;
                if (loadingBar) loadingBar.style.width = '60%';
                const resp = await fetch('/api/export-detail-csv', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(basePayload)
                });
                if (!resp.ok) throw new Error(`Lỗi máy chủ SQLite (HTTP ${resp.status})`);
                const blob = await resp.blob();
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = csvFilename;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                setTimeout(() => URL.revokeObjectURL(url), 1000);
            }
            return;
        }

        // Fallback (in-memory allData)
        const q = await window.mockApiQuery({ ...basePayload, limit: 9999999, offset: 0 });
        const rows = q.detail_records || [];
        if (rows.length === 0) {
            alert("Không có dữ liệu hóa đơn nào khớp với bộ lọc để xuất.");
            return;
        }
        if (rows.length <= EXCEL_MAX_SAFE_ROWS) {
            XLSX.utils.book_append_sheet(wb, buildDetailExportSheet(rows), "Chi_Tiet");
            XLSX.writeFile(wb, filename);
        } else {
            const csvParts = [DETAIL_EXPORT_HEADERS.map(csvEscape).join(',') + '\r\n'];
            const chunkSize = 20000;
            for (let i = 0; i < rows.length; i += chunkSize) {
                csvParts.push(formatDetailRowsToCsvChunk(rows.slice(i, i + chunkSize)));
            }
            downloadCsvBlob(csvParts, csvFilename);
        }
    } finally {
        if (window.hideLoading) window.hideLoading();
    }
};

// Overlay Helpers
window.showLoading = function(statusText = '') {
    const overlay = document.getElementById('loading-overlay');
    if (!overlay) return;
    overlay.classList.remove('hidden', 'opacity-0');
    overlay.classList.add('flex');
    if (statusText) {
        const textEl = document.getElementById('loading-status-text');
        if (textEl) textEl.innerText = statusText;
    }
};

window.hideLoading = function() {
    const overlay = document.getElementById('loading-overlay');
    if (!overlay) return;
    overlay.classList.add('opacity-0');
    setTimeout(() => {
        overlay.classList.remove('flex');
        overlay.classList.add('hidden');
        const progressBar = document.getElementById('loading-progress-bar');
        if (progressBar) progressBar.style.width = '0%';
        const textEl = document.getElementById('loading-status-text');
        if (textEl) textEl.innerText = 'Đang chuẩn bị khởi động...';
    }, 500);
};

// ==========================================
// UPLOAD EXCEL -> SQLITE (Localhost Server)
// ==========================================
window.detectSqliteServer = async function() {
    if (window.isLocalhostApi) return true;
    if (window.location.protocol === 'file:') return false;
    try {
        const ctrl = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), 2500);
        const res = await fetch('/api/status', { cache: 'no-store', signal: ctrl.signal });
        clearTimeout(timer);
        if (!res.ok) return false;
        const data = await res.json();
        if (data && data.status === 'ok') {
            window.isLocalhostApi = true;
            window.updateUploadModeUI();
            return true;
        }
    } catch (e) { /* Không có server SQLite (GitHub Pages) */ }
    return false;
};

window.updateUploadModeUI = function() {
    const isServer = !!window.isLocalhostApi;
    const label = document.getElementById('upload-summary-label');
    const hint = document.getElementById('upload-mode-hint');
    const btn = document.getElementById('btn-load-file');
    const override = document.getElementById('upload-period-override');
    if (label) label.innerText = isServer ? '⬆️ Nạp file Excel mới vào SQLite' : '📂 Nạp file phụ từ máy cá nhân';
    if (btn) btn.innerText = isServer ? '⬆️ Nạp & Cập nhật Database' : 'Nạp File Thủ Công';
    if (hint) {
        hint.innerHTML = isServer
            ? '🟢 Đã kết nối SQLite. File sẽ được lưu vào <b>input/&lt;năm&gt;/&lt;tháng&gt;</b> và <b>thay thế</b> dữ liệu của tháng tương ứng trong data.db.'
            : 'Dữ liệu chỉ được lưu tạm trên trình duyệt này.';
        hint.className = isServer ? 'text-[10px] leading-snug text-emerald-700' : 'text-[10px] leading-snug text-slate-400';
    }
    if (override) {
        override.classList.toggle('hidden', !isServer);
        const yearSel = document.getElementById('upload-override-nam');
        const monthSel = document.getElementById('upload-override-thang');
        if (yearSel && yearSel.options.length <= 1) {
            const cur = new Date().getFullYear();
            for (let y = cur + 1; y >= cur - 6; y--) yearSel.add(new Option(`Năm ${y}`, y));
        }
        if (monthSel && monthSel.options.length <= 1) {
            for (let m = 1; m <= 12; m++) monthSel.add(new Option(`Tháng ${m}`, m));
        }
    }
};

function escapeHtmlText(s) {
    return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function renderUploadResult(data) {
    const box = document.getElementById('upload-result');
    if (!box) return;
    const results = (data && data.results) || [];
    const lines = results.map(r => {
        if (r.status === 'ok') {
            const periods = (r.periods || []).map(p => `${String(p.thang).padStart(2, '0')}/${p.nam}`).join(', ');
            return `<div>✅ <b>${escapeHtmlText(r.file)}</b> → input/${escapeHtmlText(r.relPath)}<br><span class="text-slate-500">${r.rows.toLocaleString('vi-VN')} dòng · kỳ ${periods}${r.replaced ? ' · đã thay thế file cũ' : ''}</span></div>`;
        }
        return `<div>❌ <b>${escapeHtmlText(r.file)}</b>: ${escapeHtmlText(r.message)}</div>`;
    });
    if (!results.length && data && data.error) lines.push(`<div>❌ ${escapeHtmlText(data.error)}</div>`);
    if (data && typeof data.totalRecords === 'number') {
        lines.push(`<div class="mt-1 pt-1 border-t text-slate-600">Tổng database: <b>${data.totalRecords.toLocaleString('vi-VN')}</b> dòng${data.elapsedSec ? ` (${data.elapsedSec}s)` : ''}</div>`);
    }
    const ok = data && data.imported > 0;
    box.className = `text-[11px] leading-snug rounded-lg border p-2 flex flex-col gap-1 ${ok ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'}`;
    box.innerHTML = lines.join('');
}

window.uploadFilesToSqlite = function(files, overrideNam, overrideThang, onProgress) {
    return new Promise((resolve, reject) => {
        const form = new FormData();
        files.forEach(f => form.append('files', f, f.name));
        if (overrideNam) form.append('nam', overrideNam);
        if (overrideThang) form.append('thang', overrideThang);

        const xhr = new XMLHttpRequest();
        xhr.open('POST', '/api/upload');
        xhr.upload.onprogress = e => { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
        xhr.upload.onload = () => onProgress && onProgress(1);
        xhr.onload = () => {
            let data = null;
            try { data = JSON.parse(xhr.responseText); } catch (e) { /* ignore */ }
            if (!data) return reject(new Error(`Máy chủ trả về lỗi HTTP ${xhr.status}`));
            resolve(data);
        };
        xhr.onerror = () => reject(new Error('Mất kết nối tới máy chủ SQLite.'));
        xhr.send(form);
    });
};

async function handleFileUploadToSqlite(files) {
    const loadingStatusText = document.getElementById('loading-status-text');
    const loadingProgressBar = document.getElementById('loading-progress-bar');
    const overrideNam = (document.getElementById('upload-override-nam') || {}).value || '';
    const overrideThang = (document.getElementById('upload-override-thang') || {}).value || '';
    const btn = document.getElementById('btn-load-file');

    window.showLoading(`Đang tải ${files.length} file lên máy chủ...`);
    if (btn) btn.disabled = true;
    try {
        const data = await window.uploadFilesToSqlite(files, overrideNam, overrideThang, ratio => {
            const pct = Math.round(ratio * 60);
            if (loadingProgressBar) loadingProgressBar.style.width = `${pct}%`;
            if (loadingStatusText) {
                loadingStatusText.innerText = ratio < 1
                    ? `Đang tải lên... ${Math.round(ratio * 100)}%`
                    : 'Đang đọc file Excel và cập nhật vào SQLite...';
            }
        });
        renderUploadResult(data);

        if (data.imported > 0) {
            if (loadingProgressBar) loadingProgressBar.style.width = '85%';
            if (loadingStatusText) loadingStatusText.innerText = 'Đang làm mới báo cáo...';
            window.updateGithubSyncUIStatus(`🟢 Localhost SQLite: ${data.totalRecords.toLocaleString('vi-VN')} dòng (vừa cập nhật)`);
            for (let key in activeFilters) {
                activeFilters[key] = [];
            }
            await fetchFilterOptions();
            await applyFilters();
            const fileInput = document.getElementById('file-upload');
            if (fileInput) fileInput.value = '';
            if (loadingProgressBar) loadingProgressBar.style.width = '100%';
        }
    } catch (err) {
        console.error('Lỗi tải file lên SQLite:', err);
        renderUploadResult({ error: err.message || String(err), results: [] });
    } finally {
        if (btn) btn.disabled = false;
        window.hideLoading();
    }
}

// File Upload Handler
window.handleFileUpload = async function() {
    const fileInput = document.getElementById('file-upload');
    if (!fileInput.files.length) {
        alert("Vui lòng chọn ít nhất một file Excel!");
        return;
    }

    // Có server SQLite -> tải file lên và cập nhật thẳng vào database
    if (await window.detectSqliteServer()) {
        return handleFileUploadToSqlite(Array.from(fileInput.files));
    }
    
    window.showLoading('Đang đọc các file...');
    const loadingStatusText = document.getElementById('loading-status-text');
    const loadingProgressBar = document.getElementById('loading-progress-bar');
    
    try {
        let combinedData = [];
        const files = Array.from(fileInput.files);
        
        for (let i = 0; i < files.length; i++) {
            const file = files[i];
            if (loadingStatusText) loadingStatusText.innerText = `Đang đọc file ${i + 1}/${files.length}: ${file.name}`;
            if (loadingProgressBar) loadingProgressBar.style.width = `${Math.round(((i + 1) / files.length) * 100)}%`;
            
            const dataBuffer = await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = e => resolve(new Uint8Array(e.target.result));
                reader.onerror = err => reject(err);
                reader.readAsArrayBuffer(file);
            });
            
            const workbook = XLSX.read(dataBuffer, {type: 'array'});
            
            const filePath = file.webkitRelativePath || file.name;
            const { year: forcedNam, month: forcedThang } = extractYearAndMonthFromPath(filePath);

            for (const sheetName of workbook.SheetNames) {
                const worksheet = workbook.Sheets[sheetName];
                if (!worksheet) continue;
                const jsonData = XLSX.utils.sheet_to_json(worksheet, {defval: ""});
                if (!jsonData || !jsonData.length) continue;

                let defaultThang = forcedThang;
                if (defaultThang === 0) {
                    const monthMatch = sheetName.match(/(?:Tháng|T|Month|\b)(\d{1,2})\b/i);
                    if (monthMatch) {
                        let m = parseInt(monthMatch[1]);
                        if (m >= 1 && m <= 12) defaultThang = m;
                    }
                }

                const mappedData = jsonData.map(r => mapExcelRow(r, forcedNam, defaultThang));
                const validRows = mappedData.filter(r => r.donVi || r.maKhachHang || r.tenKhachHang || r.tieuThu || r.tongTien);
                combinedData = combinedData.concat(validRows);
            }
        }
        
        window.allData = combinedData;
        
        if (loadingStatusText) loadingStatusText.innerText = 'Đang lưu vào bộ nhớ đệm (IndexedDB)...';
        await window.saveToIDB(window.allData);
        
        if (loadingProgressBar) loadingProgressBar.style.width = '100%';
        if (loadingStatusText) loadingStatusText.innerText = `Đã nạp ${window.allData.length} dòng dữ liệu!`;
        
        const btnClear = document.getElementById('btn-clear-cache');
        if (btnClear) btnClear.classList.remove('hidden');
        
        // Reset filters & fetch
        for (let key in activeFilters) {
            activeFilters[key] = [];
        }
        await fetchFilterOptions();
        await applyFilters();
        
        setTimeout(() => {
            alert(`Đã nạp thành công ${files.length} file với tổng số ${window.allData.length} dòng dữ liệu!`);
        }, 100);

    } catch (err) {
        console.error("Lỗi nạp file:", err);
        alert("Lỗi nạp file: " + err);
    } finally {
        window.hideLoading();
    }
};

// Helper to construct absolute URL to input files on server
function getGitHubInputPath(relPath = '') {
    let href = window.location.href.split('?')[0].split('#')[0];
    if (href.endsWith('.html') || href.endsWith('.htm')) {
        href = href.substring(0, href.lastIndexOf('/') + 1);
    } else if (!href.endsWith('/')) {
        href += '/';
    }
    const target = relPath ? `input/${relPath.split('/').map(encodeURIComponent).join('/')}` : 'input/list.json';
    return `${href}${target}`;
}

// Fetch from Github /input folder & Sync
window._syncInFlight = null;
window.syncDataFromGithub = async function(forceRefresh = false) {
    if (!forceRefresh && window._syncInFlight) {
        return window._syncInFlight;
    }
    const runSync = async () => {
    try {
        // 1. Kiểm tra nếu đang chạy với Localhost SQLite Backend
        const isLocalhostHost = (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');
        if (isLocalhostHost) {
            try {
                if (forceRefresh) {
                    if (window.showLoading) window.showLoading('Đang quét và đồng bộ dữ liệu từ thư mục input...');
                    try {
                        const syncRes = await fetch('/api/sync', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ force: false }),
                            cache: 'no-store'
                        });
                        const syncData = await syncRes.json();
                        console.log("Kết quả /api/sync:", syncData);
                    } catch (syncErr) {
                        console.warn("Lỗi gọi /api/sync:", syncErr);
                    }
                }
                const apiRes = await fetch('/api/status', { cache: 'no-store' });
                if (apiRes.ok) {
                    const apiData = await apiRes.json();
                    if (apiData.status === 'ok') {
                        window.isLocalhostApi = true;
                        window.updateUploadModeUI();
                        console.log("Đã kết nối thành công Localhost SQLite Engine:", apiData);
                        window.updateGithubSyncUIStatus(`🟢 Localhost SQLite: ${apiData.totalRecords.toLocaleString('vi-VN')} dòng (< 20ms)`);
                        
                        const btnClear = document.getElementById('btn-clear-cache');
                        if (btnClear) btnClear.classList.add('hidden');

                        for (let key in activeFilters) {
                            activeFilters[key] = [];
                        }
                        if (window.hideLoading) window.hideLoading();
                        await fetchFilterOptions();
                        await applyFilters();
                        return true;
                    }
                }
            } catch (apiErr) {
                console.log("Localhost SQLite API không khả dụng, chuyển sang Static GitHub Pages Engine...");
            }
        }

        // 2. Kiểm tra nếu đang chạy chế độ Static GitHub Pages (data/summary.json)
        if (window.staticEngine) {
            const staticReady = await window.staticEngine.init(forceRefresh);
            if (staticReady) {
                window.isStaticGitHubPages = true;
                const recCount = window.staticEngine.summaryData.totalRecords || 0;
                const periodCount = (window.staticEngine.summaryData.monthly || []).length;
                const builtAt = window.staticEngine.summaryData.builtAt || '';
                const statusSuffix = builtAt ? `${periodCount} kỳ · cập nhật ${builtAt}` : `${periodCount} kỳ`;
                window.updateGithubSyncUIStatus(`🟢 GitHub Pages: ${recCount.toLocaleString('vi-VN')} dòng (${statusSuffix})`);
                
                const btnClear = document.getElementById('btn-clear-cache');
                if (btnClear) btnClear.classList.add('hidden');

                for (let key in activeFilters) {
                    activeFilters[key] = [];
                }
                if (window.hideLoading) window.hideLoading();
                await fetchFilterOptions();
                await applyFilters();
                return true;
            }
        }

        window.updateGithubSyncUIStatus('🔄 Đang kiểm tra dữ liệu trên máy chủ GitHub...');
        
        const listUrl = `${getGitHubInputPath()}?t=${Date.now()}`;


        console.log("Fetching GitHub file list from:", listUrl);
        const response = await fetch(listUrl, { cache: 'no-store' });
        
        if (!response.ok) {
            throw new Error(`Không thể kết nối input/list.json (Mã HTTP: ${response.status}). URL: ${listUrl}`);
        }
        
        const fileList = await response.json();
        if (!Array.isArray(fileList) || fileList.length === 0) {
            throw new Error("Danh sách file input/list.json trên GitHub đang rỗng.");
        }

        const currentSignature = JSON.stringify(fileList);
        
        if (!forceRefresh && window.loadGithubMetaFromIDB && window.loadFromIDB) {
            const cachedMeta = await window.loadGithubMetaFromIDB();
            const cachedData = await window.loadFromIDB();
            
            if (cachedMeta && cachedMeta.signature === currentSignature && cachedData && cachedData.length > 0) {
                console.log("Dữ liệu GitHub chưa thay đổi. Tải dữ liệu từ IndexedDB cache...");
                window.allData = cachedData;
                
                const btnClear = document.getElementById('btn-clear-cache');
                if (btnClear) btnClear.classList.remove('hidden');
                
                for (let key in activeFilters) {
                    activeFilters[key] = [];
                }
                await fetchFilterOptions();
                await applyFilters();
                
                window.updateGithubSyncUIStatus(`🟢 GitHub: ${fileList.length} file (${window.allData.length.toLocaleString('vi-VN')} dòng)`);
                return true;
            }
        }
        
        const success = await window.fetchFromInputFolder(false, fileList);
        if (success) {
            if (window.saveGithubMetaToIDB) {
                await window.saveGithubMetaToIDB({
                    signature: currentSignature,
                    lastSynced: new Date().toISOString(),
                    fileCount: fileList.length,
                    rowCount: window.allData ? window.allData.length : 0
                });
            }
            window.updateGithubSyncUIStatus(`🟢 GitHub: ${fileList.length} file (${window.allData.length.toLocaleString('vi-VN')} dòng)`);
        }
        return success;

    } catch (err) {
        console.warn("Không thể tải trực tiếp từ GitHub:", err.message || err);
        
        if (window.loadFromIDB) {
            const cachedData = await window.loadFromIDB();
            if (cachedData && cachedData.length > 0) {
                window.allData = cachedData;
                const btnClear = document.getElementById('btn-clear-cache');
                if (btnClear) btnClear.classList.remove('hidden');
                
                for (let key in activeFilters) {
                    activeFilters[key] = [];
                }
                await fetchFilterOptions();
                await applyFilters();
                
                window.updateGithubSyncUIStatus(`⚠️ Offline / Bộ nhớ tạm: ${window.allData.length.toLocaleString('vi-VN')} dòng`, true);
                return true;
            }
        }
        
        window.updateGithubSyncUIStatus(`❌ Lỗi kết nối GitHub: ${err.message}`, true);
        return false;
    }
    };

    const p = runSync();
    if (!forceRefresh) {
        window._syncInFlight = p;
        p.finally(() => {
            if (window._syncInFlight === p) window._syncInFlight = null;
        });
    }
    return p;
};

window.fetchFromInputFolder = async function(silentError = false, preloadedList = null) {
    window.showLoading('Đang tải dữ liệu từ máy chủ GitHub...');
    const loadingStatusText = document.getElementById('loading-status-text');
    const loadingProgressBar = document.getElementById('loading-progress-bar');
    
    try {
        if (loadingProgressBar) loadingProgressBar.style.width = '10%';

        let fileList = preloadedList;
        if (!fileList) {
            const listUrl = `${getGitHubInputPath()}?t=${Date.now()}`;
            const response = await fetch(listUrl, { cache: 'no-store' });
            if (!response.ok) {
                throw new Error(`Không tìm thấy input/list.json trên GitHub (Mã HTTP: ${response.status}).`);
            }
            fileList = await response.json();
        }
        
        if (!Array.isArray(fileList) || fileList.length === 0) {
            throw new Error("Thư mục input hiện tại đang trống (list.json rỗng).");
        }

        let combinedData = [];
        const timestamp = Date.now();
        
        for (let i = 0; i < fileList.length; i++) {
            const relPath = fileList[i];
            const { year: forcedNam, month: forcedThang } = extractYearAndMonthFromPath(relPath);

            if (loadingStatusText) loadingStatusText.innerText = `Đang tải từ GitHub (${i + 1}/${fileList.length}): ${relPath}`;
            if (loadingProgressBar) loadingProgressBar.style.width = `${10 + Math.round(((i + 1) / fileList.length) * 80)}%`;
            
            const fetchUrl = `${getGitHubInputPath(relPath)}?t=${timestamp}`;
            const fileResponse = await fetch(fetchUrl, { cache: 'no-store' });
            if (!fileResponse.ok) {
                console.error(`Không thể tải file từ GitHub: ${fetchUrl} (Mã HTTP ${fileResponse.status})`);
                continue;
            }
            const dataBuffer = await fileResponse.arrayBuffer();
            
            const workbook = XLSX.read(dataBuffer, {type: 'array'});

            for (const sheetName of workbook.SheetNames) {
                const worksheet = workbook.Sheets[sheetName];
                if (!worksheet) continue;
                const jsonData = XLSX.utils.sheet_to_json(worksheet, {defval: ""});
                if (!jsonData || !jsonData.length) continue;

                let defaultThang = forcedThang;
                if (defaultThang === 0) {
                    const monthMatch = sheetName.match(/(?:Tháng|T|Month|\b)(\d{1,2})\b/i);
                    if (monthMatch) {
                        let m = parseInt(monthMatch[1]);
                        if (m >= 1 && m <= 12) defaultThang = m;
                    }
                }

                const mappedData = jsonData.map(r => mapExcelRow(r, forcedNam, defaultThang));
                const validRows = mappedData.filter(r => r.donVi || r.maKhachHang || r.tenKhachHang || r.tieuThu || r.tongTien);
                combinedData = combinedData.concat(validRows);
            }
        }

        if (combinedData.length === 0) {
            throw new Error("Không có dữ liệu nào được trích xuất từ các file.");
        }
        
        window.allData = combinedData;
        
        if (loadingStatusText) loadingStatusText.innerText = 'Đang lưu vào bộ nhớ đệm (IndexedDB)...';
        await window.saveToIDB(window.allData);
        
        if (loadingProgressBar) loadingProgressBar.style.width = '100%';
        if (loadingStatusText) loadingStatusText.innerText = `Đã đồng bộ ${window.allData.length.toLocaleString('vi-VN')} dòng dữ liệu!`;
        
        const btnClear = document.getElementById('btn-clear-cache');
        if (btnClear) btnClear.classList.remove('hidden');
        
        for (let key in activeFilters) {
            activeFilters[key] = [];
        }
        await fetchFilterOptions();
        await applyFilters();

        return true;

    } catch (err) {
        if (!silentError) {
            console.error("Lỗi đồng bộ dữ liệu GitHub:", err);
            alert("Lỗi tải dữ liệu từ máy chủ GitHub: " + err.message);
        } else {
            console.warn("Bỏ qua đồng bộ dữ liệu từ GitHub:", err.message || err);
        }
        return false;
    } finally {
        window.hideLoading();
    }
};

// ==========================================
// USER AUTHENTICATION & MANAGEMENT ENGINE
// ==========================================
const USER_STORAGE_KEY = 'water_app_users_v1';
const SESSION_STORAGE_KEY = 'water_app_current_user_v1';
const JSONBLOB_ENDPOINT = 'https://jsonblob.com/api/jsonBlob/019f88ff-34af-7406-b6bc-9b1b5d53d359';
const RESTFUL_API_ENDPOINT = 'https://api.restful-api.dev/objects/ff8081819f7e10ae019f88e790f010da';

// Multi-client broadcast channel for local network / same domain tabs
const userBroadcastChannel = (typeof BroadcastChannel !== 'undefined') ? new BroadcastChannel('water_app_user_channel') : null;

if (userBroadcastChannel) {
    userBroadcastChannel.onmessage = (event) => {
        if (event.data && event.data.type === 'USER_UPDATED') {
            if (window.authEngine) {
                window.authEngine.getUsers();
                if (typeof updateAdminPendingBadge === 'function') updateAdminPendingBadge();
                if (typeof renderAdminUserTables === 'function') renderAdminUserTables();
            }
        }
    };
}

// Default Admin Account as per requirement (Password: "170101")
const DEFAULT_ADMIN = {
    username: 'admin',
    fullName: 'Quản trị viên Hệ thống',
    password: '170101',
    role: 'admin',
    status: 'approved',
    createdAt: '2026-01-01T00:00:00.000Z'
};

window.authEngine = {
    getUsers: function() {
        try {
            const raw = localStorage.getItem(USER_STORAGE_KEY);
            let users = raw ? JSON.parse(raw) : [];
            // Ensure default admin exists
            const adminIdx = users.findIndex(u => u.username.toLowerCase() === 'admin');
            if (adminIdx === -1) {
                users.unshift({ ...DEFAULT_ADMIN });
                this.saveUsers(users, true);
            } else {
                // Ensure default admin password is 170101 if unset
                if (!users[adminIdx].password) {
                    users[adminIdx].password = '170101';
                    this.saveUsers(users, true);
                }
            }
            return users;
        } catch (e) {
            console.error("Lỗi đọc danh sách người dùng:", e);
            return [{ ...DEFAULT_ADMIN }];
        }
    },

    saveUsers: function(users, skipPushRemote = false) {
        try {
            localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(users));
            window.saveUsersToIDB(users).catch(() => {});
            if (userBroadcastChannel) {
                userBroadcastChannel.postMessage({ type: 'USER_UPDATED', timestamp: Date.now() });
            }
            if (!skipPushRemote) {
                this.pushRemoteUsers(users).catch(() => {});
            }
        } catch (e) {
            console.error("Lỗi lưu người dùng vào localStorage:", e);
        }
    },

    mergeUsers: function(remoteUsers) {
        if (!Array.isArray(remoteUsers) || remoteUsers.length === 0) return false;
        let current = this.getUsers();
        let changed = false;

        remoteUsers.forEach(ru => {
            if (!ru || !ru.username) return;
            const idx = current.findIndex(c => c.username.toLowerCase() === ru.username.toLowerCase());
            if (idx === -1) {
                current.push(ru);
                changed = true;
            } else {
                if (current[idx].status !== ru.status || current[idx].password !== ru.password) {
                    current[idx] = { ...current[idx], ...ru };
                    changed = true;
                }
            }
        });

        if (changed) {
            this.saveUsers(current, true);
            if (typeof updateAdminPendingBadge === 'function') updateAdminPendingBadge();
            if (typeof renderAdminUserTables === 'function') renderAdminUserTables();
        }
        return changed;
    },

    fetchRemoteUsers: async function() {
        // Try JsonBlob Endpoint
        try {
            const res = await fetch(JSONBLOB_ENDPOINT, { 
                headers: { 'Accept': 'application/json' },
                cache: 'no-store' 
            });
            if (res.ok) {
                const json = await res.json();
                if (json && Array.isArray(json.users)) {
                    this.mergeUsers(json.users);
                    return;
                }
            }
        } catch (e) {
            // fallback
        }

        // Fallback to RestfulAPI Endpoint
        try {
            const res2 = await fetch(RESTFUL_API_ENDPOINT, { cache: 'no-store' });
            if (res2.ok) {
                const json2 = await res2.json();
                if (json2 && json2.data && Array.isArray(json2.data.users)) {
                    this.mergeUsers(json2.data.users);
                }
            }
        } catch (e) {
            // silent fallback
        }
    },

    pushRemoteUsers: async function(users) {
        const jsonBlobPayload = JSON.stringify({ name: 'WaterAppUsers', users: users, updatedAt: new Date().toISOString() });
        const restfulPayload = JSON.stringify({ name: 'WaterAppUsers', data: { users: users, updatedAt: new Date().toISOString() } });

        Promise.allSettled([
            fetch(JSONBLOB_ENDPOINT, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
                body: jsonBlobPayload
            }),
            fetch(RESTFUL_API_ENDPOINT, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: restfulPayload
            })
        ]).catch(() => {});
    },

    getCurrentUser: function() {
        try {
            const raw = sessionStorage.getItem(SESSION_STORAGE_KEY) || localStorage.getItem(SESSION_STORAGE_KEY);
            return raw ? JSON.parse(raw) : null;
        } catch (e) {
            return null;
        }
    },

    setCurrentUser: function(user, remember = false) {
        if (!user) {
            sessionStorage.removeItem(SESSION_STORAGE_KEY);
            localStorage.removeItem(SESSION_STORAGE_KEY);
        } else {
            const data = JSON.stringify({
                username: user.username,
                fullName: user.fullName,
                role: user.role,
                status: user.status
            });
            sessionStorage.setItem(SESSION_STORAGE_KEY, data);
            if (remember) localStorage.setItem(SESSION_STORAGE_KEY, data);
        }
    },

    login: function(username, password) {
        const users = this.getUsers();
        const uname = (username || '').trim().toLowerCase();
        const pwd = (password || '').trim();

        const user = users.find(u => u.username.toLowerCase() === uname);

        if (!user) {
            return { success: false, message: 'Tên đăng nhập không tồn tại!' };
        }

        if (user.password !== pwd) {
            return { success: false, message: 'Mật khẩu không chính xác!' };
        }

        if (user.status === 'pending') {
            return { success: false, message: 'Tài khoản của bạn đang chờ Admin phê duyệt trước khi có thể đăng nhập!' };
        }

        if (user.status === 'rejected') {
            return { success: false, message: 'Tài khoản của bạn đã bị từ chối phê duyệt. Vui lòng liên hệ Admin!' };
        }

        this.setCurrentUser(user);
        return { success: true, user: user };
    },

    register: async function(fullName, username, password) {
        // Synchronize remote users first to avoid overwriting existing requests
        await this.fetchRemoteUsers();

        const users = this.getUsers();
        const uname = (username || '').trim().toLowerCase();
        const fname = (fullName || '').trim();
        const pwd = (password || '').trim();

        if (!uname || !pwd || !fname) {
            return { success: false, message: 'Vui lòng điền đầy đủ các thông tin đăng ký!' };
        }

        if (users.some(u => u.username.toLowerCase() === uname)) {
            return { success: false, message: 'Tên đăng nhập này đã tồn tại trong hệ thống!' };
        }

        const newUser = {
            username: (username || '').trim(),
            fullName: fname,
            password: pwd,
            role: 'user',
            status: 'pending',
            createdAt: new Date().toISOString()
        };

        users.push(newUser);
        this.saveUsers(users);
        await this.pushRemoteUsers(users);

        return { success: true, message: 'Đăng ký thành công! Tài khoản của bạn đang chờ Admin phê duyệt.' };
    },

    approveUser: async function(username) {
        await this.fetchRemoteUsers();
        const users = this.getUsers();
        const idx = users.findIndex(u => u.username.toLowerCase() === username.toLowerCase());
        if (idx >= 0) {
            users[idx].status = 'approved';
            this.saveUsers(users);
            await this.pushRemoteUsers(users);
            return true;
        }
        return false;
    },

    rejectUser: async function(username) {
        await this.fetchRemoteUsers();
        const users = this.getUsers();
        const idx = users.findIndex(u => u.username.toLowerCase() === username.toLowerCase());
        if (idx >= 0) {
            users[idx].status = 'rejected';
            this.saveUsers(users);
            await this.pushRemoteUsers(users);
            return true;
        }
        return false;
    },

    deleteUser: function(username) {
        let users = this.getUsers();
        if (username.toLowerCase() === 'admin') {
            alert('Không thể xóa tài khoản Admin mặc định!');
            return false;
        }
        users = users.filter(u => u.username.toLowerCase() !== username.toLowerCase());
        this.saveUsers(users);
        return true;
    },

    resetPassword: function(username, newPassword) {
        const users = this.getUsers();
        const idx = users.findIndex(u => u.username.toLowerCase() === username.toLowerCase());
        if (idx >= 0) {
            users[idx].password = newPassword;
            this.saveUsers(users);
            return true;
        }
        return false;
    },

    getPendingCount: function() {
        const users = this.getUsers();
        return users.filter(u => u.status === 'pending').length;
    },

    exportUserData: function() {
        const users = this.getUsers();
        const exportObj = {
            system: "WaterDataManagement",
            exportedAt: new Date().toISOString(),
            totalUsers: users.length,
            users: users
        };
        const blob = new Blob([JSON.stringify(exportObj, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `user_data_${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        URL.revokeObjectURL(url);
    },

    importUserData: function(jsonString) {
        try {
            const data = JSON.parse(jsonString);
            const importedUsers = Array.isArray(data) ? data : (data.users || []);
            if (!Array.isArray(importedUsers) || importedUsers.length === 0) {
                throw new Error("File user data không đúng định dạng!");
            }
            let currentUsers = this.getUsers();
            let added = 0, updated = 0;
            importedUsers.forEach(u => {
                if (!u.username) return;
                const idx = currentUsers.findIndex(c => c.username.toLowerCase() === u.username.toLowerCase());
                if (idx >= 0) {
                    currentUsers[idx] = { ...currentUsers[idx], ...u };
                    updated++;
                } else {
                    currentUsers.push(u);
                    added++;
                }
            });
            this.saveUsers(currentUsers);
            return { success: true, message: `Đã nạp file thành công! Thêm mới: ${added}, Cập nhật: ${updated} tài khoản.` };
        } catch (err) {
            return { success: false, message: "Lỗi nạp file user data: " + err.message };
        }
    }
};

window.saveUsersToIDB = async function(users) {
    try {
        const db = await window.dbPromise;
        if (!db.objectStoreNames.contains('UserStore')) return;
        const transaction = db.transaction(['UserStore'], 'readwrite');
        const store = transaction.objectStore('UserStore');
        store.put(users, 'allUsers');
    } catch (e) {
        // Fallback silently if UserStore isn't available
    }
};
