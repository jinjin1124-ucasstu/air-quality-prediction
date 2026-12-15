"""本地私有配置。

这个文件用于存放不适合写进公开代码的凭据，修改后重启 Flask 生效。
环境变量优先级更高：设置了 QWEATHER_API_KEY 时会覆盖这里的值。
"""

QWEATHER_API_HOST = "p32vhhp7ym.re.qweatherapi.com"
QWEATHER_API_KEY = "829657dbf2e94e4ca1f3c0d1b11db840"
