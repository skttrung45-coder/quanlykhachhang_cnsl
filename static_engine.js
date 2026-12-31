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
    chunkAccessOrder: [],
    MAX_CACHED_CHUNKS: 12,
    _lastSearchCache: null,
    chunkVersions: {},
    isAvailable: false,

    _touchChunkLRU(key) {
        const idx = this.chunkAccessOrder.indexOf(key);
        if (idx >= 0) this.chunkAccessOrder.splice(idx, 1);
        this.chunkAccessOrder.push(key);
    },

    _evictChunksIfNeeded() {
        while (this.chunkAccessOrder.length > this.MAX_CACHED_CHUNKS) {
            const oldestKey = this.chunkAccessOrder.shift();
            if (oldestKey && this.loadedChunks[oldestKey]) {
                delete this.loadedChunks[oldestKey];
            }
        }
    },

    async init(force = false) {
        if (this.summaryData && !force) return true;
        try {
            const url = `${getStaticDataUrl('data/summary.json')}?t=${Date.now()}`;
            const res = await fetch(url, { cache: 'no-store' });
            if (!res.ok) return false;
            const nextSummary = await res.json();
            const nextVersions = nextSummary.chunkVersions || {};

            // Xoá cache chunk trong bộ nhớ đối với các kỳ đã thay đổi hoặc bị xoá
            if (Object.keys(nextVersions).length > 0) {
                for (const key of Object.keys(this.loadedChunks)) {
                    if (!nextVersions[key] || this.chunkVersions[key] !== nextVersions[key]) {
                        delete this.loadedChunks[key];
                        const idx = this.chunkAccessOrder.indexOf(key);
                        if (idx >= 0) this.chunkAccessOrder.splice(idx, 1);
                    }
                }
            } else if (force) {
                this.loadedChunks = {};
                this.chunkAccessOrder = [];
            }

            if (force || !this.summaryData || this.summaryData.builtAt !== nextSummary.builtAt) {
                this._lastSearchCache = null;
            }

            this.summaryData = nextSummary;
            this.chunkVersions = nextVersions;
            this.isAvailable = true;
            console.log(`[StaticEngine] Đã nạp summary.json (${(this.summaryData.totalRecords || 0).toLocaleString('vi-VN')} dòng, ${(this.summaryData.monthly || []).length} kỳ, cập nhật: ${this.summaryData.builtAt || ''}).`);
            return true;
        } catch (e) {
            console.log("[StaticEngine] Không tìm thấy data/summary.json (chạy fallback):", e.message);
            return false;
        }
    },

    async fetchChunkRaw(nam, thang) {
        const key = `${nam}_${String(thang).padStart(2, '0')}`;
        if (this.loadedChunks[key]) {
            this._touchChunkLRU(key);
            const ch = this.loadedChunks[key];
            return { nam: ch.nam, thang: ch.thang, cols: ch.cols, rows: ch.rows };
        }

        try {
            const ver = (this.chunkVersions && this.chunkVersions[key]) || (this.summaryData && this.summaryData.builtAt) || '';
            const baseUrl = getStaticDataUrl(`data/chunks/${key}.json`);
            const url = ver ? `${baseUrl}?v=${encodeURIComponent(ver)}` : baseUrl;
            const res = await fetch(url);
            if (!res.ok) return null;
            const data = await res.json();
            return {
                nam: data.nam,
                thang: data.thang,
                cols: data.cols,
                rows: data.rows || []
            };
        } catch (e) {
            console.warn(`[StaticEngine] Lỗi khi tải chunk raw ${key}:`, e);
            return null;
        }
    },

    async loadChunk(nam, thang) {
        const key = `${nam}_${String(thang).padStart(2, '0')}`;
        if (this.loadedChunks[key]) {
            this._touchChunkLRU(key);
            return this.loadedChunks[key];
        }

        try {
            const data = await this.fetchChunkRaw(nam, thang);
            if (!data) return null;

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
            this._touchChunkLRU(key);
            this._evictChunksIfNeeded();
            return this.loadedChunks[key];
        } catch (e) {
            console.warn(`[StaticEngine] Lỗi khi nạp chunk ${key}:`, e);
            return null;
        }
    },

    rowArrayToObject(r) {
        return {
            donVi: r[0],
            maKhachHang: r[1],
            tenKhachHang: r[2],
            nam: r[3],
            thang: r[4],
            maTuyenDoc: r[5],
            maPhamVi: r[6],
            mucDich: r[7],
            maDoiTuongGia: r[8],
            tieuThu: r[9],
            thanhTien: r[10],
            phiVAT: r[11],
            phiBVMT: r[12],
            phiDuyTriDauNoi: r[13],
            tongTien: r[14]
        };
    },

    getMatchingPeriods(filteredCube) {
        const periodMap = new Map();
        for (let i = 0; i < filteredCube.length; i++) {
            const r = filteredCube[i];
            const y = r[0], m = r[1];
            const key = `${y}_${String(m).padStart(2, '0')}`;
            let entry = periodMap.get(key);
            if (!entry) {
                entry = { nam: y, thang: m, count: 0 };
                periodMap.set(key, entry);
            }
            entry.count += r[7];
        }
        return Array.from(periodMap.values()).sort((a, b) => (b.nam - a.nam) || (b.thang - a.thang));
    },

    buildRowMatcher(payload, includeSearch = true) {
        const donVi = payload && payload.donVi && payload.donVi.length ? new Set(payload.donVi) : null;
        const maTuyenDoc = payload && payload.maTuyenDoc && payload.maTuyenDoc.length ? new Set(payload.maTuyenDoc) : null;
        const maPhamVi = payload && payload.maPhamVi && payload.maPhamVi.length ? new Set(payload.maPhamVi) : null;
        const mucDich = payload && payload.mucDich && payload.mucDich.length ? new Set(payload.mucDich) : null;
        const maDoiTuongGia = payload && payload.maDoiTuongGia && payload.maDoiTuongGia.length ? new Set(payload.maDoiTuongGia) : null;
        const term = includeSearch && payload && payload.searchTerm ? String(payload.searchTerm).trim().toLowerCase() : '';

        if (!donVi && !maTuyenDoc && !maPhamVi && !mucDich && !maDoiTuongGia && !term) {
            return null;
        }

        return (r) => {
            if (donVi && !donVi.has(r[0])) return false;
            if (maTuyenDoc && !maTuyenDoc.has(r[5])) return false;
            if (maPhamVi && !maPhamVi.has(r[6])) return false;
            if (mucDich && !mucDich.has(r[7])) return false;
            if (maDoiTuongGia && !maDoiTuongGia.has(r[8])) return false;
            if (term) {
                const mk = r[1] ? String(r[1]).toLowerCase() : '';
                const tk = r[2] ? String(r[2]).toLowerCase() : '';
                if (!mk.includes(term) && !tk.includes(term)) return false;
            }
            return true;
        };
    },

    getSummaryMatrixRows(payload) {
        if (!this.summaryData) return [];
        const filteredCube = this.filterCubeRows(this.summaryData.cube.rows, payload);
        const rows = new Array(filteredCube.length);
        for (let i = 0; i < filteredCube.length; i++) {
            const r = filteredCube[i];
            rows[i] = {
                donVi: r[2],
                nam: r[0],
                thang: r[1],
                tieuThu: r[9],
                tongTien: r[13]
            };
        }
        return rows;
    },

    async streamDetailRows(payload, onBatch, onProgress) {
        if (!this.summaryData) return 0;
        const filteredCube = this.filterCubeRows(this.summaryData.cube.rows, payload);
        const periods = this.getMatchingPeriods(filteredCube);
        const matcher = this.buildRowMatcher(payload, true);
        const totalPeriods = periods.length;
        const BATCH_SIZE = 4;
        let totalRows = 0;

        for (let i = 0; i < totalPeriods; i += BATCH_SIZE) {
            const slice = periods.slice(i, i + BATCH_SIZE);
            const chunks = await Promise.all(slice.map(p => this.fetchChunkRaw(p.nam, p.thang)));
            for (let j = 0; j < chunks.length; j++) {
                const ch = chunks[j];
                const p = slice[j];
                if (!ch || !ch.rows) continue;
                const matched = matcher ? ch.rows.filter(matcher) : ch.rows;
                if (matched.length > 0) {
                    totalRows += matched.length;
                    if (onBatch) await onBatch(matched, p);
                }
            }
            if (onProgress) {
                onProgress(Math.min(i + slice.length, totalPeriods), totalPeriods, totalRows);
            }
        }
        return totalRows;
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

        // 4. Nạp dữ liệu chi tiết hóa đơn trên TẤT CẢ các kỳ khớp bộ lọc (Multi-period Lazy Loading)
        const matchingPeriods = this.getMatchingPeriods(filteredCube);
        const searchTerm = (payload.searchTerm || '').trim().toLowerCase();

        const pageSize = payload.pageSize || 100;
        const page = Math.max(1, Number(payload.page) || 1);
        const limit = payload.limit !== undefined ? Number(payload.limit) : pageSize;
        const offset = payload.offset !== undefined ? Number(payload.offset) : (page - 1) * pageSize;

        let detail_records = [];
        let total_detail = matchingPeriods.reduce((acc, p) => acc + p.count, 0);
        let resultSummary = summary;

        if (payload.exportType === 'summary' && !searchTerm && payload.limit === undefined) {
            // Tab tổng hợp / biểu đồ không cần tải chunk chi tiết
            detail_records = [];
        } else if (!searchTerm) {
            // Không có từ khóa tìm kiếm: chỉ tải đúng 1-2 kỳ giao với [offset, offset + limit)
            if (limit > 0 && matchingPeriods.length > 0) {
                const matcher = this.buildRowMatcher(payload, false);
                let cursor = 0;
                const endOffset = offset + limit;

                for (let i = 0; i < matchingPeriods.length; i++) {
                    const p = matchingPeriods[i];
                    const pEnd = cursor + p.count;
                    if (pEnd <= offset) {
                        cursor = pEnd;
                        continue;
                    }
                    if (cursor >= endOffset) break;

                    const chunk = await this.loadChunk(p.nam, p.thang);
                    if (chunk && chunk.rows) {
                        const rows = matcher ? chunk.rows.filter(matcher) : chunk.rows;
                        const localStart = Math.max(0, offset - cursor);
                        const localEnd = Math.min(rows.length, endOffset - cursor);
                        for (let k = localStart; k < localEnd; k++) {
                            detail_records.push(this.rowArrayToObject(rows[k]));
                        }
                    }
                    cursor = pEnd;
                }
            }
        } else {
            // Có từ khóa tìm kiếm: quét toàn bộ các kỳ khớp bộ lọc (có cache cho phân trang tức thì)
            const cacheKey = JSON.stringify({
                builtAt: this.summaryData.builtAt || '',
                donVi: payload.donVi || [],
                maTuyenDoc: payload.maTuyenDoc || [],
                maPhamVi: payload.maPhamVi || [],
                mucDich: payload.mucDich || [],
                maDoiTuongGia: payload.maDoiTuongGia || [],
                nam: payload.nam || [],
                thang: payload.thang || [],
                searchTerm
            });

            let matchedRows;
            let searchSummary;
            if (this._lastSearchCache && this._lastSearchCache.key === cacheKey) {
                matchedRows = this._lastSearchCache.rows;
                searchSummary = this._lastSearchCache.summary;
            } else {
                const matcher = this.buildRowMatcher(payload, true);
                matchedRows = [];
                let sSL = 0, sTHT = 0, sVAT = 0, sBVMT = 0, sTong = 0;
                const maxMPerYear = {};
                const BATCH_SIZE = 6;

                for (let i = 0; i < matchingPeriods.length; i += BATCH_SIZE) {
                    const slice = matchingPeriods.slice(i, i + BATCH_SIZE);
                    const chunks = await Promise.all(slice.map(p => this.fetchChunkRaw(p.nam, p.thang)));
                    for (let j = 0; j < chunks.length; j++) {
                        const ch = chunks[j];
                        if (!ch || !ch.rows) continue;
                        const rows = matcher ? ch.rows.filter(matcher) : ch.rows;
                        for (let k = 0; k < rows.length; k++) {
                            const r = rows[k];
                            matchedRows.push(r);
                            const y = r[3], m = r[4];
                            if (!maxMPerYear[y] || m > maxMPerYear[y]) maxMPerYear[y] = m;
                            sSL += Number(r[9]) || 0;
                            sTHT += Number(r[10]) || 0;
                            sVAT += Number(r[11]) || 0;
                            sBVMT += Number(r[12]) || 0;
                            sTong += Number(r[14]) || 0;
                        }
                    }
                }

                const uniqueKH = new Set();
                for (let i = 0; i < matchedRows.length; i++) {
                    const r = matchedRows[i];
                    if (r[1] && r[4] === maxMPerYear[r[3]]) {
                        uniqueKH.add(r[1]);
                    }
                }

                searchSummary = {
                    tongSảnLượng: sSL,
                    tongThànhTiền: sTHT,
                    tongVAT: sVAT,
                    tongPhíBVMT: sBVMT,
                    tongTiền: sTong,
                    tongKháchHàng: uniqueKH.size,
                    tongHóaĐơn: matchedRows.length
                };

                this._lastSearchCache = { key: cacheKey, rows: matchedRows, summary: searchSummary };
            }

            resultSummary = searchSummary;
            total_detail = matchedRows.length;
            if (limit > 0) {
                const sliceEnd = Math.min(matchedRows.length, offset + limit);
                for (let k = offset; k < sliceEnd; k++) {
                    detail_records.push(this.rowArrayToObject(matchedRows[k]));
                }
            }
        }

        const totalPages = Math.max(1, Math.ceil(total_detail / pageSize));

        return {
            summary: resultSummary,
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
    },

    async zeroVolumeCheck(payload) {
        const shiftYM = (y, m, delta) => {
            const total = y * 12 + (m - 1) + delta;
            return {
                nam: Math.floor(total / 12),
                thang: (total % 12) + 1
            };
        };

        let p1, p2, p3, p4;
        if (payload.nam1 && payload.thang1) {
            const nam1 = Number(payload.nam1);
            const thang1 = Number(payload.thang1);
            p1 = { nam: nam1, thang: thang1 };
            p2 = shiftYM(nam1, thang1, 1);
            p3 = shiftYM(nam1, thang1, 2);
            if (payload.nam4 && payload.thang4) {
                p4 = { nam: Number(payload.nam4), thang: Number(payload.thang4) };
            } else {
                p4 = shiftYM(nam1, thang1, 3);
            }
        } else {
            const nam4 = Number(payload.nam || payload.nam4) || 2026;
            const thang4 = Number(payload.thang || payload.thang4) || 9;
            p1 = shiftYM(nam4, thang4, -3);
            p2 = shiftYM(nam4, thang4, -2);
            p3 = shiftYM(nam4, thang4, -1);
            p4 = { nam: nam4, thang: thang4 };
        }

        const minVol = Number(payload.minVolume) || 0;
        const searchTerm = (payload.searchTerm || '').trim().toLowerCase();

        const periods = [p1, p2, p3, p4].map(p => ({
            nam: p.nam,
            thang: p.thang,
            label: `${String(p.thang).padStart(2, '0')}/${p.nam}`
        }));

        const donVi = payload.donVi && payload.donVi.length ? new Set(payload.donVi.map(d => String(d).trim().toUpperCase())) : null;
        const maTuyenDoc = payload.maTuyenDoc && payload.maTuyenDoc.length ? new Set(payload.maTuyenDoc) : null;
        const maPhamVi = payload.maPhamVi && payload.maPhamVi.length ? new Set(payload.maPhamVi) : null;
        const mucDich = payload.mucDich && payload.mucDich.length ? new Set(payload.mucDich) : null;
        const maDoiTuongGia = payload.maDoiTuongGia && payload.maDoiTuongGia.length ? new Set(payload.maDoiTuongGia) : null;

        const checkFilter = (r) => {
            if (donVi && !donVi.has(String(r.donVi || '').trim().toUpperCase())) return false;
            if (maTuyenDoc && !maTuyenDoc.has(r.maTuyenDoc)) return false;
            if (maPhamVi && !maPhamVi.has(r.maPhamVi)) return false;
            if (mucDich && !mucDich.has(r.mucDich)) return false;
            if (maDoiTuongGia && !maDoiTuongGia.has(r.maDoiTuongGia)) return false;
            return true;
        };

        const [ch1, ch2, ch3, ch4] = await Promise.all([
            this.loadChunk(p1.nam, p1.thang),
            this.loadChunk(p2.nam, p2.thang),
            this.loadChunk(p3.nam, p3.thang),
            this.loadChunk(p4.nam, p4.thang)
        ]);

        const missingPeriods = [];
        [ch1, ch2, ch3, ch4].forEach((ch, idx) => {
            if (!ch || !ch.objects || ch.objects.length === 0) {
                missingPeriods.push(periods[idx].label);
            }
        });

        const buildZeroSet = (ch) => {
            const sumMap = new Map();
            if (ch && ch.objects) {
                ch.objects.forEach(r => {
                    if (!r.maKhachHang || !checkFilter(r)) return;
                    const prev = sumMap.get(r.maKhachHang) || 0;
                    sumMap.set(r.maKhachHang, prev + (Number(r.tieuThu) || 0));
                });
            }
            const zeroSet = new Set();
            sumMap.forEach((sl, code) => {
                if (sl <= 0) zeroSet.add(code);
            });
            return zeroSet;
        };

        const zeroM1 = buildZeroSet(ch1);
        const zeroM2 = buildZeroSet(ch2);

        // Bước 1: Tìm danh sách KH có sản lượng = 0 liên tiếp 3 tháng (T1, T2, T3)
        const mapM3 = new Map();
        if (ch3 && ch3.objects) {
            ch3.objects.forEach(r => {
                const code = r.maKhachHang;
                if (!code || !zeroM1.has(code) || !zeroM2.has(code) || !checkFilter(r)) return;
                if (!mapM3.has(code)) {
                    mapM3.set(code, {
                        maKhachHang: code,
                        tenKhachHang: r.tenKhachHang || '',
                        donVi: String(r.donVi || '').trim().toUpperCase(),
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
                item.tieuThuT3 += Number(r.tieuThu) || 0;
                item.phiDuyTriT3 += Number(r.phiDuyTriDauNoi) || 0;
                item.tongTienT3 += Number(r.tongTien) || 0;
            });
        }

        // Loại bỏ những KH có tổng sản lượng M3 > 0
        mapM3.forEach((val, code) => {
            if (val.tieuThuT3 > 0) mapM3.delete(code);
        });

        // Bước 2: Đếm tổng danh sách KH tháng thứ 4 và gom dữ liệu KH tháng 4 để so sánh với danh sách Bước 1
        const allM4Codes = new Set();
        const mapM4 = new Map();
        if (ch4 && ch4.objects) {
            ch4.objects.forEach(r => {
                const code = r.maKhachHang;
                if (!code) return;
                if (checkFilter(r)) {
                    allM4Codes.add(code);
                }
                if (!mapM3.has(code)) return;
                if (!mapM4.has(code)) {
                    mapM4.set(code, {
                        tenKhachHang: r.tenKhachHang || '',
                        donVi: String(r.donVi || '').trim().toUpperCase(),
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
                item.tieuThu += Number(r.tieuThu) || 0;
                item.thanhTien += Number(r.thanhTien) || 0;
                item.tongTien += Number(r.tongTien) || 0;
            });
        }

        const zero3mList = [];
        const activeM4 = [];
        const cancelledM4 = [];
        let activeGtZeroCount = 0;
        let activeEqZeroCount = 0;

        mapM3.forEach((m3, code) => {
            const m4 = mapM4.get(code);
            const tenKH = (m4 && m4.tenKhachHang) || m3.tenKhachHang || '';
            if (searchTerm) {
                if (!code.toLowerCase().includes(searchTerm) && !tenKH.toLowerCase().includes(searchTerm)) {
                    return;
                }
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
                // Có mặt trong tổng danh sách khách hàng tháng thứ 4 -> tính là có phát sinh sản lượng dù SL = 0
                if (slM4 >= minVol) {
                    activeM4.push(item);
                    if (slM4 > 0) activeGtZeroCount++;
                    else activeEqZeroCount++;
                }
            }
        });

        zero3mList.sort((a, b) => String(a.donVi).localeCompare(String(b.donVi), 'vi') || String(a.maTuyenDoc).localeCompare(String(b.maTuyenDoc)) || String(a.maKhachHang).localeCompare(String(b.maKhachHang)));
        activeM4.sort((a, b) => (b.tieuThu - a.tieuThu) || String(a.donVi).localeCompare(String(b.donVi), 'vi') || String(a.maKhachHang).localeCompare(String(b.maKhachHang)));
        cancelledM4.sort((a, b) => String(a.donVi).localeCompare(String(b.donVi), 'vi') || String(a.maTuyenDoc).localeCompare(String(b.maTuyenDoc)) || String(a.maKhachHang).localeCompare(String(b.maKhachHang)));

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
    }
};
