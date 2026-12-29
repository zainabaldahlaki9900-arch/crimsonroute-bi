"""Run with python run_crimson.py; open http://127.0.0.1:8765."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from crimson_engine import Route, RoutePortfolio, DecisionEngine
import json
import webbrowser

WEB = Path(__file__).resolve().parent / "web"

class CrimsonHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)

    def send_json(self, data, code=200):
        payload = json.dumps(data, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/api/health":
            self.send_json({"engine": "python"})
        else:
            super().do_GET()

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length < 1 or length > 2_000_000:
                raise ValueError("Invalid request size")
            data = json.loads(self.rfile.read(length))
            if self.path == "/api/report":
                portfolio = RoutePortfolio(data["records"])
                result = DecisionEngine.report(portfolio,
                    data.get("fuel_change", 0), data.get("revenue_change", 0))
                self.send_json(result)
            elif self.path == "/api/validate":
                route = Route.from_dict(data)
                self.send_json({"valid": True, "route": route.as_dict()})
            else:
                self.send_json({"error": "Unknown endpoint"}, 404)
        except (ValueError, TypeError, KeyError, OverflowError) as error:
            self.send_json({"error": str(error)}, 400)

if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8765), CrimsonHandler)
    print("CrimsonRoute BI (Python server): http://127.0.0.1:8765")
    webbrowser.open("http://127.0.0.1:8765")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
