function lineChart(className, indicatorData, x_list) {
    let charts = document.querySelector(className);
    let myChart = echarts.init(charts);

    let option = {
        tooltip: {
            trigger: 'axis',
            axisPointer: {
                type: 'cross', // 使用十字线显示
                label: {
                    backgroundColor: '#6a7985'
                }
            }
        },
        legend: {
            right: "2%",
            data: indicatorData.map(item => item.name),
            orient: 'vertical',
            textStyle: {
                color: '#fff',
            }
        },
        grid: {
            top: '5%',
            left: '3%',
            right: '2%',
            bottom: '5%',
            show: true,
            borderColor: '#012f4a',
            containLabel: true
        },
        xAxis: {
            type: 'category',
            data: x_list,
            axisTick: {
                show: false
            },
            axisLabel: {
                color: '#4c9bfd'
            },
            axisLine: {
                show: false
            },
            boundaryGap: false
        },
        yAxis: {
            type: 'value',
            axisTick: {
                show: false
            },
            axisLabel: {
                color: '#4c9bfd'
            },
            splitLine: {
                lineStyle: {
                    color: '#012f4a'
                }
            }
        },
        color: ['#00f2f1', '#ed3f35'],
        series: indicatorData.map(item => ({
            name: item.name,
            data: item.data,
            type: 'line',
            smooth: true
        }))
    };

    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}
function BarChart(className, seriesData, city1,city2) {
    let charts = document.querySelector(className);
    let myChart = echarts.init(charts);
    let option = {
        color: ["#2f89cf", "#d14a61", "#675bba"],
        tooltip: {
            trigger: 'axis',
            axisPointer: {
                type: 'shadow'
            }
        },
        legend: {
            right: "2%",
            data: [city1,city2],
            orient: 'vertical',
            textStyle: {
                color: '#fff',
            }
        },
        grid: {
            top: '5%',
            left: '3%',
            right: '2%',
            bottom: '3%',
            show: true,
            borderColor: '#012f4a',
            containLabel: true
        },
        xAxis: [
            {
                type: 'category',
                data: ['优', '良', '轻度污染', '中度污染', '重度污染', '严重污染'],
                axisTick: {
                    alignWithLabel: true
                },
                axisLabel: {
                    color: "rgba(255,255,255,.6)",
                    fontSize: "12"
                },
                axisLine: {
                    show: false
                }
            }
        ],
        yAxis: [
            {
                type: 'value',
                // max: 100,
                axisLabel: {
                    color: "rgba(255,255,255,.6)",
                    fontSize: "12",
                    formatter: '{value}'
                },
                axisLine: {
                    lineStyle: {
                        color: "rgba(255,255,255,.1)",
                    }
                },
                splitLine: {
                    lineStyle: {
                        color: "rgba(255,255,255,.1)"
                    }
                }
            }
        ],
        series: [
            // 城市1的柱子
            {
                name: city1,
                type: 'bar',
                barWidth: "30%",
                data: seriesData[city1]["class"],
                itemStyle: {
                    barBorderRadius: 5
                }
            },
            // 城市2的柱子
            {
                name: city2,
                type: 'bar',
                barWidth: "30%",
                data: seriesData[city2]["class"],
                itemStyle: {
                    barBorderRadius: 5
                }
            }
        ]
    };

    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}

// 右上：两城分项污染物雷达图（AQI + 六项污染物，选定时间窗内的均值）
// 每个维度的轴上限取两城较大值的 1.15 倍，避免 CO 与 O3 量纲差异把图形压扁
function radarChart(className, city1, city2, data) {
    let myChart = echarts.init(document.querySelector(className));
    const metrics = [
        { key: 'aqi', label: 'AQI' },
        { key: 'pm2_5', label: 'PM2.5' },
        { key: 'pm10', label: 'PM10' },
        { key: 'so2', label: 'SO2' },
        { key: 'no2', label: 'NO2' },
        { key: 'co', label: 'CO' },
        { key: 'o3', label: 'O3' }
    ];
    function avg(city, key) {
        const arr = (data[city][key] || []).filter(function (v) {
            return v !== null && v !== undefined && v !== '';
        }).map(Number);
        if (!arr.length) return 0;
        const a = arr.reduce(function (s, v) { return s + v; }, 0) / arr.length;
        return key === 'co' ? Math.round(a * 10) / 10 : Math.round(a);
    }
    const indicators = metrics.map(function (m) {
        const maxVal = Math.max(avg(city1, m.key), avg(city2, m.key));
        return { name: m.label, max: Math.ceil(maxVal * 1.15) || 1 };
    });
    let option = {
        tooltip: { trigger: 'item' },
        color: ['#00f2f1', '#ed3f35'],
        legend: {
            bottom: 0, data: [city1, city2],
            textStyle: { color: '#fff' }
        },
        radar: {
            indicator: indicators,
            radius: '62%',
            center: ['50%', '46%'],
            axisName: { color: '#fff' },
            splitArea: {
                areaStyle: { color: ['rgba(255,255,255,0.04)', 'rgba(255,255,255,0.08)'] }
            },
            splitLine: { lineStyle: { color: 'rgba(255,255,255,0.3)' } },
            axisLine: { lineStyle: { color: 'rgba(255,255,255,0.3)' } }
        },
        series: [{
            type: 'radar',
            emphasis: { focus: 'series' },
            data: [
                {
                    name: city1,
                    value: metrics.map(function (m) { return avg(city1, m.key); }),
                    areaStyle: { opacity: 0.25 }
                },
                {
                    name: city2,
                    value: metrics.map(function (m) { return avg(city2, m.key); }),
                    areaStyle: { opacity: 0.25 }
                }
            ]
        }]
    };
    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}

// 箱线图工具：线性插值分位数（与 numpy 默认口径一致）
function quantile(sortedArr, p) {
    const pos = (sortedArr.length - 1) * p;
    const base = Math.floor(pos);
    const rest = pos - base;
    const next = sortedArr[base + 1];
    return next !== undefined ? sortedArr[base] + rest * (next - sortedArr[base]) : sortedArr[base];
}

// 右下：两城 AQI 分布箱线图（须线取 2%~98% 分位，防止极端离群天压扁坐标）
function boxChart(className, city1, city2, data) {
    let myChart = echarts.init(document.querySelector(className));
    function box(city) {
        const raw = (data[city]['aqi'] || []).filter(function (v) {
            return v !== null && v !== undefined && v !== '';
        }).map(Number).sort(function (a, b) { return a - b; });
        if (!raw.length) return [0, 0, 0, 0, 0];
        return [quantile(raw, 0.02), quantile(raw, 0.25), quantile(raw, 0.5),
                quantile(raw, 0.75), quantile(raw, 0.98)];
    }
    let option = {
        tooltip: {
            trigger: 'item',
            formatter: function (p) {
                const v = p.value;
                return p.name + '<br/>上须(98%分位)：' + v[4] +
                    '<br/>上四分位 Q3：' + v[3] +
                    '<br/>中位数：' + v[2] +
                    '<br/>下四分位 Q1：' + v[1] +
                    '<br/>下须(2%分位)：' + v[0];
            }
        },
        grid: { top: '14%', left: '8%', right: '6%', bottom: '12%', containLabel: true },
        xAxis: {
            type: 'category', data: [city1, city2],
            axisLabel: { color: '#fff' },
            axisLine: { lineStyle: { color: 'rgba(255,255,255,0.4)' } }
        },
        yAxis: {
            type: 'value', name: 'AQI',
            nameTextStyle: { color: '#fff' },
            axisLabel: { color: '#fff' },
            splitLine: { lineStyle: { color: 'rgba(255,255,255,0.15)' } }
        },
        series: [{
            type: 'boxplot',
            data: [
                { name: city1, value: box(city1),
                  itemStyle: { color: 'rgba(0,242,241,0.35)', borderColor: '#00f2f1' } },
                { name: city2, value: box(city2),
                  itemStyle: { color: 'rgba(237,63,53,0.35)', borderColor: '#ed3f35' } }
            ],
            emphasis: { focus: 'series' }
        }]
    };
    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}
function calculateAverage(arr,decimalPlaces=true) {
    if (arr.length === 0) {
        return 0; // 避免除以零错误，如果数组为空，则平均值为0
    }
    let sum = arr.reduce(function (accumulator, currentValue) {
        return parseFloat(accumulator) + parseFloat(currentValue);
    }, 0);
    let average = sum / arr.length;
    return (decimalPlaces ? Math.round(average) : parseFloat(average.toFixed(1)));
}
function alterText(data,colNames,city1,city2){
    const colTexts = ["CO", "NO2", "O3", "PM2.5", "PM10", "SO2"];
    let value1 = calculateAverage(data[city1]['aqi']);
    let value2 = calculateAverage(data[city2]['aqi']);
    $(".line .cityAvg").text("平均AQI"+" "+city1+":"+value1+" "+city2+":"+value2);
    $(".line .cityVS").text(city1+"VS"+city2);
    $(".better").text((value1<value2?city1:city2)+"空气质量较好")
    $(".city1").text(city1);
    $(".city2").text(city2);
    for(let i=0;i<colNames.length;i++){
        value1 = (colTexts[i]==="CO"?calculateAverage(data[city1][colNames[i]],false):calculateAverage(data[city1][colNames[i]]))
        value2 = (colTexts[i]==="CO"?calculateAverage(data[city2][colNames[i]],false):calculateAverage(data[city2][colNames[i]]))
        names = "."+colNames[i]+"_ ";
        $(names+".cityAvg").text("平均"+colTexts[i]+" "+city1+":"+value1+" "+city2+":"+value2);
        $(names+".cityVS").text(city1+"VS"+city2+colTexts[i]+"变化趋势");
    }
}
function postData(){
    const colNames = ["co", "no2", "o3", "pm2_5", "pm10", "so2"];
    // 获取表单数据
    const city1 = document.getElementsByName('city1')[0].value;
    const city2 = document.getElementsByName('city2')[0].value;
    const date1 = document.getElementsByName('date1')[0].value;
    const date2 = document.getElementsByName('date2')[0].value;
    // 获取选中的数据类型（天或月）
    const dataType = document.querySelector('input[name="type"]:checked').value;
    // 创建包含表单数据的对象
    const formData = {
        city1: city1,
        city2: city2,
        date1: date1,
        date2: date2,
        dataType: dataType
    };
    // console.log(formData)
    $.ajax({
        url: 'post_city', // Specify the URL for your API endpoint
        method: 'POST', // or 'POST' depending on your API requirements
        dataType: 'json', // Specify the expected data type
        data: formData, // 将表单数据传递给服务器
        success: function (response) {
            // Handle the successful response
            console.log(response);
            alterText(response,colNames,city1,city2);
            BarChart(".echart2",response,city1,city2);
            lineChart(".echart1", 
                [{name: city1, data: response[city1]['aqi']},{name: city2, data: response[city2]['aqi']}],
                response["x_list"]);
            for(let i=0;i<colNames.length;i++){
                names = "."+colNames[i]+"_ "+".echarts";
                lineChart(names, 
                    [{name: city1, data: response[city1][colNames[i]]},{name: city2, data: response[city2][colNames[i]]}],
                    response["x_list"]);
            }
            radarChart(".one", city1, city2, response);
            boxChart(".two", city1, city2, response);
        },
        error: function (xhr, status, error) {
            // Handle errors
            console.error(xhr.responseText);
        }
    });
}
(function () {
    postData();
    $(".btn").click(function () {
        postData();
    });
    // 切换天/月粒度时自动重新查询，无需再点搜索按钮
    $('input[name="type"]').change(function () {
        postData();
    });
})();