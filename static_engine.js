// =========================================================================
// Static Data Engine for GitHub Pages (Pre-aggregated Cube & Chunked Data)
// Phục vụ chạy tĩnh 100% không cần Server, tương thích hoàn toàn phần cứng yếu.
// =========================================================================

function getStaticDataUrl(relPath) {
    if (typeof window === 'undefined' || !window.location) return relPath;
    let href = window.location.href.split('?')[0].split('#')[0];
    if (href.endsWith('.html') || href.endsWith('.htm')) {
        href = href.substring(0, href.lastIndexOf('/') + 1);
    } else if (!href.endsWith('/')) {
        href += '/';
    }
    return `${href}${relPath}`;
}

window.staticEngine = {
    summaryData: null,
    loadedChunks: {},
    isAvailable: false,

    async init() {
        if (this.summaryData) return true;
        try {
            const url = getStaticDataUrl('data/summary.json');
            const res = await fetch(url, { cache: 'no-store' });
            if (!res.ok) return false;
            this.summaryData = await res.json();
            this.isAvailable = true;
            console.log(`[StaticEngine] Đã nạp thành công summary.json (${this.summaryData.totalRecords.toLocaleString('vi-VN')} dòng tổng hợp). URL: ${url}`);
            return true;
        } catch (e) {
            console.log("[StaticEngine] Không tìm thấy data/summary.json (chạy fallback):", e.message);
            return false;
        }
    },

    async loadChunk(nam, thang) {
        const key = `${nam}_${String(thang).padStart(2, '0')}`;
        if (this.loadedChunks[key]) return this.loadedChunks[key];

        try {
            const url = getStaticDataUrl(`data/chunks/${key}.json`);
            const res = await fetch(url);

            if (!res.ok) return null;
            const data = await res.json();

            const cols = data.cols;
            const objects = data.rows.map(r => {
                const obj = {};
                for (let i = 0; i < cols.length; i++) {
                    obj[cols[i]] = r[i];
                }
                return obj;
            });

            this.loadedChunks[key] = {
                nam: data.nam,
                thang: data.thang,
                cols: data.cols,
                rows: data.rows,
                objects: objects
            };
            return this.loadedChunks[key];
        } catch (e) {
            console.warn(`[StaticEngine] Lỗi khi nạp chunk ${key}:`, e);
            return null;
        }
    },

    getFilters(payload) {
        if (!this.summaryData) return null;
        const allFilters = this.summaryData.filters;

        const hasActiveFilters = payload && (
            (payload.donVi && payload.donVi.length) ||
            (payload.maTuyenDoc && payload.maTuyenDoc.length) ||
            (payload.maPhamVi && payload.maPhamVi.length) ||
            (payload.mucDich && payload.mucDich.length) ||
            (payload.maDoiTuongGia && payload.maDoiTuongGia.length) ||
            (payload.nam && payload.nam.length) ||
            (payload.thang && payload.thang.length)
        );

        if (!hasActiveFilters) {
            return allFilters;
        }

        // Lọc qua Cube (19k dòng) để trả về các lựa chọn còn hiệu lực (cascading)
        const cube = this.summaryData.cube.rows;
        const filtered = this.filterCubeRows(cube, payload);

        const getDistinct = (idx) => {
            const s = new Set();
            for (let i = 0; i < filtered.length; i++) {
                if (filtered[i][idx] !== null && filtered[i][idx] !== '') {
                    s.add(filtered[i][idx]);
                }
            }
            return Array.from(s);
        };

        return {
            donVi: getDistinct(2).sort((a,b) => String(a).localeCompare(String(b), 'vi')),
            maTuyenDoc: getDistinct(3).sort(),
            maPhamVi: getDistinct(4).sort(),
            mucDich: getDistinct(5).sort(),
            maDoiTuongGia: getDistinct(6).sort(),
            nam: getDistinct(0).sort((a,b) => b - a),
            thang: getDistinct(1).sort((a,b) => a - b)
        };
    },

    filterCubeRows(rows, payload) {
        if (!payload) return rows;
        const donVi = payload.donVi && payload.donVi.length ? new Set(payload.donVi) : null;
        const maTuyenDoc = payload.maTuyenDoc && payload.maTuyenDoc.length ? new Set(payload.maTuyenDoc) : null;
        const maPhamVi = payload.maPhamVi && payload.maPhamVi.length ? new Set(payload.maPhamVi) : null;
        const mucDich = payload.mucDich && payload.mucDich.length ? new Set(payload.mucDich) : null;
        const maDoiTuongGia = payload.maDoiTuongGia && payload.maDoiTuongGia.length ? new Set(payload.maDoiTuongGia) : null;
        const nam = payload.nam && payload.nam.length ? new Set(payload.nam.map(Number)) : null;
        const thang = payload.thang && payload.thang.length ? new Set(payload.thang.map(Number)) : null;

        return rows.filter(r => {
            if (donVi && !donVi.has(r[2])) return false;
            if (maTuyenDoc && !maTuyenDoc.has(r[3])) return false;
            if (maPhamVi && !maPhamVi.has(r[4])) return false;
            if (mucDich && !mucDich.has(r[5])) return false;
            if (maDoiTuongGia && !maDoiTuongGia.has(r[6])) return false;
            if (nam && !nam.has(r[0])) return false;
            if (thang && !thang.has(r[1])) return false;
            return true;
        });
    },

    async query(payload) {
        if (!this.summaryData) return null;

        const cube = this.summaryData.cube.rows;
        const filteredCube = this.filterCubeRows(cube, payload);

        // 1. Tổng hợp số liệu KPI
        let tongSanLuong = 0, tongThanhTien = 0, tongVAT = 0, tongPhiBVMT = 0, tongTien = 0, tongHoaDon = 0;
        const maxThangPerYear = {};

        for (let i = 0; i < filteredCube.length; i++) {
            const r = filteredCube[i];
            const y = r[0], m = r[1];
            if (!maxThangPerYear[y] || m > maxThangPerYear[y]) {
                maxThangPerYear[y] = m;
            }
            tongHoaDon += r[7];
            tongSanLuong += r[9];
            tongThanhTien += r[10];
            tongVAT += r[11];
            tongPhiBVMT += r[12];
            tongTien += r[13];
        }

        let tongKhachHang = 0;
        for (let i = 0; i < filteredCube.length; i++) {
            const r = filteredCube[i];
            if (r[1] === maxThangPerYear[r[0]]) {
                tongKhachHang += r[8];
            }
        }

        const summary = {
            tongSảnLượng: tongSanLuong,
            tongThànhTiền: tongThanhTien,
            tongVAT: tongVAT,
            tongPhíBVMT: tongPhiBVMT,
            tongTiền: tongTien,
            tongKháchHàng: tongKhachHang,
            tongHóaĐơn: tongHoaDon
        };

        // 2. Xác định metadata YoY
        const yearsSet = new Set(filteredCube.map(r => r[0]));
        const availableYears = Array.from(yearsSet).sort((a,b) => b - a);
        const year_now = availableYears[0] || 0;
        const year_prev = availableYears[1] || 0;

        let yoy_metadata = null;
        let months_now = new Set();
        if (year_now > 0) {
            for (let i = 0; i < filteredCube.length; i++) {
                if (filteredCube[i][0] === year_now) {
                    months_now.add(filteredCube[i][1]);
                }
            }
        }

        if (year_now > 0 && year_prev > 0 && months_now.size > 0) {
            yoy_metadata = {
                year_now,
                year_prev,
                months_now: Array.from(months_now).sort((a,b) => a - b)
            };
        }

        // 3. Tính toán Grouped records
        let groupCol = payload.groupBy || 'donVi';
        const validGroups = ['donVi', 'maTuyenDoc', 'maPhamVi', 'mucDich', 'maDoiTuongGia', 'nam', 'thang', 'banNien'];
        if (!validGroups.includes(groupCol)) groupCol = 'donVi';

        const colIndexMap = {
            'nam': 0, 'thang': 1, 'donVi': 2, 'maTuyenDoc': 3,
            'maPhamVi': 4, 'mucDich': 5, 'maDoiTuongGia': 6
        };

        let stat_grouped = [];
        if (filteredCube.length > 0) {
            const compRows = (yoy_metadata && months_now.size > 0) 
                ? filteredCube.filter(r => r[0] !== year_prev || months_now.has(r[1]))
                : filteredCube;

            const groups = {};
            for (let i = 0; i < compRows.length; i++) {
                const r = compRows[i];
                let gVal = '';
                if (groupCol === 'banNien') {
                    gVal = r[1] <= 6 ? '6 Tháng đầu năm (H1)' : '6 Tháng cuối năm (H2)';
                } else {
                    gVal = r[colIndexMap[groupCol]];
                }

                const gKey = groupCol === 'nam' ? r[0] : `${gVal}|${r[0]}`;
                if (!groups[gKey]) {
                    groups[gKey] = {
                        [groupCol]: gVal,
                        nam: r[0],
                        tieuThu: 0, thanhTien: 0, tongTien: 0, soKhachHang: 0
                    };
                }

                groups[gKey].tieuThu += r[9];
                groups[gKey].thanhTien += r[10];
                groups[gKey].tongTien += r[13];

                if (r[1] === maxThangPerYear[r[0]]) {
                    groups[gKey].soKhachHang += r[8];
                }
            }

            const rawStat = Object.values(groups);

            if (groupCol !== 'nam' && yoy_metadata) {
                const pivot = {};
                rawStat.forEach(g => {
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

                if (groupCol === 'thang') {
                    stat_grouped.sort((a,b) => Number(a[groupCol]) - Number(b[groupCol]));
                } else {
                    stat_grouped.sort((a,b) => String(a[groupCol]).localeCompare(String(b[groupCol]), 'vi'));
                }
            } else {
                stat_grouped = rawStat.sort((a,b) => {
                    if (a.nam !== b.nam) return a.nam - b.nam;
                    return String(a[groupCol]).localeCompare(String(b[groupCol]), 'vi');
                });
            }
        }

        // 4. Nạp dữ liệu chi tiết hóa đơn (Lazy loading Month Chunk)
        let targetNam = payload.nam && payload.nam.length ? Number(payload.nam[0]) : null;
        let targetThang = payload.thang && payload.thang.length ? Number(payload.thang[0]) : null;

        if (!targetNam || !targetThang) {
            // Mặc định lấy tháng mới nhất có sẵn
            const latest = this.summaryData.monthly[0];
            if (latest) {
                targetNam = targetNam || latest.nam;
                targetThang = targetThang || latest.thang;
            }
        }

        let detail_records = [];
        let total_detail = 0;

        const pageSize = payload.pageSize || 100;
        const page = payload.page || 1;
        const limit = payload.limit !== undefined ? payload.limit : pageSize;
        const offset = payload.offset !== undefined ? payload.offset : (page - 1) * pageSize;

        if (targetNam && targetThang) {
            const chunk = await this.loadChunk(targetNam, targetThang);
            if (chunk && chunk.objects) {
                let rows = chunk.objects;

                if (payload.donVi && payload.donVi.length) rows = rows.filter(r => payload.donVi.includes(r.donVi));
                if (payload.maTuyenDoc && payload.maTuyenDoc.length) rows = rows.filter(r => payload.maTuyenDoc.includes(r.maTuyenDoc));
                if (payload.maPhamVi && payload.maPhamVi.length) rows = rows.filter(r => payload.maPhamVi.includes(r.maPhamVi));
                if (payload.mucDich && payload.mucDich.length) rows = rows.filter(r => payload.mucDich.includes(r.mucDich));
                if (payload.maDoiTuongGia && payload.maDoiTuongGia.length) rows = rows.filter(r => payload.maDoiTuongGia.includes(r.maDoiTuongGia));

                if (payload.searchTerm && payload.searchTerm.trim()) {
                    const term = payload.searchTerm.trim().toLowerCase();
                    rows = rows.filter(r => 
                        (r.maKhachHang && r.maKhachHang.toLowerCase().includes(term)) ||
                        (r.tenKhachHang && r.tenKhachHang.toLowerCase().includes(term))
                    );
                }

                total_detail = rows.length;
                detail_records = rows.slice(offset, offset + limit);
            }
        }

        const totalPages = Math.max(1, Math.ceil(total_detail / pageSize));

        return {
            summary,
            grouped_records: stat_grouped,
            detail_records,
            yoy_metadata,
            total_detail,
            currentPage: page,
            totalPages
        };
    },

    async customerChanges(payload) {
        const namA = Number(payload.namA) || 2025;
        const thangAArr = (payload.thangA || []).map(Number);
        const namB = Number(payload.namB) || 2026;
        const thangB = Number(payload.thangB) || 1;
        const donVi = payload.donVi && payload.donVi.length ? new Set(payload.donVi) : null;

        // Nạp các tháng cho Kỳ A
        const mapA = new Map();
        for (const m of thangAArr) {
            const ch = await this.loadChunk(namA, m);
            if (ch && ch.objects) {
                ch.objects.forEach(r => {
                    if (donVi && !donVi.has(r.donVi)) return;
                    if (r.maKhachHang) {
                        if (!mapA.has(r.maKhachHang) || r.tieuThu > mapA.get(r.maKhachHang).tieuThu) {
                            mapA.set(r.maKhachHang, r);
                        }
                    }
                });
            }
        }

        // Nạp Kỳ B
        const mapB = new Map();
        const chB = await this.loadChunk(namB, thangB);
        if (chB && chB.objects) {
            chB.objects.forEach(r => {
                if (donVi && !donVi.has(r.donVi)) return;
                if (r.maKhachHang) {
                    if (!mapB.has(r.maKhachHang) || r.tieuThu > mapB.get(r.maKhachHang).tieuThu) {
                        mapB.set(r.maKhachHang, r);
                    }
                }
            });
        }

        const newCustomers = [];
        const reinstatedCustomers = [];
        const cancelledCustomers = [];

        mapB.forEach((val, code) => {
            if (!mapA.has(code)) {
                newCustomers.push(val);
            }
        });

        mapA.forEach((val, code) => {
            if (!mapB.has(code)) {
                cancelledCustomers.push(val);
            }
        });

        const limit = payload.isExport ? undefined : 100;

        return {
            totalA: mapA.size,
            totalB: mapB.size,
            newCount: newCustomers.length,
            reinstatedCount: reinstatedCustomers.length,
            cancelledCount: cancelledCustomers.length,
            newCustomers: limit ? newCustomers.slice(0, limit) : newCustomers,
            reinstatedCustomers: limit ? reinstatedCustomers.slice(0, limit) : reinstatedCustomers,
            cancelledCustomers: limit ? cancelledCustomers.slice(0, limit) : cancelledCustomers
        };
    },

    async topVolumeChanges(payload) {
        const namA = Number(payload.namA) || 2025;
        const thangAArr = Array.isArray(payload.thangA) ? payload.thangA.map(Number) : [Number(payload.thangA)];
        const namB = Number(payload.namB) || 2026;
        const thangBArr = Array.isArray(payload.thangB) ? payload.thangB.map(Number) : [Number(payload.thangB)];

        const donVi = payload.donVi && payload.donVi.length ? new Set(payload.donVi) : null;
        const maTuyenDoc = payload.maTuyenDoc && payload.maTuyenDoc.length ? new Set(payload.maTuyenDoc) : null;
        const maPhamVi = payload.maPhamVi && payload.maPhamVi.length ? new Set(payload.maPhamVi) : null;
        const mucDich = payload.mucDich && payload.mucDich.length ? new Set(payload.mucDich) : null;
        const maDoiTuongGia = payload.maDoiTuongGia && payload.maDoiTuongGia.length ? new Set(payload.maDoiTuongGia) : null;

        const checkFilter = (r) => {
            if (donVi && !donVi.has(r.donVi)) return false;
            if (maTuyenDoc && !maTuyenDoc.has(r.maTuyenDoc)) return false;
            if (maPhamVi && !maPhamVi.has(r.maPhamVi)) return false;
            if (mucDich && !mucDich.has(r.mucDich)) return false;
            if (maDoiTuongGia && !maDoiTuongGia.has(r.maDoiTuongGia)) return false;
            return true;
        };

        const mapA = new Map();
        for (const m of thangAArr) {
            const ch = await this.loadChunk(namA, m);
            if (ch && ch.objects) {
                ch.objects.forEach(r => {
                    if (!checkFilter(r) || !r.maKhachHang) return;
                    if (!mapA.has(r.maKhachHang)) {
                        mapA.set(r.maKhachHang, { tieuThu: 0, tenKhachHang: r.tenKhachHang, donVi: r.donVi, mucDich: r.mucDich, maTuyenDoc: r.maTuyenDoc });
                    }
                    mapA.get(r.maKhachHang).tieuThu += Number(r.tieuThu) || 0;
                });
            }
        }

        const mapB = new Map();
        for (const m of thangBArr) {
            const ch = await this.loadChunk(namB, m);
            if (ch && ch.objects) {
                ch.objects.forEach(r => {
                    if (!checkFilter(r) || !r.maKhachHang) return;
                    if (!mapB.has(r.maKhachHang)) {
                        mapB.set(r.maKhachHang, { tieuThu: 0, tenKhachHang: r.tenKhachHang, donVi: r.donVi, mucDich: r.mucDich, maTuyenDoc: r.maTuyenDoc });
                    }
                    mapB.get(r.maKhachHang).tieuThu += Number(r.tieuThu) || 0;
                });
            }
        }

        const allCodes = new Set([...mapA.keys(), ...mapB.keys()]);
        const mode = payload.mode || 'increase';
        const minVol = Number(payload.minVolume) || 0;
        const sortBy = payload.sortBy || 'percent';

        const results = [];
        allCodes.forEach(code => {
            const itemA = mapA.get(code);
            const itemB = mapB.get(code);

            const slA = itemA ? itemA.tieuThu : 0;
            const slB = itemB ? itemB.tieuThu : 0;
            const tenKH = (itemB ? itemB.tenKhachHang : '') || (itemA ? itemA.tenKhachHang : '');
            const dv = (itemB ? itemB.donVi : '') || (itemA ? itemA.donVi : '');
            const md = (itemB ? itemB.mucDich : '') || (itemA ? itemA.mucDich : '');
            const mt = (itemB ? itemB.maTuyenDoc : '') || (itemA ? itemA.maTuyenDoc : '');

            const delta = slB - slA;

            if (mode === 'increase') {
                if (delta > 0 && delta >= minVol) {
                    const isNew = (slA === 0);
                    const pct = slA > 0 ? ((slB - slA) / slA) * 100 : 999999;
                    results.push({
                        maKhachHang: code,
                        tenKhachHang: tenKH,
                        donVi: dv,
                        mucDich: md,
                        maTuyenDoc: mt,
                        slA, slB, delta, pct, isNew
                    });
                }
            } else if (mode === 'decrease') {
                const drop = slA - slB;
                if (drop > 0 && drop >= minVol) {
                    const pct = slA > 0 ? ((slA - slB) / slA) * 100 : 0;
                    results.push({
                        maKhachHang: code,
                        tenKhachHang: tenKH,
                        donVi: dv,
                        mucDich: md,
                        maTuyenDoc: mt,
                        slA, slB, delta: -drop, drop, pct
                    });
                }
            }
        });

        if (sortBy === 'percent') {
            results.sort((a,b) => b.pct - a.pct);
        } else {
            if (mode === 'increase') {
                results.sort((a,b) => b.delta - a.delta);
            } else {
                results.sort((a,b) => b.drop - a.drop);
            }
        }

        const topN = payload.isExport ? results.length : (Number(payload.topN) || 20);
        const sliced = results.slice(0, topN);

        let totalVolDiff = 0, sumPct = 0, maxPct = 0, countPct = 0;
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
    }
};
