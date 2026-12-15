function Radar(radarData,radarMax) {
    console.log("dwa",radarMax)
    /*标准*/
    let radar = echarts.init(document.getElementById('radar'));
    let option = {
        tooltip: {},
        legend: {
            data: ['CO', 'NO2', 'O3', 'PM2.5',"PM10","SO2"],
            x: "center",
            y: 'bottom',
            textStyle: {
                color: "#fff"
            }
        },
        color: ['#4c95d9', '#f6731b', '#8cd43f','#8a2aa3', '#8cd43f','#8cd43f'],
        radar: {
            name: {
                textStyle: {
                    //设置颜色
                    color: '#fff'
                }
            },
            indicator: [
                {
                    name: 'CO',
                    max: radarMax['co'],
                    color: '#ffffff',
                },
                {
                    name: 'NO2',
                    max: radarMax['no2'],
                    color: '#ffffff',
                },
                {
                    name: 'O3',
                    max: radarMax['o3'],
                    color: '#ffffff',
                },
                {
                    name: 'PM2.5',
                    max: radarMax['pm2_5'],
                    color: '#ffffff',
                },
                {
                    name: 'PM10',
                    max: radarMax['pm10'],
                    color: '#ffffff',
                },
                {
                    name: 'SO2',
                    max: radarMax['so2'],
                    color: '#ffffff',
                }
            ],
            center: ['50%', '50%'],
            radius: "58%"
        },
        series: [{
            name: '',
            type: 'radar',
            itemStyle: {
                normal: {
                    splitLine: {
                        lineStyle: {}
                    },
                    label: {
                        show: false,
                        textStyle: {},
                        formatter: function (params) {
                            return params.value;
                        }
                    },
                }
            },
            data: [
                {
                    value: [radarData['co'],radarData['no2'],radarData['o3'],
                        radarData['pm2_5'],radarData['pm10'],radarData['so2']],
                    name: '综合'
                }
            ]
        }]
    };
    radar.setOption(option);
    window.addEventListener("resize", function () {
        radar.resize();
    });
}
function Line1(data) {
    let courserate = echarts.init(document.getElementById('courserate'));
    let option = {
        tooltip: {
            trigger: 'axis'
        },
        grid: {
            left: '5%',
            right: '5%',
            bottom: '5%',
            top: "13%",
            containLabel: true
        },
        color: ["#72b332", '#35a9e0'],
        legend: {
            data: ['全国', '省'],
            show: true,
            right: '15%',
            y: "0",
            textStyle: {
                color: "#999",
                fontSize: '13'
            },
        },
        toolbox: {
            show: false,
            feature: {
                mark: {show: true},
                dataView: {show: true, readOnly: false},
                magicType: {show: true, type: ['line', 'bar', 'stack', 'tiled']},
                restore: {show: true},
                saveAsImage: {show: true}
            }
        },
        calculable: true,
        xAxis: [
            {
                type: 'category',
                boundaryGap: false,
                data: data['years'],
                splitLine: {
                    show: true,
                    lineStyle: {
                        color: '#2d3b53'
                    }
                },
                axisLabel: {
                    textStyle: {
                        color: "#fff"
                    },
                    alignWithLabel: true,
                    interval: 0,
                    rotate: '15'
                }
            }
        ],
        yAxis: [
            {
                type: 'value',
                splitLine: {
                    show: true,
                    lineStyle: {
                        color: '#2d3b53'
                    }
                },
                axisLabel: {
                    textStyle: {
                        color: "#999"
                    }
                },
            }
        ],
        series: [
            {
                name: '全国',
                type: 'line',
                smooth: true,
                symbol: 'roundRect',
                data: data['china']
            },
            {
                name: '省',
                type: 'line',
                smooth: true,
                symbol: 'roundRect',
                data: data['statu']
            }
        ]
    };
    courserate.setOption(option);
    window.addEventListener("resize", function () {
        courserate.resize();
    });
}
function Pie1(pollute) {
    pollute = new Map(Object.entries(pollute));
    let legendData = [];
    let seriesData = [];
    let merged = new Map();
    pollute.forEach((val, key) => {
        // 兼容后端旧缓存：AQI<=50 的城市没有首要污染物，库里存的是 “—”。
        let name = String(key == null ? '' : key).trim();
        if (!name || name === '—' || name === '-' || name === '无' || name === 'None') {
            name = '无主要污染物';
        }
        merged.set(name, (merged.get(name) || 0) + (Number(val) || 0));
    });
    merged.forEach((val, key) => {
        legendData.push(key);
        seriesData.push({
            "value": val, "name": key
        })
    })
    /*  =====-=*/
    let juniorservice = echarts.init(document.getElementById('juniorservice'));
    let option = {
        tooltip: {
            trigger: 'item',
            formatter: "{a} <br/>{b} : {c} ({d}%)"
        },
        legend: {
            orient: 'vertical',
            right: '0',
            y: '10%',
            textStyle: {
                color: "#fff"
            },
            data: legendData
        },
        series: [
            {
                name: '污染物',
                type: 'pie',
                radius: '50%',
                color: ['#27c2c1', '#9ccb63', '#fcd85a', '#60c1de', '#0084c8', '#d8514b'],
                center: ['40%', '65%'],
                data: seriesData,
                itemStyle: {
                    normal: {
                        label: {
                            show: true,
                            position: 'outside',
                            formatter: '{b}'
                        }
                    },
                    emphasis: {
                        shadowBlur: 10,
                        shadowOffsetX: 0,
                        shadowColor: 'rgba(0, 0, 0, 0.5)'
                    }
                },
                labelLine: {
                    show: true,
                    length: 10,
                    length2: 10
                },
            }
        ]
    };
    juniorservice.setOption(option);
    window.addEventListener("resize", function () {
        juniorservice.resize();
    });
}
function Pie2(aqiClass) {
    aqiClass = new Map(Object.entries(aqiClass));
    let legendData = [];
    let seriesData = [];
    aqiClass.forEach((val,key)=>{
        if (val !== 0){
            legendData.push(key);
            seriesData.push({
                "value": val, "name": key
            });
        }
    });
    const color = [
        'rgb(39,183,46)',
        'rgb(194,208,37)',
        'rgb(215,136,45)',
        'rgb(199,47,16)',
        'rgb(173,6,58)',
        'rgb(119,2,35)'
    ];
    let professionrate = echarts.init(document.getElementById('professionrate'));
    let option = {
        tooltip: {
            trigger: 'item',
            formatter: "{a} <br/>{b} : {c} ({d}%)"
        },
        legend: {
            orient: 'vertical',
            right: '5%',
            y: 'middle',
            textStyle: {
                color: "#fff"
            },
            data: legendData
        },
        series: [
            {
                name: '评价等级',
                type: 'pie',
                color: color,
                radius: '75%',
                center: ['45%', '50%'],
                data: seriesData,
                itemStyle: {
                    normal: {
                        label: {
                            show: true,
                            position: 'outside',
                            formatter: '  {b}'
                        }
                    },
                    emphasis: {
                        shadowBlur: 10,
                        shadowOffsetX: 0,
                        shadowColor: 'rgba(0, 0, 0, 0.5)'
                    }
                },
                labelLine: {
                    show: true,
                    length: 10,
                    length2: 10
                }
            }
        ]
    };
    professionrate.setOption(option);
    window.addEventListener("resize", function () {
        professionrate.resize();
    });
}
function Line2(data) {
    /* 比例变化*/
    let changedetail = echarts.init(document.getElementById('changedetail'));
    let option = {
        tooltip: {
            trigger: 'axis',
            formatter: '{b}</br>{a}: {c}</br>{a1}: {c1}'
        },
        toolbox: {
            show: false,
            feature: {
                dataView: {show: true, readOnly: false},
                magicType: {show: true, type: ['line', 'bar']},
                restore: {show: true},
                saveAsImage: {show: true}
            }
        },
        legend: {
            data: ['AQI'],
            show: false
        },
        grid: {
            top: '18%',
            right: '5%',
            bottom: '8%',
            left: '5%',
            containLabel: true
        },
        xAxis: [
            {
                type: 'category',
                data: data['years'],
                splitLine: {
                    show: false,
                    lineStyle: {
                        color: '#3c4452'
                    }
                },
                axisTick: {
                    show: false
                },
                axisLabel: {
                    textStyle: {
                        color: "#fff"
                    },
                    lineStyle: {
                        color: '#519cff'
                    },
                    alignWithLabel: true,
                    interval: 0
                }
            }
        ],
        yAxis: [
            {
                type: 'value',
                name: 'AQI',
                nameTextStyle: {
                    color: '#fff'
                },
                interval: 50,
                max: 300,
                min: 0,
                splitLine: {
                    show: true,
                    lineStyle: {
                        color: '#23303f'
                    }
                },
                axisLine: {
                    show: false,
                    lineStyle: {
                        color: '#115372'
                    }
                },
                axisTick: {
                    show: false
                },
                axisLabel: {
                    textStyle: {
                        color: "#fff"
                    },
                    alignWithLabel: true,
                    interval: 0
                }
            }
        ],
        color: "yellow",
        series: [
            {
                name: 'AQI',
                type: 'bar',
                data: data['statu'],
                boundaryGap: '45%',
                barWidth: '40%',

                itemStyle: {
                    normal: {
                        color: function (params) {
                            var colorList = [
                                '#6bc0fb', '#7fec9d', '#fedd8b', '#ffa597', '#84e4dd',
                                '#4efd01', '#b69442', '#c77164', '#cf22bd'
                            ];
                            return colorList[params.dataIndex % colorList.length]
                        }, label: {
                            show: true,
                            position: 'top',
                            formatter: '{c}'
                        }
                    }
                }
            }
        ]
    };
    changedetail.setOption(option);
    window.addEventListener("resize", function () {
        changedetail.resize();
    });
}

function ex(params){
    params = params.replace(/'/g, '"');
    params = JSON.parse(params);
    return params
}
// 根据 value 获取颜色
function getColorByValue(value) {
    if (value >= 0 && value <= 50) {
        return '#00E400';
    } else if (value <= 100) {
        return '#FFFF00';
    } else if (value <= 150) {
        return '#FF7E00';
    } else if (value <= 200) {
        return '#FF0000';
    } else if (value <= 300) {
        return '#99004C';
    } else {
        return '#61380B';
    }
}

$(function statuMap() {
    let params = $("#params").val();
    params = ex(params);
    let city = params['map'];
    console.log(city)
    let data = Object.keys(city).map(key => {
        return {
            name: key,
            value: city[key],
            itemStyle: {
                normal: {
                    areaColor: getColorByValue(city[key]),
                    borderColor: '#8c8a8a'
                }
            }
        }
    });
    /* 地图 需要哪个省市的地图直接引用js 将下面的name以及mapType修改为对应省市名称*/
    let maps = echarts.init(document.getElementById('mapadd'));
    let option = {
        tooltip: {
            trigger: 'item',
            formatter: '{b}'
        },
        visualMap: {
            min: 0,
            max: 300,
            text: ['High', 'Low'],
            realtime: false,
            calculable: true,
            inRange: {
                color: ['#00E400', '#FFFF00', '#FF7E00', '#FF0000', '#99004C', '#61380B']  // 对应颜色范围
            },
            pieces: [
                {min: 0, max: 50, color: '#00E400'},
                {min: 51, max: 100, color: '#FFFF00'},
                {min: 101, max: 150, color: '#FF7E00'},
                {min: 151, max: 200, color: '#FF0000'},
                {min: 201, max: 300, color: '#99004C'},
                {min: 301, color: '#61380B'}
            ]
        },
        series: [{
            name: params['city_name'],
            type: 'map',
            mapType: params['city_name'],
            roam: false,
            top: '8%',
            zoom: 1.2,
            x: '25%',
            selectedMode: 'single',
            itemStyle: {
                normal: {
                    label: {
                        show: false,    // 这里true的话地图显示文字
                        textStyle: {
                            color: "#231816"
                        }
                    },
                    areaStyle: {color: '#B1D0EC'},
                    color: '#B1D0EC',
                    borderColor: '#dadfde'
                },
                emphasis: {
                    label: {
                        show: true,
                        textStyle: {
                            color: '#fa4f04'
                        }
                    },
                    areaStyle: {color: 'red'}
                }
            },
            data: data
        }]
    };
    maps.setOption(option);
    window.addEventListener("resize", function () {
        maps.resize();
    });
});

$(function (){
    let radarPie = $("#radarPie").val();
    let line = $("#line").val();
    radarPie = ex(radarPie);
    line = ex(line);
    console.log(line);
    console.log(radarPie);
    Radar(radarPie['radar'],radarPie['radarMax']);
    Pie1(radarPie['pollute']);
    Pie2(radarPie['aqiClass']);
    Line1(line);
    Line2(line);
});