import threading

import pymysql

from config.settings import settings


class Jdbc:
    host = settings.db_host  # 本地
    port = settings.db_port
    user = settings.db_user  # 用户名
    password = settings.db_password  # 密码
    cursor = None
    connect = None

    # 需要传入一个数据库名
    def __init__(self, database=None):
        self.database = database or settings.db_name
        # Flask 开发服务器默认多线程；原实现共享同一个 cursor，
        # 并发请求时会互相打断，甚至把连接用坏。这里串行化访问并在
        # 连接失效时自动重连。
        self._lock = threading.RLock()
        self._open()

    def _open(self):
        self.connect = pymysql.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            database=self.database,
            charset=settings.db_charset,
            connect_timeout=settings.db_connect_timeout,
            read_timeout=settings.db_read_timeout,
            autocommit=False,
        )
        # 创建游标对象
        self.cursor = self.connect.cursor()

    def _close(self):
        try:
            if self.cursor is not None:
                self.cursor.close()
        except Exception:
            pass
        try:
            if self.connect is not None:
                self.connect.close()
        except Exception:
            pass
        self.cursor = None
        self.connect = None

    def _reconnect(self):
        self._close()
        self._open()

    def _ensure_connection(self):
        if self.connect is None or not getattr(self.connect, "open", False):
            self._reconnect()
            return
        try:
            self.connect.ping(reconnect=False)
        except pymysql.err.Error:
            # 连接已被 MySQL 关闭 / 超时
            self._reconnect()

    def _execute(self, sql, params):
        """执行 SQL；连接失效时重连并重试一次。调用方需持有 _lock。"""
        self._ensure_connection()
        try:
            self.cursor.execute(sql, params)
        except pymysql.err.Error as exc:
            message = str(exc)
            connection_lost = isinstance(
                exc, (pymysql.err.OperationalError, pymysql.err.InterfaceError)
            ) or "Already closed" in message
            if not connection_lost:
                raise
            # 连接或游标在查询前被关闭：重建连接后重试一次
            self._reconnect()
            self.cursor.execute(sql, params)

    # insert的封装，只针对于，表的主键id是自增长的
    def doInsert(self, sql, *params):
        result = None
        with self._lock:
            try:
                self._execute(sql, params)
                self.connect.commit()
                result = self.cursor.rowcount
                # print(f"insert %d successful" % result)
            except Exception as e:
                print(e)
        return result

    # 封装更新，删除和插入（其中插入语句的主键id是不自动增长,这个id就需要后台自己生成）
    def doAlter(self, sql, *params):
        result = None
        with self._lock:
            try:
                self._execute(sql, params)
                self.connect.commit()
                result = self.cursor.rowcount
                # print(f"effect %d sentence" % result)
            except Exception as e:
                print(e)
        return result

    # 查询返回一个实体类对象
    def selectOne(self, Object, sql, *params):
        with self._lock:
            try:
                self._execute(sql, params)
                result = self.cursor.fetchone()
                if result is None:
                    return None
                if Object is None:
                    return result
                obj_instance = Object()
                # 获取查询结果的列名
                column_names = [column[0] for column in self.cursor.description]
                for column_name, value in zip(column_names, result):
                    setattr(obj_instance, column_name, value)
                return obj_instance
            except Exception as e:
                print(e)
                return None

    def selectList(self, Object, sql, *params):
        dataList = []
        with self._lock:
            try:
                self._execute(sql, params)
                result = self.cursor.fetchall()
                if Object is None:
                    return result
                # 获取查询结果的列名
                column_names = [column[0] for column in self.cursor.description]
                # 将查询结果转换为对象列表
                for row in result:
                    obj_instance = Object()
                    for column_name, value in zip(column_names, row):
                        setattr(obj_instance, column_name, value)
                    dataList.append(obj_instance)
            except Exception as e:
                print(e)
            return dataList

    def getColNames(self):
        # 获取查询结果的列名
        column_names = [column[0] for column in self.cursor.description]
        return column_names

    def __del__(self):
        # 关闭游标和连接（连接可能创建失败，需容错）
        self._close()
        # print("end...")
