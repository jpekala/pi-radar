"""Optional rear reader. One worker owns the descriptor for every toggle generation."""
import fcntl
import json
import os
import select
import tempfile
import threading
import time
import radar

def empty(status):
    return dict(status=status, live=False, frames=0, age_s=None, targets=[])

class Rear:
    def __init__(self,device,baud,path,front_device=None):
        self.front_device=front_device
        self.device,self.baud,self.path=device,baud,path
        self.cv=threading.Condition()
        try:self.on=json.loads(path.read_bytes()).get('dual_enabled') is True
        except (OSError,ValueError,AttributeError):self.on=False
        if self.same_device(): self.on=False
        self.generation=0
        self.state=radar.State()
        threading.Thread(target=self.run,name='rear-reader',daemon=True).start()
    def same_device(self):
        return self.front_device is not None and os.path.realpath(self.front_device)==os.path.realpath(self.device)
    def enabled(self):
        with self.cv:return self.on
    def report(self):
        with self.cv:return self.on,self.state.snapshot() if self.on else empty('disabled')
    def set_enabled(self,value):
        with self.cv:
            if value and self.same_device():raise ValueError("shared UART")
            if self.on==value:return
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=None
            try:
                with tempfile.NamedTemporaryFile('w',dir=self.path.parent,delete=False) as f:
                    tmp=f.name
                    json.dump({'dual_enabled':value},f)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp,self.path)
            finally:
                if tmp and os.path.exists(tmp):os.unlink(tmp)
            self.on=value
            self.generation+=1
            self.state=radar.State()
            self.cv.notify_all()
    def run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.on)
                gen,state=self.generation,self.state
            fd=None
            try:
                if self.same_device():raise OSError("shared UART")
                fd=radar.uart(self.device,self.baud)
                fcntl.ioctl(fd,0x540c)
                import termios
                termios.tcflush(fd,termios.TCIFLUSH)
                with state.lock:state.port_open=True
                buf=bytearray()
                while True:
                    with self.cv:
                        if gen!=self.generation:break
                    if not select.select([fd],[],[],.05)[0]:continue
                    try:chunk=os.read(fd,4096)
                    except BlockingIOError:continue
                    if not chunk:raise OSError()
                    for targets in radar.frames(buf,chunk):
                        with state.lock:
                            state.targets=targets
                            state.count+=1
                            state.last=time.monotonic()
            except OSError:pass
            finally:
                with state.lock:state.port_open=False;state.last=None;state.targets=[]
                if fd is not None:
                    try:fcntl.ioctl(fd,0x540d)
                    except OSError:pass
                    os.close(fd)
            with self.cv:self.cv.wait_for(lambda:self.generation!=gen,timeout=.2)
