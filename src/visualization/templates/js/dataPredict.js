function AqiChart(className) {
	// 预测曲线：城市月度 AQI 随机森林（src/modeling/random_forest/），
	// 结果入库 MySQL prediction_result（339 城 × 2025 全年 12 个月测试集），
	// 经 /api/prediction 返回逐月「真实值 vs 预测值」。
	let myChart = echarts.init(document.querySelector(className));
	let colors = ['#55A868', '#EE6666'];

	function emptyOption(message) {
		return {
			title: {
				text: message,
				left: 'center',
				top: '45%',
				textStyle: { color: 'white', fontSize: 14, fontWeight: 'normal' }
			}
		};
	}

	function render(city, target) {
		myChart.showLoading({ text: '加载预测数据…' });
		$.getJSON('/api/prediction', { city: city, target: target, agg: 'day' })
			.done(function (res) {
				myChart.hideLoading();
				if (!res || res.code !== 0 || !res.data || !res.data.points.length) {
					myChart.clear();
					myChart.setOption(emptyOption('预测数据加载失败：' + ((res && res.message) || '无数据')));
					return;
				}
				let d = res.data;
				let dates = d.points.map(function (p) { return p.date; });
				let metricText = '';
				if (d.metrics) {
					let m = d.metrics;
					metricText = 'RMSE=' + m.rmse + '，MAE=' + (m.mae != null ? m.mae : '-') +
						'，R²=' + m.r2;
					if (m.baseline_rmse != null) {
						metricText += '（上月基线 RMSE=' + m.baseline_rmse + '）';
					}
					metricText += '　训练 ' + m.train_rows + ' 条，测试 ' + m.test_rows + ' 条';
				}
				myChart.setOption({
					title: {
						text: city + ' 月均' + target + ' 测试集（2025 年逐月）：真实值 vs 预测值',
						subtext: metricText,
						top: '2%',
						left: 'center',
						textStyle: { color: 'white', fontSize: 30, fontWeight: 'bold' },
						subtextStyle: { color: 'rgba(255,255,255,0.75)', fontSize: 20 }
					},
					color: colors,
					tooltip: {
						trigger: 'axis',
						axisPointer: { type: 'cross' }
					},
					legend: {
						data: ['真实值', '预测值'],
						right: 'right',
						top: '5%',
						textStyle: { color: 'white' }
					},
					grid: {
						left: '1%',
						right: '3%',
						bottom: '3%',
						containLabel: true,
						backgroundColor: 'rgba(255,255,255,0.95)'
					},
					xAxis: {
						type: 'category',
						boundaryGap: false,
						data: dates,
						axisLine: { lineStyle: { color: 'rgba(255,255,255,0.4)' } },
						axisLabel: {
							color: 'white',
							formatter: function (value) { return value.slice(0, 7); }
						}
					},
					yAxis: {
						type: 'value',
						name: target,
						nameTextStyle: { color: 'white' },
						axisLabel: { color: 'white' },
						splitLine: { lineStyle: { color: 'rgba(255,255,255,0.15)' } }
					},
					series: [
						{
							name: '真实值',
							type: 'line',
							smooth: true,
							showSymbol: true,
							symbolSize: 9,
							emphasis: { focus: 'series' },
							data: d.points.map(function (p) { return p.y_true; })
						},
						{
							name: '预测值',
							type: 'line',
							smooth: true,
							showSymbol: true,
							symbolSize: 9,
							emphasis: { focus: 'series' },
							lineStyle: { type: 'dashed' },
							data: d.points.map(function (p) { return p.y_pred; })
						}
					]
				}, true);
			})
			.fail(function () {
				myChart.hideLoading();
				myChart.clear();
				myChart.setOption(emptyOption('预测数据加载失败：接口不可用，请确认 Flask 服务与 MySQL 正常'));
			});
	}

	// 城市/目标切换。城市列表来自 /api/prediction/cities（339 城，走缓存），
	// 默认沈阳；切换时仅重新请求曲线，不刷新整页。
	let currentCity = '沈阳';
	let currentTarget = 'AQI';

	let $citySel = $('#predCity');
	let $sel = $('#predTarget');

	function applyCityList(cities, def) {
		if (!$citySel.length || !cities || !cities.length) return;
		$citySel.empty();
		cities.forEach(function (name) {
			$('<option>', { value: name, text: name })
				.css('color', '#333').appendTo($citySel);
		});
		$citySel.val(def && cities.indexOf(def) >= 0 ? def : currentCity);
		currentCity = $citySel.val();
	}

	if ($citySel.length) {
		$.getJSON('/api/prediction/cities')
			.done(function (res) {
				if (res && res.code === 0 && res.data) {
					applyCityList(res.data.cities, res.data.default);
				}
			});
		$citySel.on('change', function () {
			currentCity = $(this).val();
			render(currentCity, currentTarget);
		});
	}

	if ($sel.length) {
		currentTarget = $sel.val() || 'AQI';
		$sel.on('change', function () {
			currentTarget = $(this).val();
			render(currentCity, currentTarget);
		});
	}
	render(currentCity, currentTarget);

	window.addEventListener('resize', function () {
		myChart.resize();
	});
}

(function () {
	// 数据分析 tab 已改为污染物加权统计表（见 pollutantSummary.js）
	AqiChart(".aqiChart");
})();
