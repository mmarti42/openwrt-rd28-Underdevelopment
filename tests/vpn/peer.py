import http.server
import json
import ssl
import subprocess as sp
import threading
import time
from pathlib import Path


def serve(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()


class Echo(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.client_address[0].encode())

    def log_message(self, *a):
        pass


pem = sp.check_output(["sing-box", "generate", "tls-keypair", "test.example"])
Path("/tmp/cert.pem").write_bytes(pem)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("/tmp/cert.pem")
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 9443), Echo)
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
serve(srv)
serve(http.server.ThreadingHTTPServer(("0.0.0.0", 8908), Echo))
key, pub = [
    s.split()[-1]
    for s in sp.check_output(["sing-box", "generate", "reality-keypair"])
    .decode()
    .splitlines()
    if s
]
uuid = "bbbbbbbb-1111-4444-8888-222222222222"
link = (
    "vless://"
    + uuid
    + "@127.0.0.1:8943?type=tcp&security=reality&flow=xtls-rprx-vision&pbk="
    + pub
    + "&fp=chrome&sni=test.example&sid=1234#Loopback"
)
cfg = {
    "inbounds": [
        {
            "type": "vless",
            "listen": "127.0.0.1",
            "listen_port": 8943,
            "users": [{"uuid": uuid, "flow": "xtls-rprx-vision"}],
            "tls": {
                "enabled": True,
                "server_name": "test.example",
                "reality": {
                    "enabled": True,
                    "private_key": key,
                    "short_id": ["1234"],
                    "handshake": {"server": "127.0.0.1", "server_port": 9443},
                },
            },
        }
    ],
    "outbounds": [{"type": "direct", "inet4_bind_address": "127.0.0.2"}],
}
Path("/tmp/server.json").write_text(json.dumps(cfg))
server = sp.Popen(["sing-box", "run", "-c", "/tmp/server.json"])
Path("/tmp/public").write_text(link)
Path("/tmp/vless.pid").write_text(str(server.pid))
server.wait()
time.sleep(600)
