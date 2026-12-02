import io, json, sys, unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from portal.avatar_images import normalize, MAX_OUTPUT

class Upload(io.BytesIO):
    @property
    def size(self): return len(self.getbuffer())

def make(fmt='PNG', size=(320,160), **kwargs):
    out=Upload(); Image.new('RGB',size,'red').save(out,fmt,**kwargs);out.seek(0);return out

class ImageTests(unittest.TestCase):
    def test_formats(self):
        for fmt in ('PNG','JPEG','WEBP'):
            with self.subTest(fmt=fmt):
                data=normalize(make(fmt)); self.assertLessEqual(len(data),MAX_OUTPUT)
                with Image.open(io.BytesIO(data)) as im:
                    self.assertEqual((im.format,im.size),('JPEG',(256,256)));self.assertFalse(im.getexif())
    def test_invalid(self):
        for data in (Upload(b'not image'),Upload(b'x'*(2*1024*1024+1)),make('GIF'),make(size=(10,20)),make(size=(4097,20)),make(size=(4000,4000))):
            with self.subTest(size=data.size),self.assertRaises(ValueError): normalize(data)
    def test_exif_removed(self):
        exif=Image.Exif();exif[0x010f]='secret';exif[0x0112]=6
        data=normalize(make('JPEG',exif=exif))
        with Image.open(io.BytesIO(data)) as im:self.assertFalse(im.getexif())
    def test_animated_rejected(self):
        f=Upload();Image.new('RGB',(32,32),'red').save(f,'PNG',save_all=True,append_images=[Image.new('RGB',(32,32),'blue')]);f.seek(0)
        with self.assertRaises(ValueError):normalize(f)
    def test_seeds(self):
        root=Path(__file__).resolve().parent.parent/'portal/avatar_seeds'
        rows=json.loads((root/'index.json').read_text());self.assertEqual(len(rows),30)
        for name,category,filename in rows:
            p=root/filename;self.assertLessEqual(p.stat().st_size,MAX_OUTPUT)
            with Image.open(p) as im:self.assertEqual((im.format,im.size),('JPEG',(256,256)));im.verify()

if __name__=='__main__':unittest.main()
