// 左下
function yearAqi(aqi) {
    let charts = document.querySelector(".bar .chartB");
    let myChart = echarts.init(charts);
    // 声明颜色数组
    var myColor = ["#1089E7", "#F57474", "#56D0E3", "#F8B448", "#8B78F6", "#1089E7", "#F57474", "#56D0E3", "#F8B448", "#8B78F6"];
    let option = {
        tooltip: {
            trigger: 'axis',
            axisPointer: {
                type: 'shadow'
            }
        },
        // legend: {},
        grid: {
            top: "6%",
            left: "15%",
            right: "15%",
            bottom: "5%"
        },
        xAxis: {
            show: false
        },
        yAxis: [
            {
                type: "category",
                // 年份由后端按数据范围返回（当前 2015-2026），不再写死。
                data: aqi['years'],
                inverse: true,
                // 不显示y轴的线
                axisLine: {
                    show: false
                },
                // 不显示刻度
                axisTick: {
                    show: false
                },
                // 把刻度标签里面的文字颜色设置为白色
                axisLabel: {
                    color: "#fff"
                }
            },
            {
                show: true,
                data: aqi['max'],
                inverse: true,
                // 不显示y轴的线
                axisLine: {
                    show: false
                },
                // 不显示刻度
                axisTick: {
                    show: false
                },
                axisLabel: {
                    textStyle: {
                        fontSize: 12,
                        color: "#fff"
                    }
                }
            }
        ],
        series: [
            {
                name: "AQI均值",
                type: 'bar',
                // 柱子之间的距离
                barCategoryGap: 50,
                //柱子的宽度
                barWidth: 10,
                // 柱子设为圆角
                itemStyle: {
                    barBorderRadius: 20,
                    color: function (params) {
                        // console.log(params)
                        return myColor[params.dataIndex];
                    }
                },
                data: aqi['avg'],
                yAxisIndex: 0,
                // 图形上的文本标签
                label: {
                    normal: {
                        show: true,
                        // 图形内显示
                        position: "inside",
                        // 文字的显示格式
                        formatter: "{c}"
                    }
                },
            },
            {
                name: "AQI轻度污染阈值",
                type: "bar",
                barCategoryGap: 50,
                barWidth: 15,
                itemStyle: {
                    color: "none",
                    borderColor: "#00c1de",
                    borderWidth: 3,
                    barBorderRadius: 15
                },
                yAxisIndex: 1,
                data: [100, 100, 100, 100, 100, 100, 100, 100, 100, 100]
            }
        ]
    };
    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}

// 右中
function getRadar(radar) {
    // 基于准备好的dom，初始化echarts实例
    let myChart = echarts.init(document.querySelector(".radar .chart"));

    const color = ['#4A99FF', '#4BFFFC']; //线条边框颜色
    const legend = {
        //data，就是取得每个series里面的name属性。
        orient: 'vertical',
        icon: 'circle', //图例形状
        padding: 0,
        top: 10,
        right: 20,
        itemWidth: 10, //小圆点宽度
        itemHeight: 10, // 小圆点高度
        itemGap: 10, // 图例每项之间的间隔。[ default: 10 ]横向布局时为水平间隔，纵向布局时为纵向间隔。
        textStyle: {
            fontSize: 12,
            color: '#00E4FF',
        },
    };
    const tooltip = {
        show: true,
    };
    const indicator = [
        {
            name: 'CO',
            max: radar['max'][0],
            color: '#ffffff',
        },
        {
            name: 'NO2',
            max: radar['max'][1],
            color: '#ffffff',
        },
        {
            name: 'O3',
            max: radar['max'][2],
            color: '#ffffff',
        },
        {
            name: 'PM2.5',
            max: radar['max'][3],
            color: '#ffffff',
        },
        {
            name: 'PM10',
            max: radar['max'][4],
            color: '#ffffff',
        },
        {
            name: 'SO2',
            max: radar['max'][5],
            color: '#ffffff',
        },

    ];
    const dataArr = [
        {
            name: '综合',
            value: radar['avg'],
            //中和水平计算方法：20%*低碳状态+25%*排放趋势+10%*气候雄心+30%*GDP发展+15%*森林资源
            symbolSize: 8,
            symbol: 'circle',

            lineStyle: {
                width: 2,
            },
            areaStyle: {
                // 单项区域填充样式
                color: {
                    type: 'linear',
                    x: 0, //右
                    y: 0, //下
                    x2: 1, //左
                    y2: 1, //上
                    colorStops: [
                        {
                            offset: 0,
                            color: color[0],
                        },
                        {
                            offset: 0.5,
                            color: 'rgba(0,0,0,0)',
                        },
                        {
                            offset: 1,
                            color: color[0],
                        },
                    ],
                    global: false,
                },
                opacity: 1, // 区域透明度
            },
        },
    ];

    let option = {
        color,
        legend,
        tooltip,
        radar: {
            center: ['50%', '50%'], //圆心坐标距离左边和上边的距离
            radius: ['1%', '70%'], //内外半径，不写默认是75%
            startAngle: 90, //可以旋转图形
            shape: 'polygon',
            axisName: {
                color: '#ffffff',
                fontSize: 10,
            },
            indicator: indicator,
            splitArea: {
                show: true, //默认显示颜色分割区域，不需要显示
            },
            axisLine: {
                show: true, //是否显示十字交叉线
                //指向外圈文本的分隔线样式
                lineStyle: {
                    color: '#153269', //线条颜色
                },
            },
            axisLabel: {show: false},
            splitLine: {
                //雷达一圈圈
                show: true,
                lineStyle: {
                    type: 'solid',
                    color: '#113865', // 雷达一圈圈颜色分隔线颜色
                    width: 1, // 分隔线线宽
                },
            },
        },
        series: [
            {
                type: 'radar',
                data: dataArr,
            },
        ],
    };


    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}

// 右下
function getDegree(degree) {
    // 基于准备好的dom，初始化echarts实例
    let myChart = echarts.init(document.querySelector(".pie .chart"));
    let degree_sum = degree['best'] + degree['better'] + degree['mild'] + degree['middle'] + degree['severe'] + degree['serious'];
    const series = [
        {
            name: '优',
            value: degree['best']
        },
        {
            name: '良',
            value: degree['better']
        },
        {
            name: '轻度污染',
            value: degree['mild']
        },
        {
            name: '中度污染',
            value: degree['middle']
        },
        {
            name: '重度污染',
            value: degree['severe']
        },
        {
            name: '严重污染',
            value: degree['serious']
        }
    ];
    const color = [
        // setColor('#9fe8ff', '#66ccff'),
        // setColor('#fff7c0', '#ffec8c'),
        // setColor('#62ffdf', '#33ffbb'),
        // setColor('#ffd59f', '#ffab66'),
        // '#66ccff',
        // '#ffec8c',
        // '#33ffbb',
        // '#ffab66',
        // '#7cff33',
        // '#5470c6'
        'rgb(39,183,46)',
        'rgb(194,208,37)',
        'rgb(215,136,45)',
        'rgb(199,47,16)',
        'rgb(173,6,58)',
        'rgb(119,2,35)'
    ];
    function setColor(start, end) {
        return {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
                {
                    offset: 0,
                    color: start // 0% 处的颜色
                },
                {
                    offset: 1,
                    color: end // 100% 处的颜色
                }
            ]
        }
    }
    let option = {
        tooltip: {
            // trigger: 'item',
            // 格式化提示框内容，显示为百分比形式
            formatter: function (params) {
                console.log(params)
              return params.name + ': ' +  params.percent.toFixed(2) + "%";
            },
        },
        legend: {
            right: '1%',
            width: '10%',
            itemGap: 10,
            itemWidth: 14,
            itemHeight: 14,
            top: 'center',
            textStyle: {
                color: '#fff',
                rich: {
                    a: {
                        fontSize: 12,
                        padding: [1, 0, 0, 0],
                        width: 85
                    },
                    b: {
                        fontSize: 10,
                        width: 55
                    }
                }
            },
            data: series.map((o, i) => {
                o.itemStyle = {
                    color: color[i]
                }
                return o
            })
        },
        series: [
            {
                name: '城市污染',
                type: 'pie',
                radius: ['40%', '70%'],
                center: ['45%','50%'],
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
                        fontWeight: 'bold'
                    }
                },
                labelLine: {
                    show: false
                },
                data: series
            }
        ]
    };
    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}

// 中下
function getGeneral(general) {
    let charts = document.querySelector(".line .chart");
    let myChart = echarts.init(charts);
    let indicatorData = [
        {
            name: 'AQI',
            data: general.aqi,
        },
        {
            name: 'PM2.5',
            data: general['pm2_5'],
        },
        {
            name: 'PM10',
            data: general['pm10'],
        },
        {
            name: 'CO',
            data: general.co,
        },
        {
            name: 'NO2',
            data: general['no2'],
        },
        {
            name: 'O3',
            data: general['o3'],
        },
        {
            name: 'SO2',
            data: general['so2'],
        },
    ];

    let option = {
        tooltip: {
            trigger: 'axis'
        },
        legend: {
            data: indicatorData.map(item => item.name),
            textStyle: {
                color: '#4c9bfd'
            },
            right: '0',
            top: '2%'
        },
        grid: {
            top: '15%',
            left: '3%',
            right: '4%',
            bottom: '5%',
            show: true,
            borderColor: '#012f4a',
            containLabel: true
        },
        xAxis: {
            type: 'category',
            data: ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月'],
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
        color: ['#00f2f1', '#ed3f35', '#28a9ff', '#7dffc0', '#fedb5e', '#ff9f7f', '#af89d6'],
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

// map
(function () {
    let mapData = null, aqi = null, geoData;
    let radar, degree,general;
    // 使用Fetch API发起GET请求
    fetch('/get_data')
        .then(response => {
            // 检查请求是否成功
            if (!response.ok) {
                throw new Error('Network response was not ok');
            }
            // 解析JSON格式的响应数据
            return response.json();
        })
        .then(data => {
            console.log(data);  // 添加这行
            // 历年AQI排放量
            aqi = data.aqi;
            // map
            mapData = data.map;
            geoData = data.geo;
            // radar
            radar = data.radar;
            // degree
            degree = data.degree;
            general = data.general;
            ajaxMap(geoData, mapData);
            yearAqi(aqi);
            getRadar(radar);
            getDegree(degree);
            getGeneral(general);
        })
        .catch(error => {
            // 处理错误
            alert('Error: ' + error.message);
        });
})();

// line
(function () {
    $(".select").children("li").each(function() {
        $(this).click(function() {
            let selectedText = $(this).text();
            // 发送 Ajax 请求，使用 selectedText 作为数据
            $.ajax({
                url: 'get_aqi',
                method: 'GET',
                data: { year: selectedText },
                success: function(response) {
                    // 处理成功响应
                    // console.log(response.general);
                    getGeneral(response['general']);
                },
                error: function(error) {
                    // 处理错误
                    console.error(error);
                }
            });
        });
    });
})();


// 右上
(function () {
    let myscroll = document.getElementById("rank");
    let computedStyle = window.getComputedStyle(myscroll);
    let margintop = parseInt(computedStyle.getPropertyValue('margin-top'));
    let lis = myscroll.children;

    function startScroll() {
        timer = setInterval(function () {
            margintop -= 0.5;
            myscroll.style.marginTop = margintop + "px";
            if (margintop === -700) {
                myscroll.style.marginTop = 0;
                margintop = 0;
            }
        }, 30);
    }

    startScroll(); // 开始滚动
    for (let i = 0; i < lis.length; i++) {
        lis[i].onmouseover = function () {
            clearInterval(timer); // 鼠标悬停时清除定时器
        };
        lis[i].onmouseout = function () {
            startScroll(); // 鼠标移出时重新开始滚动
        };
    }
})();

(function (){
    // 获取id=index的div
    let index = document.getElementById("index");
    // 当index点击，跳转到 /页面
    index.onclick = function () {
        window.location.href = "/";
    }

})();
function kong(degree) {
    // 基于准备好的dom，初始化echarts实例
    let myChart = echarts.init(document.querySelector(".pie .chart"));

    const series = [
        {
            name: '优',
            value: degree['best']
        },
        {
            name: '良',
            value: degree['better']
        },
        {
            name: '轻度污染',
            value: degree['mild']
        },
        {
            name: '中度污染',
            value: degree['middle']
        },
        {
            name: '重度污染',
            value: degree['severe']
        },
        {
            name: '严重污染',
            value: degree['serious']
        }
    ]
    const color = [
        setColor('#9fe8ff', '#66ccff'),
        setColor('#fff7c0', '#ffec8c'),
        setColor('#62ffdf', '#33ffbb'),
        setColor('#ffd59f', '#ffab66'),
        '#7cff33',
        '#5470c6'
    ]
    const centerX = '40%'

    function setColor(start, end) {
        return {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
                {
                    offset: 0,
                    color: start // 0% 处的颜色
                },
                {
                    offset: 1,
                    color: end // 100% 处的颜色
                }
            ]
        }
    }

    let inter = null
    let timer = null
    let dataIndex = 0
    let countToNum = series
        .map(item => item.value)
        .reduce((prev, next) => {
            return prev + next
        }, 0)

    let oldAllRate = 0
    series.forEach((o, index) => {
        o.oldAllRate = oldAllRate.toFixed(1)
        if (index === series.length - 1) {
            o.rate = oldAllRate === 0 && o.value === 0 ? 0 : (100 - oldAllRate).toFixed(1)
        } else {
            o.rate = countToNum > 0 ? ((o.value / countToNum) * 100).toFixed(1) : 0
            oldAllRate += Number(o.rate)
        }
    })

    function setRing() {
        dataIndex = series.length
        clearInterval(inter)
        setPieData(100, 5, 100)
        timer = setTimeout(() => {
            setPieData(0, 5, 100)
            setCarousel()
        }, 2000)
    }

    function setCarousel(val = 0) {
        clearInterval(inter)
        dataIndex = val
        inter = setInterval(() => {
            if (dataIndex !== series.length) {
                setPieData(series[dataIndex].rate, dataIndex, series[dataIndex].oldAllRate)
                const i = dataIndex === series.length ? 0 : dataIndex
                const timeCar = setTimeout(() => {
                    setPieData(0, i, Number(series[i].oldAllRate))

                    const timeReset = setTimeout(() => {
                        setPieData(0, i, Number(series[i].rate) + Number(series[i].oldAllRate))
                        clearTimeout(timeReset)
                    }, 500)

                    clearTimeout(timeCar)
                }, 2000)
            }
            if (dataIndex === series.length) {
                setPieData(0, 0, 100)
                setRing()
            } else {
                dataIndex++
            }
        }, 3000)
    }

    function setPieData(v, i, start) {
        myChart.setOption({
            series: [
                {
                    data: series
                },
                {
                    startAngle: 90 - start * 3.6,
                    clockwise: true,
                    data: [
                        {
                            value: v,
                            name: '',
                            // animationTypeUpdate: 'expansion',
                            itemStyle: {
                                color: color[i]
                            }
                        },
                        {
                            value: 100 - v,
                            name: '',
                            itemStyle: {
                                color: 'rgba(0,0,0,0)'
                            }
                        }
                    ]
                }
            ]
        })
    }

    setCarousel()

    option = {
        // backgroundColor: '#033c76',
        fontSize: 16,
        tooltip: {
            trigger: 'item',
            textStyle: {
                color: '#fff'
            },
            backgroundColor: 'rgba(16, 32, 40, 0.88)',
            borderRadius: 4,
            borderColor: '#20749e',
            formatter: params => {
                return params.marker + params.name + ': ' + params.value
            }
        },
        legend: {
            right: '-1%',
            width: '10%',
            itemGap: 10,
            itemWidth: 14,
            itemHeight: 14,
            top: 'center',
            textStyle: {
                color: '#fff',
                rich: {
                    a: {
                        fontSize: 12,
                        padding: [1, 0, 0, 0],
                        width: 85
                    },
                    b: {
                        fontSize: 10,
                        width: 55
                    }
                }
            },
            data: series.map((o, i) => {
                o.itemStyle = {
                    color: color[i]
                }
                return o
            })
        },
        series: [
            {
                type: 'pie',
                hoverAnimation: false,
                color: color,
                center: [centerX, '50%'],
                radius: ['43%', '70%'],
                startAngle: 90,
                avoidLabelOverlap: false,
                label: null,
                emphasis: null,
                labelLine: null,
                itemStyle: {
                    borderWidth: 5, // 间距的宽度
                    borderColor: 'rgba(0, 0, 0, 0.6)' //背景色
                },
                data: series
            },
            {
                type: 'pie',
                clockWise: true,
                hoverAnimation: false,
                center: [centerX, '50%'],
                radius: ['75%', '80%'],
                startAngle: 90,
                label: null,
                emphasis: null,
                labelLine: null,
                data: [
                    {
                        value: 0,
                        name: ''
                    },
                    {
                        value: 100,
                        name: '',
                        itemStyle: {
                            color: 'rgba(0,0,0,0)'
                        }
                    }
                ]
            }
        ]
    };
    myChart.setOption(option);
    window.addEventListener("resize", function () {
        myChart.resize();
    });
}


