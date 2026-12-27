"""Serve the app over http://127.0.0.1 for tests that write localStorage and then reload.
On file:// pages Chromium often loses a localStorage write made just before a reload; over http it doesn't."""
import functools, http.server, os, pathlib, socketserver, threading

def app_url():
    app = pathlib.Path(os.environ.get("APP", pathlib.Path(__file__).resolve().parent.parent / "index.html")).resolve()
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(app.parent)))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_address[1]}/{app.name}'
