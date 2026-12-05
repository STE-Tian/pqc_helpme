"""Local-only static UI and bounded same-origin reverse proxy."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import socket,select

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs): super().__init__(*args,directory="dist",**kwargs)
    def do_GET(self):
        if self.path.startswith('/ws/'):
            upstream=socket.create_connection(('api',8000),timeout=10)
            upstream.sendall(('GET '+self.path+' HTTP/1.1\r\n'+''.join(k+': '+v+'\r\n' for k,v in self.headers.items())+'\r\n').encode())
            try:
                while True:
                    ready,_,_=select.select([upstream,self.connection],[],[],30)
                    if not ready: break
                    for sock in ready:
                        payload=sock.recv(65536)
                        if not payload: return
                        (self.connection if sock is upstream else upstream).sendall(payload)
            finally: upstream.close(); self.close_connection=True
        elif self.path.startswith('/api/') or self.path in ('/healthz','/readyz'): self.proxy()
        else: super().do_GET()
    def do_POST(self):
        if not self.path.startswith('/api/'): self.send_error(404); return
        self.proxy()
    def proxy(self):
        length=int(self.headers.get('Content-Length','0'))
        if length>1048576: self.send_error(413); return
        headers={k:v for k,v in self.headers.items() if k.lower() not in ('host','connection','transfer-encoding')}
        req=Request('http://api:8000'+self.path,data=self.rfile.read(length) if self.command=='POST' else None,headers=headers,method=self.command)
        try:
            try: response=urlopen(req,timeout=40)
            except HTTPError as e: response=e
            body=response.read(); self.send_response(response.status)
            for k,v in response.headers.items():
                if k.lower() not in ('connection','transfer-encoding','content-length'): self.send_header(k,v)
            self.send_header('Content-Length',str(len(body))); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(body)
        except OSError: self.send_error(502,'API unavailable')
    def log_message(self,fmt,*args): pass

ThreadingHTTPServer(('0.0.0.0',8080),Handler).serve_forever()
