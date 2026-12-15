/* K-Means 聚类可视化页面逻辑。
 * 数据口径（必须遵守，来自环节三交付）：
 * - 最优 k=2（silhouette=0.4933），全库统一 2 簇结果；
 * - 簇 0 = 低污染稳定簇（150 城），簇 1 = 高污染波动簇（192 城）；
 * - 特征为样本期均值，不是实时监测数据。
 */
$(function () {
  var $loading = $('#loading');
  var $error = $('#error');
  var charts = {};
  var CLUSTER_COLORS = { 0: '#02a6b5', 1: '#ed3f35' };
  var CLUSTER_NAMES = { 0: '低污染稳定簇', 1: '高污染波动簇' };

  function chart(id) {
    if (!charts[id]) {
      charts[id] = echarts.init(document.getElementById(id));
    }
    return charts[id];
  }

  function showError(message) {
    $loading.addClass('hidden');
    $error.removeClass('hidden').text(message);
  }

  // 通用轴线样式（深色面板）
  var AXIS = {
    type: 'value',
    axisLine: { show: true, lineStyle: { color: 'rgba(255,255,255,0.4)' } },
    axisLabel: { color: '#fff', fontSize: 11 },
    splitLine: { lineStyle: { color: 'rgba(255,255,255,0.12)' } }
  };
  var CATEGORY_AXIS = $.extend({}, AXIS, { type: 'category' });

  // ------------------------------------------------------------------
  // ① 聚类效果评估：silhouette（左轴折线）+ WSSSE（右轴折线），标出最优 k
  // ------------------------------------------------------------------
  function renderEval(evalData) {
    var ks = evalData.rows.map(function (r) { return r.k; });
    var best = evalData.best_k;
    chart('evalChart').setOption({
      tooltip: { trigger: 'axis' },
      legend: { data: ['轮廓系数', 'WSSSE'], textStyle: { color: '#fff' }, top: 0 },
      grid: { left: 60, right: 70, top: 40, bottom: 30 },
      xAxis: $.extend({}, CATEGORY_AXIS, { data: ks.map(function (k) { return 'k=' + k; }) }),
      yAxis: [
        $.extend({}, AXIS, { name: '轮廓系数', nameTextStyle: { color: '#fff' } }),
        $.extend({}, AXIS, { name: 'WSSSE', nameTextStyle: { color: '#fff' } })
      ],
      series: [
        {
          name: '轮廓系数',
          type: 'line',
          data: evalData.rows.map(function (r) { return Number(r.silhouette.toFixed(4)); }),
          itemStyle: { color: '#0efdff' },
          lineStyle: { width: 3 },
          symbolSize: 8,
          label: { show: true, color: '#fff', fontSize: 10, position: 'top',
                   formatter: function (p) { return p.dataIndex === ks.indexOf(best) ? '最优 k=' + best : ''; } }
        },
        {
          name: 'WSSSE',
          type: 'line',
          yAxisIndex: 1,
          data: evalData.rows.map(function (r) { return Math.round(r.wssse * 100) / 100; }),
          itemStyle: { color: '#ffc107' },
          lineStyle: { width: 2, type: 'dashed' }
        }
      ]
    });
  }

  // ------------------------------------------------------------------
  // ② 聚类散点图：x=AQI，y=PM2.5，按簇分系列着色
  // ------------------------------------------------------------------
  function renderScatter(points) {
    var seriesMap = {};
    $.each(points, function (_, p) {
      if (!seriesMap[p.cluster]) {
        seriesMap[p.cluster] = {
          name: CLUSTER_NAMES[p.cluster] || ('簇 ' + p.cluster),
          type: 'scatter',
          data: [],
          symbolSize: 9,
          itemStyle: { color: CLUSTER_COLORS[p.cluster], opacity: 0.75 }
        };
      }
      seriesMap[p.cluster].data.push({
        value: [Number(p.aqi.toFixed(2)), Number(p.pm25_24h.toFixed(2))],
        name: p.city,
        raw: p
      });
    });

    chart('scatterChart').setOption({
      tooltip: {
        trigger: 'item',
        formatter: function (p) {
          var r = p.data.raw;
          return p.data.name + '<br/>AQI：' + r.aqi.toFixed(1) +
                 '<br/>PM2.5：' + r.pm25_24h.toFixed(1) +
                 '<br/>PM10：' + r.pm10_24h.toFixed(1) +
                 '<br/>SO2：' + r.so2_24h.toFixed(1) +
                 '<br/>NO2：' + r.no2_24h.toFixed(1) +
                 '<br/>CO：' + r.co_24h.toFixed(2) +
                 '<br/>O3(8h)：' + r.o3_8h.toFixed(1) +
                 '<br/>簇：' + (CLUSTER_NAMES[r.cluster] || r.cluster);
        }
      },
      legend: { data: Object.keys(seriesMap).map(function (c) { return seriesMap[c].name; }),
                textStyle: { color: '#fff' }, top: 0 },
      grid: { left: 60, right: 30, top: 40, bottom: 40 },
      xAxis: $.extend({}, AXIS, { name: 'AQI 均值', nameTextStyle: { color: '#fff' } }),
      yAxis: $.extend({}, AXIS, { name: 'PM2.5 均值', nameTextStyle: { color: '#fff' } }),
      series: $.map(seriesMap, function (s) { return s; })
    });
  }

  // ------------------------------------------------------------------
  // ③ 两簇污染物均值对比（CO 量级过小，柱图不放，见散点 tooltip）
  // ------------------------------------------------------------------
  function renderProfile(clusters) {
    var metrics = [
      { key: 'aqi', name: 'AQI' },
      { key: 'pm25_24h', name: 'PM2.5' },
      { key: 'pm10_24h', name: 'PM10' },
      { key: 'so2_24h', name: 'SO2' },
      { key: 'no2_24h', name: 'NO2' },
      { key: 'o3_8h', name: 'O3(8h)' }
    ];
    var byCluster = {};
    $.each(clusters, function (_, c) { byCluster[c.cluster] = c; });
    var ordered = [byCluster[0], byCluster[1]].filter(Boolean);

    chart('profileChart').setOption({
      tooltip: { trigger: 'axis' },
      legend: { data: ordered.map(function (c) { return c.label; }),
                textStyle: { color: '#fff' }, top: 0 },
      grid: { left: 60, right: 30, top: 40, bottom: 30 },
      xAxis: $.extend({}, CATEGORY_AXIS, { data: metrics.map(function (m) { return m.name; }) }),
      yAxis: $.extend({}, AXIS, { name: '均值', nameTextStyle: { color: '#fff' } }),
      series: ordered.map(function (c) {
        return {
          name: c.label,
          type: 'bar',
          barGap: '10%',
          data: metrics.map(function (m) {
            return Number(c[m.key].avg.toFixed(2));
          }),
          itemStyle: { color: CLUSTER_COLORS[c.cluster] },
          label: { show: true, position: 'top', color: '#fff', fontSize: 10 }
        };
      })
    });
  }

  // ------------------------------------------------------------------
  // ④ 簇占比饼图
  // ------------------------------------------------------------------
  function renderPie(clusters) {
    chart('pieChart').setOption({
      tooltip: { trigger: 'item', formatter: '{b}<br/>{c} 城（{d}%）' },
      legend: { bottom: 0, textStyle: { color: '#fff', fontSize: 11 } },
      series: [{
        type: 'pie',
        radius: ['38%', '62%'],
        center: ['50%', '45%'],
        label: { color: '#fff', fontSize: 11, formatter: '{c} 城' },
        data: $.map(clusters, function (c) {
          return {
            name: c.label,
            value: c.city_count,
            itemStyle: { color: CLUSTER_COLORS[c.cluster] }
          };
        })
      }]
    });
  }

  // ------------------------------------------------------------------
  // ⑤ 高污染城市 Top10（横向条形，按簇着色）
  // ------------------------------------------------------------------
  function renderTop(points) {
    var top10 = points.slice(0, 10).reverse(); // 已按 AQI 降序
    chart('topChart').setOption({
      tooltip: {
        trigger: 'item',
        formatter: function (p) {
          var r = p.data.raw;
          return r.city + '<br/>AQI：' + r.aqi.toFixed(1) +
                 '（' + (CLUSTER_NAMES[r.cluster] || r.cluster) + '）';
        }
      },
      grid: { left: 110, right: 40, top: 10, bottom: 25 },
      xAxis: $.extend({}, AXIS, { type: 'value' }),
      yAxis: $.extend({}, CATEGORY_AXIS, {
        data: top10.map(function (p) { return p.city; }),
        axisLabel: { color: '#fff', fontSize: 11 }
      }),
      series: [{
        type: 'bar',
        data: top10.map(function (p) {
          return {
            value: Number(p.aqi.toFixed(1)),
            itemStyle: { color: CLUSTER_COLORS[p.cluster] },
            raw: p
          };
        }),
        barWidth: '55%',
        label: { show: true, position: 'right', color: '#fff', fontSize: 10 }
      }]
    });
  }

  // ------------------------------------------------------------------
  // 首屏一次拉全（/api/kmeans 聚合端点）
  // ------------------------------------------------------------------
  $.getJSON('/api/kmeans', function (res) {
    $loading.addClass('hidden');
    if (res.code !== 0) {
      showError('接口返回异常：' + res.message);
      return;
    }
    var d = res.data;
    // 每张图独立渲染：单图数据异常不影响其它图
    var jobs = [
      function () { renderEval(d.evaluation); },
      function () { renderScatter(d.cities.points); },
      function () { renderProfile(d.profiles.clusters); },
      function () { renderPie(d.profiles.clusters); },
      function () { renderTop(d.cities.points); }
    ];
    $.each(jobs, function (_, fn) {
      try { fn(); } catch (e) { console.error('图表渲染失败：', e); }
    });
  }).fail(function (xhr) {
    var msg = '请求失败（' + (xhr.status || '网络错误') + '）';
    try { msg = xhr.responseJSON.message || msg; } catch (e) { /* 保留默认文案 */ }
    showError(msg);
  });

  window.addEventListener('resize', function () {
    $.each(charts, function (_, c) { c.resize(); });
  });
});
