import argparse, fcntl, json, math, os, pathlib, select, struct, termios, threading, time, tty
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HEADER=bytes.fromhex('aa ff 03 00')
TAIL=bytes.fromhex('55 cc')
def signal(n):
    return (n & 32767) * (1 if n & 32768 else -1)
def frames(buf, chunk):
    buf.extend(chunk)
    while True:
        i=buf.find(HEADER)
        if i<0:
            if len(buf)>3: del buf[:-3]
            return
        if i: del buf[:i]
        if len(buf)<30: return
        if buf[28:30]!=TAIL:
            del buf[0]
            continue
        targets=[]
        for slot,(x,y,v,res) in enumerate(struct.iter_unpack('<HHHH',buf[4:28]),1):
            if not (x or y or v or res): continue
            x,y,v=signal(x),signal(y),signal(v)
            targets.append(dict(slot=slot,x_mm=x,y_mm=y,speed_cm_s=v,
                                distance_mm=round(math.hypot(x,y)),resolution_mm=res))
        del buf[:30]
        yield targets

def uart(device,baud):
    fd=os.open(device,os.O_RDONLY|os.O_NOCTTY|os.O_NONBLOCK)
    try:
        tty.setraw(fd)
        a=bytearray(44)
        fcntl.ioctl(fd,0x802c542a,a,True)
        cf=struct.unpack_from('=I',a,8)[0]
        struct.pack_into('=I',a,8,(cf & ~(0x100f|0x80000000))|0x1000|termios.CLOCAL|termios.CREAD)
        struct.pack_into('=II',a,36,baud,baud)
        fcntl.ioctl(fd,0x402c542b,a)
        return fd
    except BaseException:
        os.close(fd)
        raise

class State:
    def __init__(self):
        self.lock=threading.Lock()
        self.last=None
        self.targets=[]
        self.count=0
        self.port_open=False
    def snapshot(self):
        with self.lock:
            age=None if self.last is None else round(time.monotonic()-self.last,2)
            live=self.port_open and age is not None and age<2
            return dict(live=live,age_s=age,frames=self.count,targets=self.targets if live else [])

def acquire(args,state):
    while True:
        fd=None
        try:
            fd=uart(args.device,args.baud)
            with state.lock: state.port_open=True
            buffer=bytearray()
            while True:
                if not select.select([fd],[],[],1)[0]: continue
                chunk=os.read(fd,4096)
                if not chunk: raise OSError('UART closed')
                for targets in frames(buffer,chunk):
                    with state.lock:
                        state.targets=targets
                        state.last=time.monotonic()
                        state.count+=1
        except OSError:
            with state.lock: state.port_open=False
            time.sleep(2)
        finally:
            if fd is not None: os.close(fd)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--version', action='version', version='pi-radar ' + pathlib.Path(__file__).with_name('VERSION').read_text(encoding='ascii').strip())
    parser.add_argument('--bind',default='0.0.0.0')
    parser.add_argument('--port',type=int,default=8080)
    parser.add_argument('--device',default='/dev/serial0')
    parser.add_argument('--baud',type=int,default=256000)
    args=parser.parse_args()
    state=State()
    page=pathlib.Path(__file__).with_name('index.html').read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path=urlsplit(self.path).path
            if path=='/':
                body,kind=page,'text/html; charset=utf-8'
            elif path=='/api/live':
                body,kind=json.dumps(state.snapshot()).encode(),'application/json'
            else:
                self.send_error(404); return
            self.send_response(200)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self,*args): pass
    threading.Thread(target=acquire,args=(args,state),daemon=True).start()
    ThreadingHTTPServer((args.bind,args.port),Handler).serve_forever()
if __name__=='__main__':
    main()
