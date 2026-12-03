import argparse
import csv
import io
import json
import math
import mimetypes
import statistics
import sys
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from lab.science import analyze


ROOT = Path(__file__).resolve().parent
MAX_BODY_BYTES = 2 * 1024 * 1024
MIN_POINTS = 60
MAX_POINTS = 3000


class InputError(ValueError):
    pass


def parse_csv(source):
    if not isinstance(source, str) or not source.strip():
        raise InputError("Пришлите CSV с колонками time и flux.")
    reader = csv.DictReader(io.StringIO(source.lstrip("\ufeff"), newline=""), strict=True)
    headers = reader.fieldnames or []
    headers = [item.strip().lower() for item in headers]
    if len(set(headers)) != len(headers) or not {"time", "flux"}.issubset(headers):
        raise InputError("Заголовок должен содержать колонки time и flux через запятую.")
    reader.fieldnames = headers
    points = []
    try:
        for row in reader:
            if len(points) >= MAX_POINTS:
                raise InputError("Можно загрузить до 3000 наблюдений за один раз.")
            try:
                time = float(row["time"])
                flux = float(row["flux"])
            except (ValueError, TypeError):
                raise InputError(f"Строка {reader.line_num}. Проверьте числовые значения time и flux.")
            if None in row or not math.isfinite(time) or abs(time) > 1e8 or not math.isfinite(flux) or flux <= 0:
                raise InputError(f"Строка {reader.line_num}. Нужны время в днях и конечный положительный поток.")
            points.append([time, flux])
    except csv.Error as exc:
        raise InputError(f"Ошибка формата CSV в строке {reader.line_num}.") from exc
    if len(points) < MIN_POINTS:
        raise InputError("Для анализа нужно не менее 60 наблюдений.")
    points.sort(key=lambda point: point[0])
    if any(a[0] == b[0] for a, b in zip(points, points[1:])):
        raise InputError("Время каждого наблюдения должно быть уникальным.")
    if all(point[1] == points[0][1] for point in points):
        raise InputError("Все значения flux одинаковы. Для поиска нужны изменения блеска.")
    median = statistics.median(point[1] for point in points)
    if not math.isfinite(median) or any(not (0 < point[1] / median <= 1e8) for point in points):
        raise InputError("Разброс значений flux слишком велик для нормировки.")
    return [[time, flux / median] for time, flux in points]


def period_range(body):
    values = [body.get("min_period", 0.7), body.get("max_period", 5.5)]
    if any(type(value) not in (int, float) or not 0.05 <= value <= 1000 for value in values):
        raise InputError("Периоды должны быть числами от 0,05 до 1000 суток.")
    if values[0] >= values[1]:
        raise InputError("Начало диапазона должно быть меньше его конца.")
    return values


class Workbench:
    def __init__(self, catalog_path):
        self.catalog = catalog_path.read_bytes()
        dataset = json.loads(self.catalog)
        self.stars = {star["id"]: star for star in dataset["stars"]}
        if not self.stars or len(self.stars) != len(dataset["stars"]):
            raise ValueError("Каталог должен содержать звёзды с уникальными ID.")
        self.sample = (ROOT / "data" / "kepler" / "hat-p-7-q1.csv").read_bytes()
        study = json.loads((ROOT / "data" / "recovery.json").read_bytes())
        self.recovery = {key: value for key, value in study.items() if key != "records"}
        self.workers = threading.BoundedSemaphore(2)

    def calculate(self, route, body):
        if not isinstance(body, dict):
            raise InputError("Ожидается объект JSON.")
        lower, upper = period_range(body)
        if route == "/api/import":
            points = parse_csv(body.get("csv"))
            if lower >= points[-1][0] - points[0][0]:
                raise InputError("Нижняя граница периода должна быть короче наблюдаемого интервала.")
            return dict(id="CSV", truth=None, probability=None, true_period_days=None,
                        points=points, **analyze(points, lower, upper))
        star_id = body.get("star_id")
        if not isinstance(star_id, str) or star_id not in self.stars:
            raise InputError("Звезда с таким идентификатором отсутствует в каталоге.")
        return analyze(self.stars[star_id]["points"], lower, upper)


class Handler(BaseHTTPRequestHandler):
    server_version = "TransitLab/1"

    def __init__(self, *args, workbench, **kwargs):
        self.workbench = workbench
        super().__init__(*args, **kwargs)

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def reply(self, code, body, mime, **headers):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def as_json(self, code, data, **headers):
        self.reply(code, json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8"),
                   "application/json; charset=utf-8", **headers)

    def do_GET(self):
        route = unquote(urlsplit(self.path).path)
        if route == "/api/catalog":
            return self.reply(200, self.workbench.catalog, "application/json; charset=utf-8")
        if route == "/api/recovery":
            return self.as_json(200, self.workbench.recovery)
        if route == "/api/sample.csv":
            return self.reply(200, self.workbench.sample, "text/csv; charset=utf-8",
                              **{"Content-Disposition": 'attachment; filename="hat-p-7-q1.csv"'})
        if route == "/api/health":
            return self.as_json(200, {"status": "ok", "stars": len(self.workbench.stars)})
        if route in ("/api/analyze", "/api/import"):
            return self.as_json(405, {"error": "Используйте POST."}, Allow="POST")
        web = ROOT / "web"
        try:
            path = (web / (route.lstrip("/") or "index.html")).resolve()
            if not path.is_relative_to(web) or not path.is_file():
                return self.as_json(404, {"error": "Страница не найдена."})
            content = path.read_bytes()
        except (OSError, ValueError):
            return self.as_json(404, {"error": "Страница не найдена."})
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix == ".js":
            mime = "application/javascript"
        self.reply(200, content, mime)

    def do_POST(self):
        route = urlsplit(self.path).path
        if route not in ("/api/analyze", "/api/import"):
            return self.as_json(404, {"error": "Маршрут не найден."})
        if self.headers.get_content_type() != "application/json":
            return self.as_json(415, {"error": "Ожидается Content-Type application/json."})
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.as_json(411, {"error": "Нужна длина тела запроса."})
        if not 0 < length <= MAX_BODY_BYTES:
            return self.as_json(413, {"error": "Допустимый размер запроса до 2 МиБ."})
        if not self.workbench.workers.acquire(blocking=False):
            return self.as_json(429, {"error": "Оба расчёта заняты. Повторите через несколько секунд."},
                                **{"Retry-After": "2"})
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            result = self.workbench.calculate(route, body)
            self.as_json(200, result)
        except (ValueError, csv.Error, OverflowError) as exc:
            self.as_json(400, {"error": str(exc)})
        finally:
            self.workbench.workers.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--catalog", type=Path, default=ROOT / "data" / "catalog.json")
    args = parser.parse_args()
    try:
        app = Workbench(args.catalog)
        with ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, workbench=app)) as server:
            print(f"TransitLab: http://127.0.0.1:{server.server_port}  (Ctrl+C to stop)", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"TransitLab: {exc}")


if __name__ == "__main__":
    main()
