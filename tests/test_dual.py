"""Exercise the exact candidate in a scratch directory, with synthetic PTYs only."""
import os, sys, pathlib, tempfile, pty, subprocess, time, json, socket, urllib.request, urllib.error, struct
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
FRAME=bytes.fromhex('aaff0300')+bytes(24)+bytes.fromhex('55cc')
MOVE=bytes.fromhex('aaff0300')+struct.pack('<HHHH',1,32769,0,1)+bytes(16)+bytes.fromhex('55cc')
def wait(fn,limit=4):
    end=time.monotonic()+limit
    while time.monotonic()<end:
        try:
            value=fn()
            if value:return value
        except OSError:pass
        time.sleep(.04)
    raise AssertionError('timed out: '+str(fn.__code__.co_firstlineno))
def main():
 with tempfile.TemporaryDirectory() as td:
    d=Path(td); master,slave=pty.openpty(); rear=d/'rear'
    with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
    url='http://127.0.0.1:'+str(port)
    conf=d/'cfg'
    args=[sys.executable,'-B',str(ROOT/'radar.py'),'--bind','127.0.0.1','--port',str(port),'--device',os.ttyname(slave),'--rear-device',str(rear),'--settings',str(conf)]
    proc=subprocess.Popen(args,cwd=d)
    def get(path='/api/dual'):return json.load(urllib.request.urlopen(url+path,timeout=1))
    def post(v,origin=url):
        req=urllib.request.Request(url+'/api/config',data=json.dumps({'dual_enabled':v}).encode(),headers={'Origin':origin,'Content-Type':'application/json'})
        return json.load(urllib.request.urlopen(req,timeout=1))
    def readrear(s):return get()['rear']['status']==s
    try:
        wait(lambda:get('/api/config')=={'dual_enabled':False})
        assert wait(lambda:get()['front']['status']=='waiting') and readrear('disabled')
        try:post(True,'http://invalid');raise AssertionError()
        except urllib.error.HTTPError as e:
            with e: assert e.code==403
        os.write(master,FRAME);wait(lambda:get()['front']['status']=='quiet')
        os.write(master,MOVE);wait(lambda:get('/api/live')['status']=='motion')
        assert post(True)['dual_enabled'];wait(lambda:readrear('disconnected'))
        m,s=pty.openpty();rear.symlink_to(os.ttyname(s));wait(lambda:readrear('waiting'))
        os.write(m,MOVE);wait(lambda:readrear('motion'))
        wait(lambda:readrear('stale'));assert not get()['rear']['targets']
        os.write(m,FRAME);wait(lambda:readrear('quiet'))
        for _ in range(5):
            post(False);assert readrear('disabled') and get()['rear']['targets']==[]
            post(True);assert not get()['rear']['live']
            wait(lambda:readrear('waiting'));os.write(m,FRAME);wait(lambda:readrear('quiet'))
        os.close(m);os.close(s);wait(lambda:readrear('disconnected'))
        os.write(master,FRAME);assert wait(lambda:get()['front']['live'])
        rear.unlink();m,s=pty.openpty();rear.symlink_to(os.ttyname(s))
        wait(lambda:readrear('waiting'));os.write(m,MOVE);wait(lambda:readrear('motion'))
        post(False);os.close(m);os.close(s);assert readrear('disabled')
        conf.unlink();conf.mkdir()
        try:post(True);raise AssertionError('unwritable config accepted')
        except urllib.error.HTTPError as e:
            with e: assert e.code==500
        assert not get()['dual_enabled']
        print('PASS synthetic single, waiting, motion, quiet, stale, nonexistent rear, unplug/recovery, wrong origin, invalid/unwritable config, 5 fast Off/On cycles')
    finally:proc.terminate();proc.wait(timeout=4);os.close(master);os.close(slave)
class DualSensorTests(unittest.TestCase):
    def test_front_can_use_default_rear_path(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td); master,slave=pty.openpty()
            conf=d/'settings.json';conf.write_text('{"dual_enabled":true}')
            rear=d/'rear';rear.symlink_to(os.ttyname(slave))
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            url=f'http://127.0.0.1:{port}'
            proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'radar.py'),'--bind','127.0.0.1','--port',str(port),'--device',os.ttyname(slave),'--rear-device',str(rear),'--settings',str(conf)])
            try:
                wait(lambda:json.load(urllib.request.urlopen(url+'/api/config',timeout=1))=={'dual_enabled':False})
                req=urllib.request.Request(url+'/api/config',data=b'{"dual_enabled":true}',headers={'Origin':url,'Content-Type':'application/json'})
                with self.assertRaises(urllib.error.HTTPError) as rejection:urllib.request.urlopen(req,timeout=1)
                with rejection.exception: self.assertEqual(rejection.exception.code,409)
                os.write(master,FRAME)
                wait(lambda:json.load(urllib.request.urlopen(url+'/api/live',timeout=1))['live'])
            finally:
                proc.terminate();proc.wait(timeout=4);os.close(master);os.close(slave)
    def test_synthetic_serial_lifecycle(self):
        main()
if __name__=='__main__':unittest.main()
