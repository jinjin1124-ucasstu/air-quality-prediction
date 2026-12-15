class DashboardError(Exception):
    status_code = 400
    code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class YearOutOfRange(DashboardError):
    status_code = 400
    code = 4001


class CityNotFound(DashboardError):
    status_code = 404
    code = 4041


class DatabaseUnavailable(DashboardError):
    status_code = 503
    code = 5031
