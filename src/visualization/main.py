import os

from flask import Flask, render_template, jsonify, request, abort
from werkzeug.middleware.proxy_fix import ProxyFix
from dao.mainService import *
from Public import isSupportedRegion
from flask_cors import CORS

from api.dashboard import dashboard_bp, service as dashboard_service
from api.prediction import prediction_bp
from api.kmeans import kmeans_bp

app = Flask(__name__, static_folder="templates", static_url_path='')
# 公网隧道 / 反向代理下，信任代理传入的 X-Forwarded-Proto、X-Forwarded-Host，
# 让重定向保留原始 https 域名；同时允许 /api/x 与 /api/x/ 两种写法，
# 避免 308 跳转（隧道下 Location 会退回 http，被浏览器按 Mixed Content 拦截 AJAX）。
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.url_map.strict_slashes = False
CORS(app)  # 启用 CORS
app.register_blueprint(dashboard_bp)
app.register_blueprint(prediction_bp)
app.register_blueprint(kmeans_bp)

# 原有页面依赖这些对象；放到模块级，保证 flask run / 测试客户端也能工作
chinaMap = ChinaMap()
cityCompare = CityCompare()
chinaCity = ChinaCity()
todayInfo = TodayInfo()


@app.route('/favicon.ico')
def favicon():
    # 避免每个页面都产生一条 favicon 404 日志
    return '', 204


@app.route('/')
def index():
    return render_template("index.html")


@app.route('/dashboard')
def dashboard():
    return render_template("view/dashboard.html")


@app.route('/api/health')
def api_health():
    return jsonify(dashboard_service.health())


@app.route('/chinaMap')
def chinaMapHtml():
    dictData = chinaMap.getChinaMap()
    return render_template("view/chinaMap.html", parameter=dictData)


@app.route('/get_data')
def get_data():
    data = chinaMap.ajaxChinaMap()
    return jsonify(data)


@app.route('/get_aqi')
def get_aqi():
    year = request.args.get('year')
    aqi = chinaMap.getAqi(year)
    return jsonify(aqi)


@app.route('/cityCompare')
def cityCompareHtml():
    # 默认查询区间固定为 2025-01-01 ~ 2025-12-22
    start_date = "2025-01-01"
    end_date = "2025-12-22"
    return render_template("view/cityCompare.html",
                           start_date=start_date,
                           end_date=end_date)


@app.route('/post_city', methods=['POST'])
def post_city():
    # 获取表单数据
    city1 = request.form.get('city1')
    city2 = request.form.get('city2')
    date1 = request.form.get('date1')
    date2 = request.form.get('date2')
    dataType = request.form.get('dataType')
    # 现在您可以使用这些数据进行进一步的处理，比如调用getCityCompare函数
    dictData = cityCompare.getCityLine(city1, city2, date1, date2, dataType)
    return jsonify(dictData)


@app.route('/analPred')
def analPredHtml():
    return render_template("view/dataPredict.html")


@app.route('/kmeans')
def kmeansHtml():
    return render_template("view/kmeans.html")


@app.route('/seasonCompare')
def seasonCompareHtml():
    return render_template("view/seasonCompare.html")


@app.route('/today')
def today():
    city = request.args.get('city')
    return render_template("view/today.html", parameter=todayInfo.getInfo(city))


@app.route('/chinaCity/<city_name>')
def chinaCityPage(city_name):
    if not isSupportedRegion(city_name):
        abort(404)
    dictData = chinaCity.getChinaCity(city_name)
    dictData["radarPie"] = chinaCity.getStatuInfo(city_name)
    dictData["line"] = chinaCity.getStatuLine(city_name)
    # 快照类图表取最新一天，趋势类图表取全时段年均值，页面上标注口径
    latest = getLatestDate()
    data_date = latest.strftime("%Y-%m-%d") if latest else ""
    hist = dictData.get("line") or {}
    hist_years = hist.get("years") or []
    hist_start = "2021-01-01"
    if hist_years:
        hist_start = "%d-01-01" % int(str(hist_years[0]).replace("年", ""))
    return render_template("view/chinaCity.html", parameter=dictData,
                           data_date=data_date,
                           hist_start=hist_start)


if __name__ == '__main__':
    app.run(host=os.getenv("AQI_HOST", "127.0.0.1"),
            port=int(os.getenv("AQI_PORT", "5000")),
            debug=os.getenv("AQI_DEBUG", "0") == "1")
