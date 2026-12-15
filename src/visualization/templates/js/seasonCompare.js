(function () {
    "use strict";

    var API = "/api/dashboard/seasons";
    var SEASON_COLORS = {
        "春季": "#4facfe",
        "夏季": "#00e5b0",
        "秋季": "#ffb64d",
        "冬季": "#ff6b6b"
    };
    var charts = {};

    document.addEventListener("DOMContentLoaded", init);

    function init() {
        startClock();
        document.getElementById("index").addEventListener("click", function () {
            window.location.href = "/chinaMap";
        });
        if (!window.echarts) {
            setErr(["chartFour", "chartYear", "chartPie"],
                   "ECharts 资源加载失败，请检查 /js/echarts.min.js");
            return;
        }
        window.addEventListener("resize", function () {
            Object.keys(charts).forEach(function (k) { charts[k] && charts[k].resize(); });
        });
        load();
    }

    function startClock() {
        var el = document.querySelector(".showTime");
        if (!el) return;
        function tick() {
            var d = new Date();
            var p = function (n) { return n < 10 ? "0" + n : "" + n; };
            el.textContent = d.getFullYear() + "/" + p(d.getMonth() + 1) + "/" +
                             p(d.getDate()) + " " + p(d.getHours()) + ":" +
                             p(d.getMinutes()) + ":" + p(d.getSeconds());
        }
        tick();
        setInterval(tick, 1000);
    }

    function setErr(ids, msg) {
        ids.forEach(function (id) {
            var el = document.getElementById(id);
            if (el) el.innerHTML = '<div class="err">' + msg + "</div>";
        });
    }

    function load() {
        fetch(API, { cache: "no-store" })
            .then(function (r) { return r.json(); })
            .then(function (resp) {
                if (resp.code !== 0 || !resp.data) throw new Error(resp.message || "数据为空");
                render(resp.data);
                // flex 布局稳定后按最终容器尺寸重绘，避免图表被压扁
                setTimeout(function () {
                    Object.keys(charts).forEach(function (k) { charts[k] && charts[k].resize(); });
                }, 120);
            })
            .catch(function (e) {
                var msg = "加载失败：" + e.message;
                setErr(["chartFour", "chartYear", "chartPie"], msg);
                document.getElementById("rankList").innerHTML =
                    '<div class="err">' + msg + "</div>";
            });
    }

    function render(data) {
        var four = data.four_year || [];
        var byYear = data.by_year || [];

        // ---- KPI ----
        setText("kpiBest", data.best_season || "--");
        setText("kpiWorst", data.worst_season || "--");
        setText("kpiGap", data.winter_summer_gap_percent != null
                ? data.winter_summer_gap_percent + "%" : "--");

        // ---- 排名条 ----
        var max = 0;
        four.forEach(function (r) { if (r.avg_aqi > max) max = r.avg_aqi; });
        var rankHtml = (data.ranking || []).map(function (r, i) {
            var w = max ? Math.round(r.avg_aqi / max * 100) : 0;
            return '<div class="rank-item">' +
                   '<span class="pos">' + (i + 1) + "</span>" +
                   '<span class="name">' + r.season + "</span>" +
                   '<span class="bar"><i style="width:' + w + '%"></i></span>' +
                   '<span class="val">' + r.avg_aqi.toFixed(1) + "</span>" +
                   "</div>";
        }).join("");
        document.getElementById("rankList").innerHTML = rankHtml || "无数据";

        // ---- 结论 ----
        var best = data.best_season, worst = data.worst_season;
        var gap = data.winter_summer_gap_percent;
        document.getElementById("conclusion").innerHTML =
            "<li>四季 AQI 排序稳定为 <b>" +
            (data.ranking || []).map(function (r) { return r.season; }).join(" > ") +
            "</b>（验证 H1 季节性）。</li>" +
            "<li><b>" + worst + "</b>污染最重，<b>" + best +
            "</b>最轻，冬夏相差约 <b>" + (gap != null ? gap + "%" : "--") +
            "</b>。</li>" +
            "<li>冬季含上年 12 月，春季光化学污染抬升 O₃，夏季降水与扩散条件最好。</li>";

        // ---- 图 1：四季四年柱状图 ----
        charts.four = echarts.init(document.getElementById("chartFour"));
        var order = ["春季", "夏季", "秋季", "冬季"];
        var ordered = order.map(function (s) {
            return four.filter(function (r) { return r.season === s; })[0] || null;
        }).filter(Boolean);
        charts.four.setOption({
            backgroundColor: "transparent",
            tooltip: { trigger: "axis", axisPointer: { type: "shadow" },
                       formatter: function (ps) {
                           return ps[0].name + "<br/>四年加权 AQI：<b>" + ps[0].value + "</b>";
                       } },
            grid: { left: 50, right: 24, top: 28, bottom: 30 },
            xAxis: { type: "category",
                     data: ordered.map(function (r) { return r.season; }),
                     axisLabel: { color: "#b9cde8", fontSize: 15 },
                     axisLine: { lineStyle: { color: "rgba(101,164,235,.4)" } } },
            yAxis: { type: "value", name: "AQI",
                     nameTextStyle: { color: "#7fa8d8" },
                     axisLabel: { color: "#9db8dc" },
                     splitLine: { lineStyle: { color: "rgba(101,164,235,.12)" } } },
            series: [{
                type: "bar", barWidth: "46%",
                data: ordered.map(function (r) {
                    return { value: r.avg_aqi,
                             itemStyle: { color: SEASON_COLORS[r.season] || "#4facfe" } };
                }),
                label: { show: true, position: "top", color: "#fff", fontSize: 14,
                         formatter: "{c}" }
            }]
        });

        // ---- 图 2：逐年四季折线 ----
        charts.year = echarts.init(document.getElementById("chartYear"));
        var years = data.years || [];
        var series = order.map(function (s) {
            return {
                name: s, type: "line", smooth: true, symbolSize: 7,
                lineStyle: { width: 2.5, color: SEASON_COLORS[s] },
                itemStyle: { color: SEASON_COLORS[s] },
                data: years.map(function (y) {
                    var row = byYear.filter(function (r) {
                        return r.year === y && r.season === s;
                    })[0];
                    return row ? row.avg_aqi : null;
                })
            };
        });
        charts.year.setOption({
            backgroundColor: "transparent",
            tooltip: { trigger: "axis" },
            legend: { data: order, top: 0, textStyle: { color: "#b9cde8" } },
            grid: { left: 50, right: 24, top: 40, bottom: 30 },
            xAxis: { type: "category", data: years.map(function (y) { return y + "年"; }),
                     axisLabel: { color: "#b9cde8" },
                     axisLine: { lineStyle: { color: "rgba(101,164,235,.4)" } } },
            yAxis: { type: "value", name: "AQI",
                     nameTextStyle: { color: "#7fa8d8" },
                     axisLabel: { color: "#9db8dc" },
                     splitLine: { lineStyle: { color: "rgba(101,164,235,.12)" } } },
            series: series
        });

        // ---- 图 3：四季占比饼图 ----
        charts.pie = echarts.init(document.getElementById("chartPie"));
        charts.pie.setOption({
            backgroundColor: "transparent",
            tooltip: { trigger: "item", formatter: "{b}：{c}（{d}%）" },
            legend: { orient: "vertical", right: 6, top: "center",
                      textStyle: { color: "#b9cde8" } },
            series: [{
                type: "pie", radius: ["42%", "70%"], center: ["36%", "50%"],
                avoidLabelOverlap: true,
                itemStyle: { borderColor: "rgba(13,27,54,.8)", borderWidth: 2 },
                label: { show: false },
                data: ordered.map(function (r) {
                    return { name: r.season, value: r.avg_aqi,
                             itemStyle: { color: SEASON_COLORS[r.season] } };
                })
            }]
        });
    }

    function setText(id, value) {
        var el = document.getElementById(id);
        if (el) el.textContent = value;
    }
})();
