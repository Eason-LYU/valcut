import io, hashlib, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from model_store import transfer,SecureRedirect

class Reply(io.BytesIO):
    def __init__(self,b,code=200,span=''):
        super().__init__(b)
        self.status=code
        self.headers={'Content-Range':span}

class DownloadTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest=Path(tmp.name)/'model.gguf'
        self.part=self.dest.with_suffix('.gguf.partial')
        self.data=b'abcdef'
        self.digest=hashlib.sha256(self.data).hexdigest()
    def go(self):
        transfer('https://test.invalid/dummy',self.dest,6,self.digest,lambda n,msg:None)
    def test_new(self):
        with patch('model_store.fetch',return_value=Reply(self.data)):
            self.go()
        self.assertEqual(self.dest.read_bytes(),self.data)
        self.assertFalse(self.part.exists())
    def test_resume(self):
        self.part.write_bytes(b'abc')
        with patch('model_store.fetch',return_value=Reply(b'def',206,'bytes 3-5/6')) as req:
            self.go()
            self.assertEqual(req.call_args.args[-1],3)
        self.assertEqual(self.dest.read_bytes(),self.data)
    def test_ignore_range(self):
        self.part.write_bytes(b'ab')
        with patch('model_store.fetch',return_value=Reply(self.data)):
            self.go()
        self.assertEqual(self.dest.read_bytes(),self.data)
    def test_bad_range(self):
        self.part.write_bytes(b'abc')
        with patch('model_store.fetch',return_value=Reply(b'def',206,'bytes 2-4/6')):
            with self.assertRaises(ValueError):self.go()
        self.assertEqual(self.part.read_bytes(),b'abc')
        self.assertFalse(self.dest.exists())
    def test_corrupt_download_rejected(self):
        with patch('model_store.fetch',return_value=Reply(b'broken')):
            with self.assertRaises(ValueError):self.go()
        self.assertFalse(self.dest.exists())
        self.assertFalse(self.part.exists())
    def test_ready_offline(self):
        self.dest.write_bytes(self.data)
        with patch('model_store.fetch') as req:
            self.go()
            req.assert_not_called()
    def test_pause(self):
        self.part.write_bytes(b'ab')
        with patch.dict(os.environ,POV_STUDIO_CANCEL=str(self.part)):
            with self.assertRaises(InterruptedError):self.go()
        self.assertEqual(self.part.read_bytes(),b'ab')
    def test_https(self):
        with self.assertRaises(ValueError):
            SecureRedirect().redirect_request(None,None,302,'',{},'http://example.org')

if __name__=='__main__':unittest.main()
