import argparse, fcntl, json, math, os, pathlib, select, struct, termios, threading, time, tty
from http.server import BaseHTTPRequestHandler
from authority import allowed, configured, same_origin
from http_limits import LimitedHandler, LimitedServer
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
            return dict(status=("disconnected" if not self.port_open else "waiting" if age is None else "stale" if not live else "motion" if self.targets else "quiet"),live=live,age_s=age,frames=self.count,targets=self.targets if live else [])

def acquire(args,state):
    while True:
        fd=None
        try:
            fd=uart(args.device,args.baud)
            with state.lock: state.port_open=True; state.last=None; state.targets=[]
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
    parser.add_argument('--rear-device',default='/dev/ttyAMA3')
    parser.add_argument('--settings',type=pathlib.Path,default=pathlib.Path.home()/'.config/pi-radar/dual.json')
    parser.add_argument('--origin',default=os.getenv('RADAR_ORIGIN') or None, help='Additional dashboard HTTP origin for reads and writes')
    parser.add_argument('--mqtt-admin-port', type=int, help='Enable local MQTT setup on this loopback port')
    args=parser.parse_args()
    if args.mqtt_admin_port is not None and (
            not 1 <= args.mqtt_admin_port <= 65535 or args.mqtt_admin_port == args.port):
        parser.error('Choose a separate MQTT admin port between 1 and 65535')
    try:
        custom = configured(args.origin, args.port)
    except ValueError:
        parser.error('Use an HTTP hostname with the dashboard port and no path')
    from dual import Rear
    rear=Rear(args.rear_device,args.baud,args.settings,front_device=args.device)

    state=State()
    page=pathlib.Path(__file__).with_name('index.html').read_bytes()
    client = None
    if args.mqtt_admin_port:
        from mqtt_admin import Access
        from mqtt_publisher import Client, handle_login
        client = Client(f"http://127.0.0.1:{args.mqtt_admin_port}/api/dual")
        access = Access()
        if not access.enabled:
            print('MQTT administration unavailable. Check private state directory permissions.', flush=True)
        panel = pathlib.Path(__file__).with_name('mqtt_panel.html').read_bytes()
        panel = panel.replace(b'{{ADMIN_PORT}}', str(args.mqtt_admin_port).encode())
        page = page.replace(b'<!-- Home Assistant -->', panel)

    class Handler(LimitedHandler, BaseHTTPRequestHandler):
        def parse_request(self):
            if not super().parse_request():
                return False
            if (not allowed(self.headers, self.connection.getsockname(), custom, self.server.admin)
                    or not self.path.startswith('/') or self.path.startswith('//')):
                self.reply(403,{})
                return False
            if self.command == 'POST' and not same_origin(self.headers):
                self.reply(403,{})
                return False
            return True
        def reply(self,status,body):
            body=json.dumps(body).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):
            if client and self.path in ('/api/mqtt-connect', '/api/mqtt-disconnect', '/api/mqtt-forget', '/api/mqtt-resume'):
                if not self.server.admin or not access.allows(self.headers):
                    return self.reply(403, {})
                return handle_login(self, client)
            if self.path!='/api/config': return self.reply(404,{})
            if self.headers.get_content_type()!='application/json':return self.reply(415,{})
            self.connection.settimeout(2)
            try:
                size=int(self.headers.get('Content-Length',''))
                if not 1<=size<=128:raise ValueError()
                val=json.loads(self.rfile.read(size))
                if type(val)!=dict or set(val)!={'dual_enabled'} or type(val['dual_enabled'])!=bool:raise ValueError()
            except (ValueError,OSError):return self.reply(400,{})
            try: rear.set_enabled(val['dual_enabled'])
            except ValueError:return self.reply(409,{'error':'Choose separate front and rear UARTs'})
            except OSError:return self.reply(500,{})
            return self.reply(200,{'dual_enabled':rear.enabled()})
        def do_GET(self):
            path=urlsplit(self.path).path
            if path=='/':
                body,kind=page,'text/html; charset=utf-8'
            elif client and path == '/api/mqtt-config':
                if not self.server.admin:
                    return self.reply(200, {'admin': False})
                if not access.enabled:
                    return self.reply(200, {'admin': False, 'disabled': True})
                if not access.allows(self.headers):
                    return self.reply(200, {'admin': False, 'locked': True})
                return self.reply(200, client.describe(True))
            elif path=='/api/config':return self.reply(200,{'dual_enabled':rear.enabled()})
            elif path in ('/api/live','/api/dual'):
                front=state.snapshot()
                if path=='/api/live':return self.reply(200,front)
                enabled,back=rear.report()
                return self.reply(200,dict(front=front,rear=back,dual_enabled=enabled))
            else:
                self.send_error(404); return
            self.send_response(200)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self,*args): pass
    with LimitedServer((args.bind, args.port), Handler, 16) as dashboard:
        dashboard.admin = False
        admin = None
        if client:
            admin = LimitedServer(('127.0.0.1', args.mqtt_admin_port), Handler, 4)
            admin.admin = True
            client.restore()
            threading.Thread(target=admin.serve_forever, daemon=True).start()
        try:
            threading.Thread(target=acquire, args=(args, state), daemon=True).start()
            dashboard.serve_forever()
        finally:
            if admin:
                admin.shutdown()
                admin.server_close()
                client.stop()
if __name__=='__main__':
    main()
