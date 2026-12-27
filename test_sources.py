import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from highlights import scan_paths
from media import save


class SourceTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.manifest=self.root/'sources.json'
        self.files=[self.root/name for name in ['01.mp4','01多杀.mp4','02.WEBM','03.mp4']]
        for path in self.files:
            path.touch()

    def read(self,entries):
        save(self.manifest,entries)
        return scan_paths(None,self.manifest)

    def test_selected_only_in_order(self):
        a,b,c,d=self.files
        self.assertEqual(self.read([str(c),str(a),str(c)]),[c,a])
        self.assertEqual(self.read([str(b)]),[b])

    def test_folder_compatibility(self):
        a,b,c,d=self.files
        self.assertEqual(scan_paths(self.root,None),[a,c,d])
        self.assertEqual(scan_paths(self.root,None,True),self.files)

    def test_bad_manifest_does_not_expand_directory(self):
        for values in ([],{},['relative.mp4'],[None],[str(self.root)], [str(self.manifest)],[str(self.root/'removed.webm')]):
            with self.assertRaises(ValueError):
                self.read(values)
