/* 污染物加权统计（报告 5.3.4）· 数据源 /api/dashboard/pollutant_summary
   默认「图表视图」：KPI + 逐年指数柱状图 + 二级限值比条形图；
   可切到「明细表视图」查看四年总体 + 逐年的精确数值。 */
(function () {
    "use strict";

    var API = "/api/dashboard/pollutant_summary";
    var charts = {};
    var YEAR_COLORS = [
        ["#4facfe", "#2b6cff"],
        ["#00e5b0", "#009e7a"],
        ["#ffd166", "#f5a623"],
        ["#ff8f8f", "#ff5f6d"]
    ];

    function esc(s) {
        return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
            return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
        });
    }

    function fmt(v) {
        return v == null ? "--" : Number(v).toFixed(2);
    }

    function fail(msg) {
        var body = document.getElementById("pollutantBody");
        if (body) {
            body.innerHTML = '<tr><td colspan="8" class="tbl-err">' + esc(msg) + "</td></tr>";
        }
        var foot = document.getElementById("pollutantFoot");
        if (foot) foot.innerHTML = '<span style="color:#ff8f8f">' + esc(msg) + "</span>";
        switchView("table");
    }

    function grad(c1, c2, horizontal) {
        return new echarts.graphic.LinearGradient(
            0, 0, horizontal ? 1 : 0, horizontal ? 0 : 1,
            [{ offset: 0, color: c1 }, { offset: 1, color: c2 }]
        );
    }

    function resizeCharts() {
        Object.keys(charts).forEach(function (k) {
            if (charts[k]) charts[k].resize();
        });
    }

    function switchView(view) {
        var c = document.getElementById("viewChart");
        var t = document.getElementById("viewTable");
        if (c) c.style.display = view === "chart" ? "flex" : "none";
        if (t) t.style.display = view === "table" ? "flex" : "none";
        var btns = document.querySelectorAll(".vs-btn");
        Array.prototype.forEach.call(btns, function (b) {
            b.classList.toggle("active", b.getAttribute("data-view") === view);
        });
        if (view === "chart") setTimeout(resizeCharts, 40);
    }

    /* 兼容旧的模板缓存：若页面里没有图表容器，就按当前结构补建一套，
       这样无需重启 Flask 服务也能显示图表视图。 */
    function ensureChartView() {
        if (document.getElementById("viewChart")) return true;
        var panel = document.querySelector(".mainbox .anal .stat-panel");
        if (!panel) return false;
        var h3 = panel.querySelector("h3");
        var tb = panel.querySelector(".tb");
        var foot = panel.querySelector(".stat-foot");

        var head = document.createElement("div");
        head.className = "stat-head";
        if (h3) { panel.removeChild(h3); head.appendChild(h3); }
        var sw = document.createElement("div");
        sw.className = "view-switch";
        sw.innerHTML = '<button type="button" class="vs-btn active" data-view="chart">图表</button>' +
                       '<button type="button" class="vs-btn" data-view="table">明细表</button>';
        head.appendChild(sw);

        var viewChart = document.createElement("div");
        viewChart.className = "stat-view";
        viewChart.id = "viewChart";
        viewChart.innerHTML =
            '<div class="kpi-row" id="pollutantKpi"></div>' +
            '<div class="chart-row main"><div class="chart-title">逐年相对四年总体' +
            '<small>指数：四年总体 = 100，悬浮查看真实值</small></div>' +
            '<div class="chart" id="pollutantChart"></div></div>' +
            '<div class="chart-row sub"><div class="chart-title">与二级日均限值比' +
            '<small>报告 5.3.4 · 仅 4 项有口径 · 相对比较，非超标倍数</small></div>' +
            '<div class="chart" id="limitChart"></div></div>';

        var viewTable = document.createElement("div");
        viewTable.className = "stat-view";
        viewTable.id = "viewTable";
        viewTable.style.display = "none";
        if (tb) { panel.removeChild(tb); viewTable.appendChild(tb); }

        panel.insertBefore(head, foot || null);
        panel.insertBefore(viewChart, foot || null);
        panel.insertBefore(viewTable, foot || null);
        return true;
    }

    function bindSwitch() {
        var btns = document.querySelectorAll(".vs-btn");
        Array.prototype.forEach.call(btns, function (b) {
            b.addEventListener("click", function () {
                switchView(b.getAttribute("data-view"));
            });
        });
    }

    // ---- KPI 卡片 ----
    function renderKpi(table, meta) {
        var aqi = table[0] || { values: [] };
        var o3 = null;
        table.forEach(function (r) { if (r.indicator === "O3_8h") o3 = r; });
        var items = [
            { num: fmt(aqi.values[0]), label: "四年总体 AQI" },
            { num: fmt(o3 && o3.values[0]), label: "O₃ 四年均值 μg/m³", warn: true },
            { num: meta.city_count || "--", label: "参与统计城市" },
            { num: (meta.imputed_rate_percent != null ? meta.imputed_rate_percent + "%" : "--"), label: "插补率" }
        ];
        var box = document.getElementById("pollutantKpi");
        if (!box) return;
        box.innerHTML = items.map(function (it) {
            return '<div class="kpi-item"><div class="k-num' + (it.warn ? " warn" : "") + '">' +
                   esc(it.num) + '</div><div class="k-label">' + esc(it.label) + "</div></div>";
        }).join("");
    }

    // ---- 主图：逐年相对四年总体（指数 100） ----
    function renderMain(table, scopes) {
        var el = document.getElementById("pollutantChart");
        if (!el) return;
        var years = scopes.slice(1);
        var pct = table.map(function (row) {
            var base = row.values[0];
            return years.map(function (_, j) {
                return base ? +(row.values[j + 1] / base * 100).toFixed(1) : 0;
            });
        });
        var all = [];
        pct.forEach(function (a) { a.forEach(function (v) { all.push(v); }); });
        var lo = Math.min(95, Math.floor(Math.min.apply(null, all) - 3));
        var hi = Math.max(105, Math.ceil(Math.max.apply(null, all) + 3));

        if (!charts.main) charts.main = echarts.init(el);
        charts.main.setOption({
            backgroundColor: "transparent", animation: false,
            tooltip: {
                trigger: "axis",
                axisPointer: { type: "shadow" },
                backgroundColor: "rgba(9, 20, 46, .94)",
                borderColor: "rgba(14, 253, 255, .35)",
                textStyle: { color: "#e6f0ff", fontSize: 13 },
                formatter: function (ps) {
                    if (!ps || !ps.length) return "";
                    var row = table[ps[0].dataIndex];
                    var html = '<div style="font-weight:700;margin-bottom:4px">' +
                               esc(row.label) + ' <span style="color:#7fa8d8;font-weight:400">' +
                               esc(row.unit) + "</span></div>";
                    html += '<div>四年总体：<b>' + fmt(row.values[0]) + "</b></div>";
                    ps.forEach(function (p) {
                        var yi = years.indexOf(p.seriesName);
                        var real = yi >= 0 ? row.values[yi + 1] : null;
                        html += "<div>" + p.marker + " " + esc(p.seriesName) + "：<b>" +
                                fmt(real) + '</b> <span style="color:#7fa8d8">(' +
                                p.value + "%)</span></div>";
                    });
                    return html;
                }
            },
            legend: {
                data: years, top: 0, right: 8, itemWidth: 14, itemHeight: 9,
                textStyle: { color: "#b9cde8", fontSize: 12 }
            },
            grid: { left: 48, right: 16, top: 30, bottom: 26 },
            xAxis: {
                type: "category",
                data: table.map(function (r) { return r.label; }),
                axisLabel: { color: "#dbe8f8", fontSize: 13, interval: 0 },
                axisLine: { lineStyle: { color: "rgba(101,164,235,.4)" } },
                axisTick: { show: false }
            },
            yAxis: {
                type: "value", min: lo, max: hi,
                axisLabel: { color: "#9db8dc", formatter: "{value}%" },
                splitLine: { lineStyle: { color: "rgba(101,164,235,.12)", type: "dashed" } }
            },
            series: years.map(function (y, j) {
                return {
                    name: y, type: "bar", barMaxWidth: 17, barGap: "18%",
                    itemStyle: {
                        borderRadius: [3, 3, 0, 0],
                        color: grad(YEAR_COLORS[j % 4][0], YEAR_COLORS[j % 4][1])
                    },
                    data: pct.map(function (a) { return a[j]; }),
                    markLine: j === 0 ? {
                        silent: true, symbol: "none",
                        lineStyle: { color: "#ffcf6b", type: "dashed", width: 1.5 },
                        label: { show: false },
                        data: [{ yAxis: 100 }]
                    } : undefined
                };
            })
        });
    }

    // ---- 副图：与二级日均限值比（仅报告给出口径的 4 项） ----
    function renderLimit(table) {
        var el = document.getElementById("limitChart");
        if (!el) return;
        var rows = table.filter(function (r) { return r.limit_ratio != null; })
                        .sort(function (a, b) { return b.limit_ratio - a.limit_ratio; });
        if (!charts.limit) charts.limit = echarts.init(el);
        charts.limit.setOption({
            backgroundColor: "transparent", animation: false,
            tooltip: {
                trigger: "item",
                backgroundColor: "rgba(9, 20, 46, .94)",
                borderColor: "rgba(14, 253, 255, .35)",
                textStyle: { color: "#e6f0ff", fontSize: 13 },
                formatter: function (p) {
                    var r = rows.filter(function (x) { return x.label === p.name; })[0];
                    return esc(p.name) + "：占二级日均限值 <b>" + Math.round(p.value * 100) +
                           "%</b><br/>四年总体 " + fmt(r && r.values[0]) + " " + esc(r && r.unit);
                }
            },
            grid: { left: 58, right: 66, top: 6, bottom: 22 },
            xAxis: {
                type: "value", min: 0, max: 0.5, interval: 0.1,
                axisLabel: { color: "#9db8dc", formatter: function (v) { return Math.round(v * 100) + "%"; } },
                splitLine: { lineStyle: { color: "rgba(101,164,235,.12)", type: "dashed" } }
            },
            yAxis: {
                type: "category",
                data: rows.map(function (r) { return r.label; }).reverse(),
                axisLabel: { color: "#dbe8f8", fontSize: 13 },
                axisLine: { lineStyle: { color: "rgba(101,164,235,.4)" } },
                axisTick: { show: false }
            },
            series: [{
                type: "bar", barWidth: "46%",
                itemStyle: { borderRadius: [0, 4, 4, 0], color: grad("#0efdff", "#2b6cff", true) },
                data: rows.map(function (r) { return r.limit_ratio; }).reverse(),
                label: {
                    show: true, position: "right", color: "#fff", fontSize: 13, fontWeight: 700,
                    formatter: function (p) { return Math.round(p.value * 100) + "%"; }
                }
            }]
        });
    }

    // ---- 明细表视图（保留原统计表） ----
    function renderTable(scopes, table) {
        var head = ["指标", "单位"].concat(scopes).concat(["与二级限值比"]);
        var h = document.getElementById("pollutantHead");
        if (h) h.innerHTML = head.map(function (x) { return "<th>" + esc(x) + "</th>"; }).join("");
        var body = document.getElementById("pollutantBody");
        if (!body) return;
        body.innerHTML = table.map(function (row) {
            var cells = ['<td class="t-name">' + esc(row.label) + "</td>",
                         '<td class="t-unit">' + esc(row.unit) + "</td>"];
            (row.values || []).forEach(function (v, i) {
                cells.push('<td class="' + (i === 0 ? "t-overall" : "") + '">' + fmt(v) + "</td>");
            });
            cells.push('<td class="t-ratio">' +
                       (row.limit_ratio == null ? "—" : row.limit_ratio.toFixed(2)) + "</td>");
            return "<tr>" + cells.join("") + "</tr>";
        }).join("");
    }

    function renderFoot(meta) {
        var parts = [];
        if (meta.city_count) parts.push("<b>" + meta.city_count + "</b> 城");
        if (meta.city_month_count) {
            parts.push("<b>" + Number(meta.city_month_count).toLocaleString() + "</b> 城市月");
        }
        if (meta.total_records) {
            parts.push("<b>" + Number(meta.total_records).toLocaleString() + "</b> 条小时记录");
        }
        if (meta.imputed_rate_percent != null) {
            parts.push("插补率 <b>" + meta.imputed_rate_percent + "%</b>");
        }
        var foot = document.getElementById("pollutantFoot");
        if (foot) foot.innerHTML = parts.length ? "统计规模：" + parts.join("　·　") : "";
    }

    function renderNotes() {
        var notes = [
            "均值按<b>有效记录数加权</b>：先算城市月均值，再按该月记录数加权，避免缺测城市权重失真。",
            "浓度排序：<b>O₃ 70.46 &gt; PM10 58.67 &gt; PM2.5 30.65</b> &gt; NO₂ 20.69 &gt; SO₂ 8.35（μg/m³），CO 0.62（mg/m³）。",
            "PM2.5 / PM10 / O₃ 与 GB 3095—2012 二级日均限值比约 <b>0.4</b>，处在同一水平，是主要矛盾；SO₂ 仅 0.06。",
            "该比值为<b>浓度的相对比较</b>，长期均值与日均限值时间尺度不同，不能理解为超标倍数。",
            "逐年 AQI：2023 年 57.68 为高点，之后连续两年回落至 53.28；PM2.5 插补比例近年上升，解读趋势时需留意缺测增加。"
        ];
        var box = document.getElementById("pollutantNotes");
        if (box) box.innerHTML = notes.map(function (n) { return "<li>" + n + "</li>"; }).join("");
    }

    function render(d) {
        var scopes = d.scopes || [];
        var table = d.table || [];
        var meta = d.meta || {};
        renderTable(scopes, table);
        renderFoot(meta);
        renderNotes();
        renderKpi(table, meta);
        if (!window.echarts) {
            fail("ECharts 未加载，已切换为明细表视图");
            return;
        }
        renderMain(table, scopes);
        renderLimit(table);
        // flex / rem 布局稳定后按最终容器尺寸重绘
        setTimeout(resizeCharts, 150);
    }

    /* 顶部标题改到右上角导航后，左上角那个悬浮的「数据分析」小标题要去掉。
       服务端若缓存了旧模板（仍带 .small 和旧的切 tab 逻辑），这里做一次兼容修正：
       删掉 .small、重绑两个 tab 的点击（旧的用 class 字符串比较，带 selected 就匹配不上）。 */
    function patchNav() {
        if (!window.jQuery) { return; }
        var $ = window.jQuery;
        $(".small").remove();
        var $menu = $(".manu");
        if (!$menu.length) { return; }
        // 不论模板版本，导航都必须有「数据分析」这一项
        if (!$menu.find(".analyse").length) {
            $menu.find(".predect").before('<a class="analyse">数据分析</a>');
        }
        $menu.find(".analyse, .predect").each(function () {
            var $old = $(this);
            var $new = $old.clone(false);
            $old.replaceWith($new);
            $new.on("click", function (e) {
                // 阻止模板里残留的旧处理器再改一次状态
                e.stopImmediatePropagation();
                var $this = $(this);
                $(".mainbox").children().hide();
                $menu.children().removeClass("selected");
                $this.addClass("selected");
                if ($this.hasClass("predect")) {
                    $(".pred").show();
                } else {
                    $(".anal").show();
                }
                setTimeout(function () { window.dispatchEvent(new Event("resize")); }, 60);
            });
        });
    }

    ensureChartView();
    patchNav();
    bindSwitch();
    window.addEventListener("resize", resizeCharts);

    fetch(API, { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (resp) {
            if (resp.code !== 0 || !resp.data) {
                throw new Error(resp.message || "数据为空");
            }
            render(resp.data);
        })
        .catch(function (e) { fail("加载失败：" + e.message); });
})();
