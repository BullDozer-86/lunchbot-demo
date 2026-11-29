import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from orderbook import OrderBook, OrderError, parse_intent

BOOK = OrderBook()


class Handler(BaseHTTPRequestHandler):
    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path.startswith("/orders/"):
            try:
                self._json(200, BOOK.get(path.rsplit("/", 1)[-1]).as_dict())
            except OrderError as exc:
                self._json(404, {"error": exc.code, "message": str(exc)})
            return
        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "bad_json"})
            return
        try:
            if path == "/max/webhook":  # MAX text message -> order
                intent = parse_intent(payload.get("text", ""))
                if intent is None:
                    self._json(422, {"error": "no_intent"})
                    return
                order = BOOK.create(intent["lunchId"], intent["guest"])
            elif path == "/orders":
                order = BOOK.create(payload["lunchId"], payload["guest"])
            else:
                self._json(404, {"error": "not_found"})
                return
        except KeyError as exc:
            self._json(422, {"error": "missing_field", "field": str(exc)})
        except OrderError as exc:
            self._json(409, {"error": exc.code, "message": str(exc)})
        else:
            self._json(201, order.as_dict())

    def log_message(self, fmt: str, *args) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    print("listening on 127.0.0.1:8099")
    ThreadingHTTPServer(("127.0.0.1", 8099), Handler).serve_forever()