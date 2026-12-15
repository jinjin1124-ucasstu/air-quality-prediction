function lineChart(dates, highest, lowest) {
    let charts = document.querySelector(".templine");
    let myChart = echarts.init(charts);
    // 使用 reduce 方法获取最小值的索引
    let minIndex = dates.reduce((minIndex, currentValue, currentIndex, array) => {
        return currentValue < array[minIndex] ? currentIndex : minIndex;
    }, 0);
    let option = {
        tooltip: {
            trigger: 'axis'
        },
        legend: {
            top: 2,
            right: '2%',
            itemWidth: 18,
            itemHeight: 10,
            itemGap: 14,
            textStyle: {
                color: 'white',  // 设置图例文字颜色为白色
                fontSize: 12
            }
        },
        grid: {
            top: 48,
            left: 14,
            right: 64,
            bottom: 32,
            show: true,
            borderColor: '#012f4a',
            containLabel: true
        },
        xAxis: {
            type: 'category',
            boundaryGap: false,
            data: dates,
            axisLine: {
                lineStyle: {
                    color: 'white'  // 设置 x 轴颜色为白色
                }
            },
            axisLabel: {
                color: '#bcd7e5',
                fontSize: 11,
                interval: 0,
                margin: 10,
                // 只显示月-日，避免 7 个完整日期挤在一起
                formatter: function (value) {
                    return value ? String(value).slice(5) : '';
                }
            }
        },
        yAxis: {
            type: 'value',
            axisLabel: {
                color: '#bcd7e5',
                fontSize: 11,
                formatter: '{value} °C'
            },
            axisLine: {
                lineStyle: {
                    color: 'white'  // 设置 y 轴颜色为白色
                }
            },
            splitLine: {
                lineStyle: {
                    color: 'rgba(255, 255, 255, 0.08)'
                }
            }
        },
        series: [
            {
                name: 'Highest',
                type: 'line',
                data: highest,
                markPoint: {
                    data: [
                        {type: 'max', name: 'Max'},
                        {type: 'min', name: 'Min'}
                    ]
                },
                markLine: {
                    data: [{type: 'average', name: 'Avg'}]
                }
            },
            {
                name: 'Lowest',
                type: 'line',
                data: lowest,
                color: "gray",
                markPoint: {
                    data: [{
                        name: '周最低',
                        value: Math.min(...lowest),
                        xAxis: minIndex,
                        yAxis: Math.min(...lowest) + 0.5
                    }]
                },
                markLine: {
                    data: [
                        {type: 'average', name: 'Avg'},
                        [
                            {
                                symbol: 'none',
                                x: '90%',
                                yAxis: 'max'
                            },
                            {
                                symbol: 'circle',
                                label: {
                                    position: 'start',
                                    formatter: 'Max'
                                },
                                type: 'max',
                                name: '最高点'
                            }
                        ]
                    ]
                }
            }
        ]
    };
    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}

function pieChart(datas) {
    let charts = document.querySelector(".pie .chart");
    let myChart = echarts.init(charts);
    let option = {
        tooltip: {
            trigger: 'item'
        },
        legend: {
            bottom: '5%',
            left: 'center',
            textStyle: {
                color: '#fff'  // 设置 legend 文字颜色为白色
            }
        },
        series: [
            {
                name: 'Access From',
                type: 'pie',
                radius: ['40%', '65%'],
                center: ['50%', '40%'],
                avoidLabelOverlap: false,
                itemStyle: {
                    borderRadius: 10,
                    borderColor: '#fff',
                    borderWidth: 2
                },
                label: {
                    show: false,
                    position: 'center'
                },
                emphasis: {
                    label: {
                        show: true,
                        fontSize: 40,
                        fontWeight: 'bold',
                    }
                },
                labelLine: {
                    show: false
                },
                data: datas
            }
        ]
    };
    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}

function aqiColor(aqi) {
    let value = Number(aqi);
    if (!Number.isFinite(value)) {
        return '#808080';
    }
    if (value <= 50) return '#00e400';
    if (value <= 100) return '#ffff00';
    if (value <= 150) return '#ff7e00';
    if (value <= 200) return '#ff0000';
    if (value <= 300) return '#8f3f97';
    return '#7e0023';
}

function GaoMap(local, rowList) {
    if (typeof AMap === 'undefined') {
        console.warn('高德地图脚本未加载，跳过监测点地图');
        return;
    }

    let data = [];
    for (const row of (rowList || [])) {
        let longitude = Number(row.longitude);
        let latitude = Number(row.latitude);
        if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
            continue;
        }
        data.push({
            lnglat: [longitude, latitude],
            name: row.pointname || '监测点',
            aqi: row.aqi,
            quality: row.quality || '—',
            primary_pollutant: row.primary_pollutant || '—',
            time: row.time || '—'
        });
    }

    let center = [Number(local['longitude']), Number(local['latitude'])];
    if ((!Number.isFinite(center[0]) || !Number.isFinite(center[1])) && data.length) {
        center = data[0].lnglat;
    }
    if (!Number.isFinite(center[0]) || !Number.isFinite(center[1])) {
        center = [116.397428, 39.90923];
    }

    //地图初始化应该在地图容器div已经添加到DOM树之后
    let map = new AMap.Map("container", {
        zoom: 10,
        center: center
    });

    let overlays = [];
    data.forEach((markerData) => {
        let text = new AMap.Text({
            text: markerData.name,
            position: markerData.lnglat,
            offset: new AMap.Pixel(0, -15),
            cursor: 'default',
            style: {
                'color': '#fff',
                'font-size': '12px',
                'background-color': 'rgba(0, 0, 0, 0.35)',
                'border': 'none',
                'padding': '2px 4px'
            }
        });
        let circleMarker = new AMap.CircleMarker({
            center: markerData.lnglat,
            radius: 7,
            fillColor: aqiColor(markerData.aqi),
            fillOpacity: 0.9,
            strokeColor: 'white',
            strokeWeight: 1,
            cursor: 'pointer',
        });
        let infoWindow = new AMap.InfoWindow({
            content: `${markerData.name} </br><div style="width: 150px;border-bottom: 1px dotted gray;margin: 3px 0;"></div>
                <span>AQI: ${markerData.aqi === null ? '—' : markerData.aqi} </span></br>
                <span>等级: ${markerData.quality}</span></br>
                <span>首要污染: ${markerData.primary_pollutant}</span></br>
                <span>检测时间: ${markerData.time}</span>`,
            offset: new AMap.Pixel(0, -30),
        });

        circleMarker.on('click', () => {
            infoWindow.open(map, markerData.lnglat);
        });

        text.setMap(map);
        circleMarker.setMap(map);
        overlays.push(circleMarker);
    });

    if (data.length > 1) {
        map.setFitView(overlays);
    }
}

function formatOccurrences(arr) {
    const frequencyMap = {};
    // 遍历数组
    arr.forEach(element => {
        // 如果元素已存在于频率映射中，则增加计数，否则初始化计数为 1
        frequencyMap[element] = (frequencyMap[element] || 0) + 1;
    });
    // 转换为期望的格式
    let formattedResult = Object.entries(frequencyMap).map(([name, value]) => ({
        value,
        name
    }));
    return formattedResult;
}

(function () {
    let weatherData = $("#weatherData").val();
    const correctedJsonString = weatherData.replace(/'/g, '"');
    let highest = [],lowest = [],dates = [],dayText = [];
    let dataJson = JSON.parse(correctedJsonString);
    let daily = dataJson['daily'];
    for (let i = 0; i < daily.length; i++) {
        highest.push(daily[i]['high']);
        lowest.push(daily[i]['low']);
        dates.push(daily[i]['date']);
        dayText.push(daily[i]['dayText']);
    }
    lineChart(dates, highest, lowest);
    pieChart(formatOccurrences(dayText));
    GaoMap(dataJson['location'], window.__STATION_ROWS__ || []);
})();