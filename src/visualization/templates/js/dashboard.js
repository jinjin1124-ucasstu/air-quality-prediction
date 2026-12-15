(function () {
    "use strict";

    var API = "/api/dashboard";
    var WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];

    var state = {
        year: null,
        meta: null,
        overview: null,
        trend: null,
        provinces: null,
        snapshot: null,
        cities: null,
        cityDetail: null,
        selectedProvince: null,
        selectedCity: null,
        provinceOrder: "worst",
        cityOrder: "desc",
        trendMetric: "aqi",
        searchQuery: "",
        loadSerial: 0,
        citySerial: 0,
        detailSerial: 0
    };

    var charts = {};
    var els = {};
    var toastTimer = null;
    var searchTimer = null;
    var resizeTimer = null;

    document.addEventListener("DOMContentLoaded", init);

    function init() {
        cacheDom();
        if (!window.echarts) {
            showToast("ECharts 资源加载失败，请检查 /js/echarts.min.js");
            return;
        }
        bindEvents();
        startClock();
        loadAll(false);
    }

    function cacheDom() {
        [
            "clock", "yearSelect", "refreshBtn",
            "kpiAqi", "kpiAqiGrade", "kpiAqiFoot", "kpiGoodRate", "kpiGoodFoot",
            "kpiCities", "kpiCitiesFoot", "kpiLatest", "kpiLatestFoot",
            "kpiDominant", "kpiDominantFoot",
            "provinceRanking", "provinceOrderTabs", "distributionChart",
            "chinaMap", "mapHint", "resetProvince",
            "trendChart", "trendTabs",
            "cityEmpty", "cityContent", "cityName", "cityProvince",
            "cityRankChip", "cityGrade", "gaugeChart", "cityMetrics",
            "cityDominant", "radarChart", "cityDiff", "cityTrend",
            "cityLatest", "cityAdvice", "cityScope",
            "cityTableTitle", "cityTableMeta", "cityOrderTabs",
            "citySearch", "cityOptions", "clearProvince", "cityTableBody",
            "footerMeta", "loading", "loadingText", "toast"
        ].forEach(function (id) {
            els[id] = document.getElementById(id);
        });
    }

    function bindEvents() {
        els.yearSelect.addEventListener("change", function () {
            var next = Number(els.yearSelect.value);
            if (!Number.isFinite(next) || next === state.year) {
                return;
            }
            state.year = next;
            state.selectedProvince = null;
            state.selectedCity = null;
            state.searchQuery = "";
            els.citySearch.value = "";
            state.cities = null;
            state.cityDetail = null;
            showCityEmpty();
            applyProvinceUi();
            loadAll(false);
        });

        els.refreshBtn.addEventListener("click", function () {
            loadAll(true);
        });

        els.provinceOrderTabs.addEventListener("click", function (event) {
            var button = event.target.closest("button[data-order]");
            if (!button) {
                return;
            }
            state.provinceOrder = button.dataset.order;
            setActive(els.provinceOrderTabs, button);
            renderProvinceRanking();
        });

        els.cityOrderTabs.addEventListener("click", function (event) {
            var button = event.target.closest("button[data-order]");
            if (!button) {
                return;
            }
            state.cityOrder = button.dataset.order;
            setActive(els.cityOrderTabs, button);
            loadCities().catch(reportError);
        });

        els.trendTabs.addEventListener("click", function (event) {
            var button = event.target.closest("button[data-metric]");
            if (!button) {
                return;
            }
            state.trendMetric = button.dataset.metric;
            setActive(els.trendTabs, button);
            renderTrend();
        });

        els.provinceRanking.addEventListener("click", function (event) {
            var row = event.target.closest("[data-province]");
            if (row) {
                selectProvince(row.dataset.province);
            }
        });

        els.cityTableBody.addEventListener("click", function (event) {
            var row = event.target.closest("tr[data-city]");
            if (row) {
                loadCityDetail(row.dataset.city);
            }
        });

        els.resetProvince.addEventListener("click", function () {
            selectProvince(null);
        });

        els.clearProvince.addEventListener("click", function () {
            selectProvince(null);
        });

        els.citySearch.addEventListener("input", function () {
            clearTimeout(searchTimer);
            searchTimer = setTimeout(function () {
                state.searchQuery = els.citySearch.value.trim();
                loadCities().catch(reportError);
            }, 320);
        });

        els.citySearch.addEventListener("keydown", function (event) {
            if (event.key !== "Enter") {
                return;
            }
            event.preventDefault();
            if (state.cities && state.cities.items.length) {
                loadCityDetail(state.cities.items[0].name);
            }
        });

        window.addEventListener("resize", function () {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(resizeCharts, 160);
        });
    }

    // ---------- data ----------
    function apiUrl(path, params) {
        var query = new URLSearchParams();
        Object.keys(params || {}).forEach(function (key) {
            var value = params[key];
            if (value !== null && value !== undefined && value !== "" && value !== false) {
                query.set(key, value);
            }
        });
        var suffix = query.toString();
        return API + path + (suffix ? "?" + suffix : "");
    }

    async function fetchJSON(url) {
        var response = await fetch(url, {cache: "no-store"});
        var payload;
        try {
            payload = await response.json();
        } catch (error) {
            throw new Error("服务端返回了非 JSON 内容（HTTP " + response.status + "）");
        }
        if (!response.ok || payload.code !== 0) {
            throw new Error(payload.message || ("请求失败（HTTP " + response.status + "）"));
        }
        return payload.data;
    }

    async function loadAll(force) {
        var serial = ++state.loadSerial;
        showLoading("正在连接 air_quality…");
        setRefreshBusy(true);

        try {
            if (!state.meta || force) {
                var previousYear = state.year;
                var meta = await fetchJSON(apiUrl("/meta", {force: force ? 1 : 0}));
                if (serial !== state.loadSerial) {
                    return;
                }
                state.meta = meta;
                state.year = (previousYear && meta.years.indexOf(previousYear) >= 0)
                    ? previousYear : meta.default_year;
                populateYearSelect();
                populateCityOptions(meta.city_names || []);
                updateFooterMeta(meta);
            }

            var year = state.year;
            updateLoading("正在聚合 " + year + " 年数据（首次约 3–5 秒）…");

            var results = await Promise.all([
                fetchJSON(apiUrl("/overview", {year: year, force: force ? 1 : 0})),
                fetchJSON(apiUrl("/trend", {year: year, force: force ? 1 : 0})),
                fetchJSON(apiUrl("/provinces", {year: year, force: force ? 1 : 0})),
                fetchJSON(apiUrl("/snapshot", {year: year, force: force ? 1 : 0}))
            ]);
            if (serial !== state.loadSerial) {
                return;
            }

            state.overview = results[0];
            state.trend = results[1];
            state.provinces = results[2];
            state.snapshot = results[3];

            renderKpi();
            renderMap();
            renderProvinceRanking();
            renderDistribution();
            renderTrend();
            applyProvinceUi();

            updateLoading("正在加载城市榜单…");
            try {
                await loadCities(force);
                if (state.selectedCity) {
                    await loadCityDetail(state.selectedCity, force);
                } else if (state.cities && state.cities.items.length) {
                    await loadCityDetail(state.cities.items[0].name, force);
                }
            } catch (error) {
                reportError(error);
            }
        } catch (error) {
            reportError(error);
        } finally {
            if (serial === state.loadSerial) {
                hideLoading();
                setRefreshBusy(false);
            }
        }
    }

    async function loadCities(force) {
        if (!state.year) {
            return;
        }
        var serial = ++state.citySerial;
        var data = await fetchJSON(apiUrl("/cities", {
            year: state.year,
            province: state.selectedProvince,
            order: state.cityOrder,
            limit: 10,
            q: state.searchQuery,
            force: force ? 1 : 0
        }));
        if (serial !== state.citySerial) {
            return;
        }
        state.cities = data;
        renderCityTable();
    }

    async function loadCityDetail(name, force) {
        if (!state.year || !name) {
            return;
        }
        var serial = ++state.detailSerial;
        try {
            var data = await fetchJSON(apiUrl("/city/" + encodeURIComponent(name), {
                year: state.year,
                force: force ? 1 : 0
            }));
            if (serial !== state.detailSerial) {
                return;
            }
            state.cityDetail = data;
            state.selectedCity = data.name;
            renderCityPanel(data);
            markSelectedCityRow();
        } catch (error) {
            reportError(error);
        }
    }

    // ---------- rendering: kpi ----------
    function renderKpi() {
        var overview = state.overview;
        var meta = state.meta;
        if (!overview || !meta) {
            return;
        }

        setText(els.kpiAqi, formatInteger(overview.avg_aqi));
        var grade = overview.grade || {};
        setText(els.kpiAqiGrade, grade.label || "--");
        paintBadge(els.kpiAqiGrade, grade.color);

        var yoy = overview.yoy;
        if (yoy === null || yoy === undefined) {
            setText(els.kpiAqiFoot, "较上年同期暂无对比");
            els.kpiAqiFoot.style.color = "";
        } else {
            var up = yoy > 0;
            setText(els.kpiAqiFoot, "较上年同期 " + (up ? "↑" : "↓") + " " + Math.abs(yoy) + "%");
            els.kpiAqiFoot.style.color = up ? "#ff8a9d" : "#8be27a";
        }

        setText(els.kpiGoodRate, formatPercent(overview.good_rate));
        setText(els.kpiGoodFoot, formatInteger(overview.good_days) + " / "
            + formatInteger(overview.records) + " 条记录 AQI ≤ 100");

        setText(els.kpiCities, formatInteger(overview.cities));
        setText(els.kpiCitiesFoot, formatNumber(overview.records) + " 条有效城市日记录");

        setText(els.kpiLatest, meta.latest_city_date || "--");
        setText(els.kpiLatestFoot, (meta.first_city_date || "--") + " 至 "
            + (meta.latest_city_date || "--"));

        setText(els.kpiDominant, overview.dominant_pollutant || "—");
        var pollutants = overview.pollutants || {};
        setText(els.kpiDominantFoot, "PM2.5 " + formatOne(pollutants.pm2_5)
            + " · PM10 " + formatOne(pollutants.pm10) + " μg/m³");
    }

    function updateFooterMeta(meta) {
        setText(els.footerMeta, "城市记录 " + formatNumber(meta.total_city_records)
            + " 条 · 默认年份 " + meta.default_year);
    }

    // ---------- rendering: map ----------
    function renderMap() {
        if (!state.provinces) {
            return;
        }
        var chart = getChart("chinaMap");
        if (!chart) {
            return;
        }
        var items = state.provinces.items || [];
        var byName = {};
        items.forEach(function (item) {
            byName[item.name] = item;
        });

        var option = {
            backgroundColor: "transparent",
            animationDuration: 700,
            tooltip: {
                trigger: "item",
                backgroundColor: "rgba(5, 15, 29, 0.96)",
                borderColor: "rgba(85, 160, 215, 0.55)",
                borderWidth: 1,
                padding: [10, 12],
                textStyle: {color: "#dff4ff", fontSize: 11},
                formatter: function (params) {
                    var item = byName[params.name];
                    if (!item) {
                        return "<b>" + escapeHtml(params.name) + "</b><br>"
                            + "<span style='color:#7897b2'>暂无有效监测数据</span>";
                    }
                    return "<div style='min-width:176px;line-height:1.7'>"
                        + "<div style='font-size:14px;font-weight:600;margin-bottom:4px'>"
                        + escapeHtml(item.name) + "</div>"
                        + "<div style='display:flex;justify-content:space-between;gap:18px'>"
                        + "<span style='color:#7f9bb8'>年均 AQI</span><b style='color:"
                        + item.color + "'>" + formatInteger(item.aqi) + "</b></div>"
                        + "<div style='display:flex;justify-content:space-between;gap:18px'>"
                        + "<span style='color:#7f9bb8'>年均等级</span><b>" + item.level + "</b></div>"
                        + "<div style='display:flex;justify-content:space-between;gap:18px'>"
                        + "<span style='color:#7f9bb8'>年均排名</span><b>" + item.rank + " / "
                        + items.length + "</b></div>"
                        + "<div style='display:flex;justify-content:space-between;gap:18px'>"
                        + "<span style='color:#7f9bb8'>年均 PM2.5</span><b>"
                        + formatOne(item.pm2_5) + "</b></div>"
                        + "<div style='display:flex;justify-content:space-between;gap:18px'>"
                        + "<span style='color:#7f9bb8'>年均 PM10</span><b>"
                        + formatOne(item.pm10) + "</b></div>"
                        + "<div style='display:flex;justify-content:space-between;gap:18px'>"
                        + "<span style='color:#7f9bb8'>年均 O3</span><b>"
                        + formatOne(item.o3) + "</b></div>"
                        + "</div>";
                }
            },
            visualMap: {
                type: "piecewise",
                orient: "horizontal",
                left: 10,
                bottom: 8,
                itemWidth: 13,
                itemHeight: 9,
                itemGap: 5,
                showLabel: true,
                textStyle: {color: "#7897b2", fontSize: 9},
                pieces: [
                    {gt: 0, lte: 50, label: "优 0-50", color: "#00E400"},
                    {gt: 50, lte: 100, label: "良 51-100", color: "#FFFF00"},
                    {gt: 100, lte: 150, label: "轻度 101-150", color: "#FF7E00"},
                    {gt: 150, lte: 200, label: "中度 151-200", color: "#FF0000"},
                    {gt: 200, lte: 300, label: "重度 201-300", color: "#99004C"},
                    {gt: 300, lte: 500, label: "严重 >300", color: "#7E0023"}
                ],
                outOfRange: {color: "#1a2b44"}
            },
            series: [{
                name: "年均 AQI",
                type: "map",
                map: "china",
                roam: true,
                zoom: 1.16,
                center: [104.5, 36.2],
                scaleLimit: {min: 0.9, max: 4},
                selectedMode: "single",
                label: {show: false},
                itemStyle: {
                    areaColor: "#10233c",
                    borderColor: "rgba(78, 142, 194, 0.72)",
                    borderWidth: 0.8
                },
                emphasis: {
                    label: {show: true, color: "#ffffff", fontSize: 11},
                    itemStyle: {areaColor: "#2d7fb8", borderColor: "#9fe9ff"}
                },
                select: {
                    label: {show: true, color: "#06111f", fontSize: 11, fontWeight: 600},
                    itemStyle: {areaColor: "#ffd166", borderColor: "#fff1bf", borderWidth: 1.4}
                },
                data: items.map(function (item) {
                    return {name: item.name, value: item.aqi};
                })
            }]
        };

        chart.setOption(option, true);
        if (state.selectedProvince) {
            chart.dispatchAction({
                type: "select",
                seriesIndex: 0,
                name: state.selectedProvince
            });
        }
        chart.off("click");
        chart.on("click", function (params) {
            if (params && params.name) {
                selectProvince(params.name);
            }
        });

        if (state.snapshot && state.snapshot.date) {
            setText(els.mapHint, (state.selectedProvince
                ? "已筛选 " + state.selectedProvince + " · 点击其他省份切换"
                : "点击省份筛选城市 · 悬停查看明细")
                + " · 最新一日 " + state.snapshot.date);
        }
    }

    // ---------- rendering: trend ----------
    function renderTrend() {
        if (!state.trend) {
            return;
        }
        var chart = getChart("trendChart");
        if (!chart) {
            return;
        }
        var metric = state.trendMetric;
        var isAqi = metric === "aqi";
        var names = {aqi: "AQI", pm2_5: "PM2.5", pm10: "PM10", o3: "O3"};
        var units = {aqi: "", pm2_5: " μg/m³", pm10: " μg/m³", o3: " μg/m³"};
        var current = isAqi ? state.trend.aqi : (state.trend.pollutants || {})[metric];
        var previous = state.trend.prev_aqi;
        var label = names[metric] || metric;

        var series = [{
            name: state.year + " " + label,
            type: "line",
            smooth: true,
            symbol: "circle",
            symbolSize: 5,
            showSymbol: false,
            connectNulls: true,
            lineStyle: {width: 2.6, color: "#35e0ff", shadowBlur: 10, shadowColor: "rgba(53,224,255,.32)"},
            itemStyle: {color: "#35e0ff"},
            areaStyle: {
                color: {
                    type: "linear", x: 0, y: 0, x2: 0, y2: 1,
                    colorStops: [
                        {offset: 0, color: "rgba(53,224,255,.28)"},
                        {offset: 1, color: "rgba(53,224,255,0)"}
                    ]
                }
            },
            data: current
        }];

        if (isAqi) {
            series.push({
                name: (state.year - 1) + " AQI",
                type: "line",
                smooth: true,
                symbol: "circle",
                symbolSize: 4,
                showSymbol: false,
                connectNulls: true,
                lineStyle: {width: 1.6, type: "dashed", color: "rgba(255,209,102,.85)"},
                itemStyle: {color: "#ffd166"},
                data: previous
            });
            series[0].markLine = {
                silent: true,
                symbol: "none",
                lineStyle: {color: "rgba(255,255,255,.14)", type: "dashed", width: 1},
                label: {color: "#6f92ad", fontSize: 9, formatter: "{b}"},
                data: [{yAxis: 50, name: "优"}, {yAxis: 100, name: "良"}, {yAxis: 150, name: "轻度"}]
            };
        }

        chart.setOption({
            backgroundColor: "transparent",
            animationDuration: 650,
            color: ["#35e0ff", "#ffd166"],
            tooltip: {
                trigger: "axis",
                backgroundColor: "rgba(5, 15, 29, 0.96)",
                borderColor: "rgba(85, 160, 215, 0.55)",
                textStyle: {color: "#dff4ff", fontSize: 11},
                formatter: function (params) {
                    var rows = params.map(function (item) {
                        var value = item.value === null || item.value === undefined
                            ? "--" : item.value;
                        return item.marker + " " + item.seriesName + "：<b>" + value
                            + units[metric] + "</b>";
                    });
                    return "<div style='line-height:1.8'>" + params[0].axisValue
                        + "<br>" + rows.join("<br>") + "</div>";
                }
            },
            legend: {
                right: 4,
                top: 0,
                itemWidth: 14,
                itemHeight: 5,
                textStyle: {color: "#7f9bb8", fontSize: 10}
            },
            grid: {left: 42, right: 18, top: 34, bottom: 28, containLabel: false},
            xAxis: {
                type: "category",
                boundaryGap: false,
                data: state.trend.months,
                axisTick: {show: false},
                axisLine: {lineStyle: {color: "rgba(90,140,180,.24)"}},
                axisLabel: {color: "#7295b2", fontSize: 10, interval: 1}
            },
            yAxis: {
                type: "value",
                min: 0,
                name: label + units[metric],
                nameTextStyle: {color: "#6f92ad", fontSize: 10, padding: [0, 0, 4, 0]},
                axisTick: {show: false},
                axisLine: {show: false},
                axisLabel: {color: "#7295b2", fontSize: 10},
                splitLine: {lineStyle: {color: "rgba(90,140,180,.12)", type: "dashed"}}
            },
            series: series
        }, true);
    }

    // ---------- rendering: province ranking ----------
    function renderProvinceRanking() {
        if (!state.provinces) {
            return;
        }
        var items = (state.provinces.items || []).slice();
        var descending = state.provinceOrder === "worst";
        items.sort(function (a, b) {
            return descending ? b.aqi - a.aqi : a.aqi - b.aqi;
        });
        var max = Math.max.apply(null, items.map(function (item) {
            return item.aqi || 0;
        }));
        max = Math.max(max, 1);

        els.provinceRanking.innerHTML = items.map(function (item, index) {
            var active = state.selectedProvince === item.name ? " active" : "";
            var width = Math.max(3, Math.min(100, (item.aqi / max) * 100));
            return "<button type='button' class='rank-row" + active
                + "' data-province='" + escapeAttr(item.name) + "'"
                + " title='" + escapeAttr(item.name + " 年均 AQI " + formatInteger(item.aqi)
                    + " · " + item.level) + "'>"
                + "<span class='rank-index'>" + (index + 1) + "</span>"
                + "<span class='rank-name'>" + escapeHtml(item.name) + "</span>"
                + "<span class='rank-bar'><i style='width:" + width.toFixed(1)
                + "%;background:" + safeColor(item.color) + "'></i></span>"
                + "<span class='rank-value' style='color:" + safeColor(item.color)
                + "'>" + formatInteger(item.aqi) + "</span>"
                + "</button>";
        }).join("");
    }

    // ---------- rendering: distribution ----------
    function renderDistribution() {
        if (!state.overview) {
            return;
        }
        var chart = getChart("distributionChart");
        if (!chart) {
            return;
        }
        var data = (state.overview.distribution || []).filter(function (item) {
            return item.value > 0;
        });
        var total = state.overview.records || 0;

        chart.setOption({
            backgroundColor: "transparent",
            animationDuration: 700,
            color: data.map(function (item) {
                return item.color;
            }),
            tooltip: {
                trigger: "item",
                backgroundColor: "rgba(5, 15, 29, 0.96)",
                borderColor: "rgba(85, 160, 215, 0.55)",
                textStyle: {color: "#dff4ff", fontSize: 11},
                formatter: function (params) {
                    return params.marker + params.name + "：<b>"
                        + formatNumber(params.value) + "</b> 条（"
                        + params.percent.toFixed(1) + "%）";
                }
            },
            title: {
                text: formatNumber(total),
                subtext: "条城市日记录",
                left: "center",
                top: "34%",
                textAlign: "center",
                textStyle: {
                    color: "#eefaff", fontSize: 23, fontWeight: 500,
                    fontFamily: "AqiDigits, Segoe UI, sans-serif"
                },
                subtextStyle: {color: "#6f92ad", fontSize: 10}
            },
            legend: {
                bottom: 0,
                left: "center",
                itemWidth: 8,
                itemHeight: 8,
                itemGap: 8,
                textStyle: {color: "#7f9bb8", fontSize: 9}
            },
            series: [{
                name: "AQI 等级",
                type: "pie",
                radius: ["48%", "67%"],
                center: ["50%", "45%"],
                avoidLabelOverlap: true,
                itemStyle: {
                    borderColor: "#0a1526",
                    borderWidth: 2,
                    borderRadius: 3
                },
                label: {show: false},
                labelLine: {show: false},
                emphasis: {
                    scale: true,
                    scaleSize: 6,
                    label: {show: false}
                },
                data: data.map(function (item) {
                    return {name: item.name, value: item.value};
                })
            }]
        }, true);
    }

    // ---------- rendering: city table ----------
    function renderCityTable() {
        var data = state.cities;
        if (!data) {
            return;
        }
        var province = state.selectedProvince;
        setText(els.cityTableTitle, province
            ? province + "城市年均空气质量榜"
            : "全国城市年均空气质量榜");
        setText(els.cityTableMeta, state.year + " 年 · 共 " + data.total
            + " 个城市 · 全国年均 " + formatInteger(data.national_avg)
            + (state.searchQuery ? " · 搜索“" + state.searchQuery + "”" : ""));

        var items = data.items || [];
        if (!items.length) {
            els.cityTableBody.innerHTML = "<tr><td colspan='9' class='cell-muted'"
                + " style='text-align:center;padding:26px'>没有匹配的城市</td></tr>";
            return;
        }

        els.cityTableBody.innerHTML = items.map(function (item) {
            var selected = state.selectedCity === item.name ? " class='selected'" : "";
            var color = safeColor(item.color);
            return "<tr" + selected + " data-city='" + escapeAttr(item.name) + "'>"
                + "<td class='cell-rank'>" + item.rank + "</td>"
                + "<td class='cell-city'>" + escapeHtml(item.name) + "</td>"
                + "<td class='cell-muted'>" + escapeHtml(item.province || "--") + "</td>"
                + "<td class='cell-aqi' style='color:" + color + "'>"
                + formatInteger(item.aqi) + "</td>"
                + "<td><span class='level-pill' style='background:" + color
                + ";color:" + textColorFor(color) + "'>" + escapeHtml(item.level)
                + "</span></td>"
                + "<td class='cell-num'>" + formatOne(item.pm2_5) + "</td>"
                + "<td class='cell-num'>" + formatOne(item.pm10) + "</td>"
                + "<td class='cell-num'>" + formatOne(item.o3) + "</td>"
                + "<td class='cell-muted'>" + item.national_rank + "</td>"
                + "</tr>";
        }).join("");
    }

    function markSelectedCityRow() {
        if (!state.selectedCity) {
            return;
        }
        var rows = els.cityTableBody.querySelectorAll("tr[data-city]");
        Array.prototype.forEach.call(rows, function (row) {
            row.classList.toggle("selected", row.dataset.city === state.selectedCity);
        });
    }

    // ---------- rendering: city panel ----------
    function renderCityPanel(data) {
        if (!data) {
            showCityEmpty();
            return;
        }
        els.cityEmpty.classList.add("hidden");
        els.cityContent.classList.remove("hidden");

        setText(els.cityName, data.name);
        setText(els.cityProvince, data.province || "—");
        setText(els.cityRankChip, "年均排名 第 " + data.national_rank + " / "
            + data.national_total);
        els.cityRankChip.classList.remove("hidden");

        var grade = data.grade || {};
        setText(els.cityGrade, grade.label || "--");
        paintBadge(els.cityGrade, grade.color);

        setText(els.cityScope, data.year + " 年年均值 · " + formatInteger(data.records)
            + " 条城市日记录");
        setText(els.cityDominant, "首要污染物（年均）：" + (data.dominant_pollutant || "—"));

        var diff = data.diff_from_national;
        if (diff === null || diff === undefined) {
            setText(els.cityDiff, "全国年均值暂无");
            els.cityDiff.style.color = "";
        } else if (diff === 0) {
            setText(els.cityDiff, "与全国年均值持平");
            els.cityDiff.style.color = "";
        } else {
            setText(els.cityDiff, (diff > 0 ? "高于" : "低于") + "全国年均值 "
                + Math.abs(diff) + " AQI");
            els.cityDiff.style.color = diff > 0 ? "#ff8a9d" : "#8be27a";
        }

        renderCityMetrics(data);
        renderGauge(data);
        renderRadar(data);
        renderCityTrend(data);
        renderLatestStrip(data);
        setText(els.cityAdvice, (grade.advice || ""));

        requestAnimationFrame(function () {
            ["gaugeChart", "radarChart", "cityTrend"].forEach(function (id) {
                if (charts[id]) {
                    charts[id].resize();
                }
            });
        });
    }

    function renderCityMetrics(data) {
        var metrics = [
            ["年均 PM2.5", data.pollutants && data.pollutants.pm2_5, "μg/m³", 0],
            ["年均 PM10", data.pollutants && data.pollutants.pm10, "μg/m³", 0],
            ["年均 O3", data.pollutants && data.pollutants.o3, "μg/m³", 0],
            ["年均 NO2", data.pollutants && data.pollutants.no2, "μg/m³", 0],
            ["年均 SO2", data.pollutants && data.pollutants.so2, "μg/m³", 0],
            ["年均 CO", data.pollutants && data.pollutants.co, "mg/m³", 1]
        ];
        els.cityMetrics.innerHTML = metrics.map(function (metric) {
            var value = metric[1];
            var display = value === null || value === undefined
                ? "--" : Number(value).toFixed(metric[3]);
            return "<div class='metric-cell'><span>" + metric[0]
                + "</span><strong>" + display + "<small>" + metric[2]
                + "</small></strong></div>";
        }).join("");
    }

    function renderGauge(data) {
        var chart = getChart("gaugeChart");
        if (!chart) {
            return;
        }
        var aqi = Number(data.aqi);
        var value = Number.isFinite(aqi) ? Math.max(0, Math.min(500, aqi)) : 0;
        var color = safeColor((data.grade || {}).color || "#8a94a6");
        chart.setOption({
            backgroundColor: "transparent",
            animationDuration: 700,
            series: [{
                type: "gauge",
                startAngle: 210,
                endAngle: -30,
                min: 0,
                max: 500,
                splitNumber: 5,
                radius: "96%",
                center: ["50%", "58%"],
                progress: {
                    show: true,
                    width: 10,
                    roundCap: true,
                    itemStyle: {color: color}
                },
                axisLine: {
                    lineStyle: {
                        width: 10,
                        color: [
                            [0.1, "#00E400"], [0.2, "#FFFF00"], [0.3, "#FF7E00"],
                            [0.4, "#FF0000"], [0.6, "#99004C"], [1, "#7E0023"]
                        ]
                    }
                },
                pointer: {
                    show: true,
                    length: "54%",
                    width: 4,
                    itemStyle: {color: "#e8f8ff"}
                },
                anchor: {
                    show: true,
                    size: 8,
                    itemStyle: {color: "#e8f8ff", borderColor: "#0a1526", borderWidth: 2}
                },
                axisTick: {show: false},
                splitLine: {show: false},
                axisLabel: {show: false},
                title: {
                    show: true,
                    offsetCenter: [0, "72%"],
                    color: "#6f92ad",
                    fontSize: 10
                },
                detail: {
                    valueAnimation: true,
                    offsetCenter: [0, "38%"],
                    formatter: function (value) {
                        return Number.isFinite(aqi) ? String(Math.round(aqi)) : "--";
                    },
                    color: "#f2fbff",
                    fontSize: 30,
                    fontFamily: "AqiDigits, Segoe UI, sans-serif"
                },
                data: [{value: value, name: "年均 AQI"}]
            }]
        }, true);
    }

    function renderRadar(data) {
        var chart = getChart("radarChart");
        if (!chart) {
            return;
        }
        var iaqi = data.iaqi || [];
        if (!iaqi.length) {
            chart.clear();
            return;
        }
        var maxValue = Math.max.apply(null, iaqi.map(function (item) {
            return Number(item.value) || 0;
        }));
        var max = Math.max(100, Math.ceil(maxValue / 50) * 50);
        chart.setOption({
            backgroundColor: "transparent",
            animationDuration: 700,
            color: ["#35e0ff"],
            tooltip: {
                trigger: "item",
                backgroundColor: "rgba(5, 15, 29, 0.96)",
                borderColor: "rgba(85, 160, 215, 0.55)",
                textStyle: {color: "#dff4ff", fontSize: 11}
            },
            radar: {
                center: ["50%", "52%"],
                radius: "64%",
                splitNumber: 4,
                indicator: iaqi.map(function (item) {
                    return {name: item.name, max: max};
                }),
                axisName: {color: "#a9cee5", fontSize: 10},
                axisLine: {lineStyle: {color: "rgba(90,140,180,.2)"}},
                splitLine: {lineStyle: {color: "rgba(90,140,180,.16)"}},
                splitArea: {
                    areaStyle: {
                        color: ["rgba(53,224,255,.025)", "rgba(53,224,255,.045)"]
                    }
                }
            },
            series: [{
                type: "radar",
                symbol: "circle",
                symbolSize: 5,
                lineStyle: {width: 2, color: "#35e0ff"},
                itemStyle: {color: "#35e0ff"},
                areaStyle: {
                    color: {
                        type: "radial", x: 0.5, y: 0.5, r: 0.5,
                        colorStops: [
                            {offset: 0, color: "rgba(53,224,255,.34)"},
                            {offset: 1, color: "rgba(53,224,255,.04)"}
                        ]
                    }
                },
                data: [{
                    value: iaqi.map(function (item) {
                        return Number(item.value) || 0;
                    }),
                    name: data.name
                }]
            }]
        }, true);
    }

    function renderCityTrend(data) {
        var chart = getChart("cityTrend");
        if (!chart) {
            return;
        }
        var monthly = data.monthly || {};
        chart.setOption({
            backgroundColor: "transparent",
            animationDuration: 600,
            tooltip: {
                trigger: "axis",
                backgroundColor: "rgba(5, 15, 29, 0.96)",
                borderColor: "rgba(85, 160, 215, 0.55)",
                textStyle: {color: "#dff4ff", fontSize: 10},
                formatter: function (params) {
                    var value = params[0].value;
                    return params[0].axisValue + "：<b>"
                        + (value === null ? "--" : value) + "</b>";
                }
            },
            grid: {left: 6, right: 6, top: 10, bottom: 20, containLabel: true},
            xAxis: {
                type: "category",
                boundaryGap: false,
                data: monthly.months || [],
                axisTick: {show: false},
                axisLine: {lineStyle: {color: "rgba(90,140,180,.2)"}},
                axisLabel: {color: "#6f92ad", fontSize: 9, interval: 2}
            },
            yAxis: {
                type: "value",
                min: 0,
                show: false
            },
            series: [{
                name: "AQI",
                type: "line",
                smooth: true,
                showSymbol: false,
                connectNulls: true,
                lineStyle: {width: 2, color: "#9ef01a"},
                itemStyle: {color: "#9ef01a"},
                areaStyle: {
                    color: {
                        type: "linear", x: 0, y: 0, x2: 0, y2: 1,
                        colorStops: [
                            {offset: 0, color: "rgba(158,240,26,.22)"},
                            {offset: 1, color: "rgba(158,240,26,0)"}
                        ]
                    }
                },
                data: monthly.aqi || []
            }]
        }, true);
    }

    function renderLatestStrip(data) {
        var latest = data.latest || {};
        var grade = latest.grade || {};
        var color = safeColor(grade.color || "#8a94a6");
        els.cityLatest.innerHTML = "<span>最新监测 <strong>"
            + escapeHtml(latest.date || "--") + "</strong></span>"
            + "<span>AQI <strong style='color:" + color + "'>"
            + (latest.aqi === null || latest.aqi === undefined
                ? "--" : formatInteger(latest.aqi)) + "</strong></span>"
            + "<span>首要 <strong>"
            + escapeHtml(latest.primary_pollutant || "—") + "</strong></span>";
    }

    function showCityEmpty() {
        els.cityContent.classList.add("hidden");
        els.cityEmpty.classList.remove("hidden");
        els.cityRankChip.classList.add("hidden");
        setText(els.cityScope, "从榜单或地图选择城市");
    }

    // ---------- interactions ----------
    async function selectProvince(name) {
        if (name
            && state.provinces
            && !state.provinces.items.some(function (item) {
                return item.name === name;
            })) {
            showToast(name + " 暂无有效监测数据");
            return;
        }
        var next = name && state.selectedProvince !== name ? name : null;
        state.selectedProvince = next;
        state.selectedCity = null;
        state.searchQuery = "";
        els.citySearch.value = "";
        state.cityOrder = "desc";
        setActive(els.cityOrderTabs, els.cityOrderTabs.querySelector("[data-order='desc']"));
        applyProvinceUi();
        renderProvinceRanking();
        renderMap();
        showCityEmpty();

        try {
            await loadCities();
            if (state.cities && state.cities.items.length) {
                await loadCityDetail(state.cities.items[0].name);
            }
        } catch (error) {
            reportError(error);
        }
    }

    function applyProvinceUi() {
        var selected = state.selectedProvince;
        els.resetProvince.classList.toggle("hidden", !selected);
        els.clearProvince.classList.toggle("hidden", !selected);
        if (!state.snapshot) {
            setText(els.mapHint, selected
                ? "已筛选 " + selected + " · 点击其他省份切换"
                : "点击省份筛选城市 · 悬停查看明细");
        } else {
            setText(els.mapHint, (selected
                ? "已筛选 " + selected + " · 点击其他省份切换"
                : "点击省份筛选城市 · 悬停查看明细")
                + " · 最新一日 " + state.snapshot.date);
        }
    }

    function populateYearSelect() {
        if (!state.meta) {
            return;
        }
        els.yearSelect.innerHTML = state.meta.years.map(function (year) {
            return "<option value='" + year + "'"
                + (year === state.year ? " selected" : "") + ">"
                + year + " 年</option>";
        }).join("");
    }

    function populateCityOptions(names) {
        var unique = Array.from(new Set(names || []));
        els.cityOptions.innerHTML = unique.map(function (name) {
            return "<option value='" + escapeAttr(name) + "'></option>";
        }).join("");
    }

    // ---------- utils ----------
    function getChart(id) {
        var dom = document.getElementById(id);
        if (!dom) {
            return null;
        }
        if (!charts[id]) {
            charts[id] = echarts.getInstanceByDom(dom) || echarts.init(dom);
        }
        return charts[id];
    }

    function resizeCharts() {
        Object.keys(charts).forEach(function (key) {
            if (charts[key]) {
                charts[key].resize();
            }
        });
    }

    function setActive(container, button) {
        if (!container || !button) {
            return;
        }
        container.querySelectorAll("button").forEach(function (item) {
            item.classList.toggle("active", item === button);
        });
    }

    function paintBadge(element, color) {
        if (!element) {
            return;
        }
        var safe = safeColor(color || "#8a94a6");
        element.style.background = safe;
        element.style.color = textColorFor(safe);
        element.style.boxShadow = "0 0 16px " + hexToRgba(safe, 0.18);
    }

    function safeColor(color) {
        return /^#[0-9a-fA-F]{3,8}$/.test(String(color || ""))
            ? color : "#8a94a6";
    }

    function textColorFor(color) {
        var hex = String(color || "").replace("#", "");
        if (hex.length === 3) {
            hex = hex.split("").map(function (item) {
                return item + item;
            }).join("");
        }
        if (hex.length !== 6) {
            return "#f8fdff";
        }
        var r = parseInt(hex.slice(0, 2), 16);
        var g = parseInt(hex.slice(2, 4), 16);
        var b = parseInt(hex.slice(4, 6), 16);
        var lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
        return lum > 0.62 ? "#06111f" : "#f8fdff";
    }

    function hexToRgba(hex, alpha) {
        var value = String(hex || "").replace("#", "");
        if (value.length === 3) {
            value = value.split("").map(function (item) {
                return item + item;
            }).join("");
        }
        if (value.length !== 6) {
            return "rgba(138,148,166," + alpha + ")";
        }
        var r = parseInt(value.slice(0, 2), 16);
        var g = parseInt(value.slice(2, 4), 16);
        var b = parseInt(value.slice(4, 6), 16);
        return "rgba(" + r + "," + g + "," + b + "," + alpha + ")";
    }

    function setText(element, value) {
        if (element) {
            element.textContent = value;
        }
    }

    function formatInteger(value) {
        var number = Number(value);
        return Number.isFinite(number) ? String(Math.round(number)) : "--";
    }

    function formatOne(value) {
        var number = Number(value);
        return Number.isFinite(number) ? number.toFixed(1) : "--";
    }

    function formatPercent(value) {
        var number = Number(value);
        return Number.isFinite(number) ? number.toFixed(1) + "%" : "--";
    }

    function formatNumber(value) {
        var number = Number(value);
        if (!Number.isFinite(number)) {
            return "--";
        }
        if (Math.abs(number) >= 10000) {
            return (number / 10000).toFixed(1) + " 万";
        }
        return number.toLocaleString("zh-CN", {maximumFractionDigits: 0});
    }

    function escapeHtml(value) {
        return String(value === null || value === undefined ? "" : value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function escapeAttr(value) {
        return escapeHtml(value);
    }

    // ---------- loading / toast / clock ----------
    function showLoading(text) {
        if (els.loadingText) {
            els.loadingText.textContent = text;
        }
        if (els.loading) {
            els.loading.classList.remove("is-hidden");
        }
    }

    function updateLoading(text) {
        if (els.loadingText) {
            els.loadingText.textContent = text;
        }
    }

    function hideLoading() {
        if (els.loading) {
            els.loading.classList.add("is-hidden");
        }
    }

    function setRefreshBusy(busy) {
        if (els.refreshBtn) {
            els.refreshBtn.disabled = busy;
            els.refreshBtn.textContent = busy ? "加载中…" : "刷新数据";
        }
    }

    function reportError(error) {
        console.error(error);
        hideLoading();
        setRefreshBusy(false);
        showToast("加载失败：" + (error && error.message ? error.message : error));
    }

    function showToast(message) {
        if (!els.toast) {
            return;
        }
        els.toast.textContent = message;
        els.toast.classList.remove("hidden");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(function () {
            els.toast.classList.add("hidden");
        }, 5200);
    }

    function startClock() {
        function tick() {
            var now = new Date();
            var pad = function (value) {
                return value < 10 ? "0" + value : String(value);
            };
            setText(els.clock,
                now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-"
                + pad(now.getDate()) + " " + pad(now.getHours()) + ":"
                + pad(now.getMinutes()) + ":" + pad(now.getSeconds())
                + " 星期" + WEEKDAYS[now.getDay()]);
        }
        tick();
        setInterval(tick, 1000);
    }

    window.__aqiDashboard = {
        state: state,
        reload: function () {
            return loadAll(true);
        }
    };
})();
