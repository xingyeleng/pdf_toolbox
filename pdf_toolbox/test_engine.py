import io
import unittest
import zipfile
from pathlib import Path

from docx import Document
from docx.shared import Pt
from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase import pdfmetrics

import engine
from app import app, TOKEN

ROOT = Path(__file__).parent.resolve() / "build" / "samples"


def samples():
    ROOT.mkdir(exist_ok=True, parents=True)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    photo = Image.effect_noise((1500, 900), 32).convert("RGB")
    for filename, labels in [("甲.pdf", "ABC"), ("乙.pdf", "D"), ("scan.pdf", "S")]:
        c = Canvas(str(ROOT / filename), pagesize=(420, 540))
        for label in labels:
            if label != "S":
                c.setFillColorRGB(0.1, 0.3, 0.5)
                c.setFont("STSong-Light", 21)
                c.drawString(36, 478, "中文排版测试")
                c.setFont("Helvetica", 17)
                c.drawString(36, 439, "Page " + label)
                c.setFont("STSong-Light", 14)
                c.drawString(36, 400, "项目进度与数据核对")
            if label in ("A", "S"):
                c.drawImage(ImageReader(photo), 35, 125, 350, 210)
            c.showPage()
        c.save()
    doc = Document()
    doc.add_heading("PDF Toolbox", 1)
    doc.add_paragraph("中文合同测试").runs[0].font.size = Pt(18)
    table=doc.add_table(rows=2, cols=2)
    table.style="Table Grid"
    for i, value in enumerate(["项目", "数量", "样品", "42"]):
        table.cell(*divmod(i, 2)).text=value
    doc.add_page_break()
    doc.add_paragraph("Second page")
    doc.save(ROOT / "样本.docx")


def labels(path):
    return [p.extract_text().split("Page ")[1][0] for p in PdfReader(path).pages]


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        samples()
        cls.a, cls.b = ROOT / "甲.pdf", ROOT / "乙.pdf"

    def test_order(self):
        dest, n = engine.merge([self.b, self.a], ROOT/"combined.pdf")
        self.assertEqual((n,labels(dest)),(4,list("DABC")))

    def test_extract(self):
        dest,n=engine.split(self.a,ROOT/"extract.pdf","3， 1","extract","")
        self.assertEqual((n,labels(dest)),(2,list("CA")))

    def test_groups(self):
        dest,n=engine.split(self.a,ROOT/"parts.pdf","1-3","parts","2")
        with zipfile.ZipFile(dest) as z:
            self.assertEqual(n,2)
            self.assertEqual([labels(io.BytesIO(z.read(p))) for p in z.namelist()],[["A","B"],["C"]])

    def test_validation(self):
        for bad in ["3-1","4","-1","2,2","1-2,2","1,","0","1-9999999999999"]:
            with self.assertRaises(engine.InputError):
                engine.parse_pages(bad,3)
        with self.assertRaises(engine.InputError):
            engine.process("merge",[self.a],{},ROOT)
        with engine.open_pdf(self.a) as doc:
            protected = ROOT / "locked.pdf"
            doc.save(protected, encryption=engine.pdf.PDF_ENCRYPT_AES_256, user_pw="test", owner_pw="test")
        with self.assertRaises(engine.InputError):
            engine.open_pdf(protected)

    def test_compression(self):
        for level in ["lossless","hd","balanced","compact","small","extreme"]:
            path,n=engine.compress(self.a, ROOT/(level+".pdf"),level)
            self.assertEqual((n,labels(path)),(3,list("ABC")))
            self.assertLessEqual(path.stat().st_size,self.a.stat().st_size)
            if level!="lossless":
                self.assertLess(path.stat().st_size,self.a.stat().st_size*0.8)
            print(level,self.a.stat().st_size,path.stat().st_size, flush=True)
            with engine.open_pdf(path) as doc:
                self.assertIn("中文排版测试",doc[0].get_text())
                self.assertTrue(doc[0].get_images())

    def test_editable(self):
        path,n=engine.to_word(self.a,ROOT/"editable.docx","editable")
        self.assertEqual(n,3)
        with zipfile.ZipFile(path) as z:
            text=z.read("word/document.xml").decode()
            self.assertIn("中文排版测试",text)
            self.assertIn("Page C",text)
        self.assertGreater(len(Document(path).inline_shapes),0)

    def test_high_contrast_scan(self):
        from PIL import ImageDraw
        image=Image.new("RGB",(1003,1407),"white")
        pen=ImageDraw.Draw(image)
        for y in range(90,1330,80):
            pen.text((100,y),"Math test 1.23 + 2 = ?","black",font_size=34)
        path=ROOT/"paper.pdf"
        c=Canvas(str(path),pagesize=image.size)
        for kind in ("plain","color","gray"):
            copy=image.copy()
            draw=ImageDraw.Draw(copy)
            if kind=="color":
                draw.line((300,120,560,120),fill="red",width=10)
            if kind=="gray":
                draw.rectangle((350,700,620,930),fill="#999999")
            c.drawImage(ImageReader(copy),0,0,*image.size)
            c.showPage()
        c.save()
        dest,n=engine.compress(path,ROOT/"paper-small.pdf","small")
        self.assertEqual(n,3)
        with engine.open_pdf(dest) as doc:
            self.assertEqual([p.get_images()[0][4] for p in doc],[1,8,8])
            xref=doc[0].get_images()[0][0]
            self.assertIn("CCITTFaxDecode",doc.xref_object(xref))
            pix=engine.pdf.Pixmap(doc,xref)
            self.assertEqual((pix.width,pix.height),image.size)
            self.assertEqual(pix.pixel(0,0),(255,))
            self.assertGreater(pix.samples.count(0),1000)
        for level in ("balanced","lossless","hd","compact","extreme"):
            dest,_=engine.compress(path,ROOT/("paper-"+level+".pdf"),level)
            with engine.open_pdf(dest) as doc:
                self.assertEqual(doc[0].get_images()[0][4],1 if level=="extreme" else 8)
                self.assertEqual(doc[1].get_images()[0][4],8)

    def test_scanned(self):
        source=ROOT/"scan.pdf"
        with self.assertRaises(engine.InputError):
            engine.to_word(source,ROOT/"scan.docx","editable")
        path,n=engine.to_word(source,ROOT/"scan.docx","picture")
        self.assertEqual(len(Document(path).inline_shapes),1)

    def test_picture_pages(self):
        path,n=engine.to_word(self.a,ROOT/"page-mode.docx","picture")
        doc=Document(path)
        self.assertEqual((n,len(doc.inline_shapes),len(doc.paragraphs),len(doc.sections)),(3,3,3,3))

    def test_word_export(self):
        path,n=engine.to_pdf(ROOT/"样本.docx",ROOT/"word.pdf")
        self.assertEqual(n,2)
        with engine.open_pdf(path) as doc:
            self.assertIn("中文合同测试",doc[0].get_text())
            self.assertIn("42",doc[0].get_text())
            self.assertIn("Second page",doc[1].get_text())

    def test_api_validation(self):
        with app.test_client() as client:
            self.assertEqual(client.post("/process").status_code,403)
            for data in [{},{"tool":"merge","files":(io.BytesIO(b"bad"),"bad.pdf")},
                         {"tool":"split","files":(io.BytesIO(b"bad"),"bad.docx")}]:
                res=client.post("/inspect",data=data,headers={"X-Local-Token":TOKEN})
                self.assertEqual(res.status_code,400)
                self.assertIn("error",res.json)


if __name__=="__main__":
    unittest.main(verbosity=2)
