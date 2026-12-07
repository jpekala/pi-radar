import unittest
from radar import frames,HEADER,TAIL
SAMPLE=bytes.fromhex('AA FF 03 00 0E 03 B1 86 10 00 40 01 ' + '00 '*16 + '55 CC')
class ParserTests(unittest.TestCase):
    def test_manufacturer_example(self):
        a,=list(frames(bytearray(),SAMPLE))
        self.assertEqual(len(a),1)
        self.assertEqual((a[0]['x_mm'],a[0]['y_mm'],a[0]['speed_cm_s'],a[0]['resolution_mm']),(-782,1713,-16,320))
    def test_empty_frame(self):
        self.assertEqual(list(frames(bytearray(),HEADER+bytes(24)+TAIL)),[[]])
    def test_partial_and_corrupt_frame(self):
        b=bytearray()
        self.assertEqual(list(frames(b,b'noise'+SAMPLE[:2])),[])
        self.assertEqual(len(list(frames(b,SAMPLE[2:]+SAMPLE[:-2]+b'XX'+SAMPLE))),2)
    def test_three_slots(self):
        a,=list(frames(bytearray(),HEADER+SAMPLE[4:12]*3+TAIL))
        self.assertEqual([p['slot'] for p in a],[1,2,3])
if __name__=='__main__': unittest.main()
