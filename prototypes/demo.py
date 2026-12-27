import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


app = sys.argv[1] if len(sys.argv) > 1 else "test"
ports = {"test": 18743, "test2": 18744, "test3": 18745, "test4": 18746}


class Demo(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/':
            self.send_error(404)
            return
        body = b"""<!doctype html><meta name="viewport" content="width=device-width">
<title>Burrow</title>
<style>body{background:#163831;color:#fff8dd;font:120% system-ui;margin:15vw 8vw}
h1{font-size:clamp(36px,7vw,100px);letter-spacing:-.06em;margin:0}
p{color:#ace4be}</style>
<h1>Hello from Burrow</h1><p>test.example.com &middot; Served from a Mac via Cloudflare Tunnel</p>"""
        if app == "test2":
            body = body.replace(b'Hello from Burrow', b'Hello from the second app').replace(
                b'test.example.com', b'test2.example.com').replace(b'#163831', b'#283262')
        elif app == "test3":
            body = body.replace(b'Hello from Burrow', b'Hello from the third app').replace(
                b'test.example.com', b'test3.example.com').replace(b'#163831', b'#55243d')
        elif app == "test4":
            body = body.replace(b'Hello from Burrow', b'Hello from the fourth app').replace(
                b'test.example.com', b'test4.example.com').replace(b'#163831', b'#342452')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


ThreadingHTTPServer(('127.0.0.1', ports[app]), Demo).serve_forever()
