import http.server
import os

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_PUT(self):
        length = int(self.headers['Content-Length'])
        data = self.rfile.read(length)
        path = self.translate_path(self.path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)
        self.send_response(200)
        self.end_headers()
        print(f"Saved: {self.path}")

    def log_message(self, format, *args):
        print(f"[{self.address_string()}] {format % args}")

print("Server running at http://localhost:8000")
print("Open: http://localhost:8000/calendar.html")
http.server.HTTPServer(('', 8000), Handler).serve_forever()