"""Offline PDF operations. Call each job in an isolated work directory."""
import base64
import re
import shutil
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

import pymupdf as pdf


class InputError(ValueError):
    pass


def open_pdf(path):
    try:
        doc = pdf.open(path)
    except Exception as exc:
        raise InputError("无法读取 PDF，请检查文件是否损坏。") from exc
    if not doc.is_pdf or doc.needs_pass or not doc.page_count:
        doc.close()
        raise InputError("需要可直接打开、至少有一页的 PDF。请先解除打开密码。")
    return doc


def inspect_file(path, previews):
    if path.suffix != ".pdf":
        if path.suffix == ".docx":
            try:
                with zipfile.ZipFile(path) as z:
                    z.getinfo("word/document.xml")
            except (zipfile.BadZipFile, KeyError) as exc:
                raise InputError("请使用有效且未加密的 DOCX 文件。") from exc
        else:
            with path.open("rb") as f:
                if f.read(8) != bytes.fromhex("D0CF11E0A1B11AE1"):
                    raise InputError("无法读取 DOC 格式，请用 Word 另存为 DOCX 后重试。")
        return {"pages": None, "thumbs": []}
    with open_pdf(path) as doc:
        images = []
        for i in range(min(len(doc), previews)):
            page = doc[i]
            scale = 180 / max(1, page.rect.width, page.rect.height)
            pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False)
            images.append(base64.b64encode(pix.tobytes("jpeg", jpg_quality=78)).decode())
        return {"pages": len(doc), "thumbs": images}


def parse_pages(spec, total):
    """One-based comma-separated, inclusive ranges, retaining order."""
    if not spec.strip():
        return list(range(total))
    result = []
    for part in re.split(r"[,，]", spec):
        match = re.fullmatch(r"\s*(\d{1,9})(?:\s*[-–—]\s*(\d{1,9}))?\s*", part)
        if not match:
            raise InputError("页码格式有误，请按 1-3, 5 的格式输入。")
        start = int(match[1])
        end = int(match[2] or start)
        if not 1 <= start <= end <= total:
            raise InputError(f"请填写 1 到 {total} 之间的页码，范围从小到大。")
        if len(result) + end - start + 1 > total:
            raise InputError("页码有重复，请检查所选范围。")
        result.extend(range(start - 1, end))
    if len(set(result)) != len(result):
        raise InputError("页码有重复，请检查所选范围。")
    return result


SAVE = dict(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1)


def split(source, dest, spec, mode, step):
    with open_pdf(source) as doc:
        pages = parse_pages(spec, len(doc))
        if mode == "extract":
            doc.select(pages)
            doc.save(dest, **SAVE)
            return dest, len(pages)
        if mode != "parts" or not re.fullmatch(r"[1-9]\d{0,8}", step):
            raise InputError("每份页数应为正整数。")
        n = int(step)
        dest = dest.with_suffix(".zip")
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for i in range(0, len(pages), n):
                with pdf.open() as part:
                    group = pages[i:i+n]
                    for j, p in enumerate(group):
                        part.insert_pdf(doc, from_page=p, to_page=p, final=int(j == len(group)-1))
                    z.writestr(f"part_{i//n+1:04d}.pdf", part.tobytes(**SAVE))
        return dest, (len(pages) + n - 1) // n


def merge(paths, dest):
    with pdf.open() as result:
        for path in paths:
            with open_pdf(path) as src:
                result.insert_pdf(src)
        result.save(dest, **SAVE)
        return dest, len(result)


def _compress_scan(doc, xref, level):
    """Keep gray tones for compact PDFs, or encode high-contrast paper as G4."""
    import cv2
    import numpy as np

    pix = pdf.Pixmap(doc, xref)
    if pix.alpha or pix.n not in (1, 3):
        return False
    h, w = pix.height, pix.width
    samples = np.frombuffer(pix.samples_mv, np.uint8).reshape(h, w, pix.n)
    if pix.n == 3:
        # Even a small colored pen mark is a reason to keep a color image.
        rgb = samples[::3, ::3]
        if np.mean(np.ptp(rgb, axis=2) > 32) > 0.00005:
            return False
        gray = cv2.cvtColor(samples, cv2.COLOR_RGB2GRAY)
    else:
        gray = samples[:, :, 0]
    sample = gray[::3, ::3]
    midtones = (sample > 60) & (sample < 200)
    if (np.mean(sample >= 230) < .78 or np.mean(sample < 100) < .001
            or np.mean(midtones) > .055):
        return False
    # Reject grayscale photos and shaded diagrams inside an otherwise white page.
    tiles = cv2.resize(midtones.astype(np.float32), (12, 16), interpolation=cv2.INTER_AREA)
    if tiles.max() > .32:
        return False
    short_edge = {"compact": 1600, "extreme": 1200}.get(level)
    if short_edge and min(w, h) > short_edge:
        scale = short_edge / min(w, h)
        w, h = round(w*scale), round(h*scale)
        gray = cv2.resize(gray, (w, h), interpolation=cv2.INTER_AREA)
    if level == "compact":
        ok, jpeg = cv2.imencode(".jpg", gray, [cv2.IMWRITE_JPEG_QUALITY, 72,
                                              cv2.IMWRITE_JPEG_OPTIMIZE, 1])
        if not ok:
            return False
        encoded, filters, parms, bits = jpeg.tobytes(), "/DCTDecode", "null", "8"
    else:
        # CCITT G4 encodes runs of pixels without character substitution.
        smooth = cv2.GaussianBlur(gray, (5, 5), .55 if level=="extreme" else .8)
        packed = np.packbits(smooth >= 155, axis=1)
        data = packed.tobytes()
        mu = pdf.mupdf
        buffer = mu.fz_compress_ccitt_fax_g4(mu.python_buffer_data(data), w, h, packed.shape[1])
        fax = mu.fz_buffer_extract(buffer)
        encoded = zlib.compress(fax)
        parms = f"<</K -1 /Columns {w} /Rows {h}>>"
        filters, bits = "/CCITTFaxDecode", "1"
        if len(encoded) < len(fax):
            filters = "[/FlateDecode /CCITTFaxDecode]"
            parms = f"[null {parms}]"
        else:
            encoded = fax
    if len(encoded) >= len(doc.xref_stream_raw(xref)):
        return False
    doc.update_stream(xref, encoded, compress=False)
    for key, value in (("Filter", filters), ("DecodeParms", parms), ("Width", str(w)),
                       ("Height", str(h)), ("BitsPerComponent", bits), ("ColorSpace", "/DeviceGray")):
        doc.xref_set_key(xref, key, value)
    return True


def _optimize_scans(doc, level):
    """Return whether every page is a scan with oversized PDF page dimensions."""
    converted = {}
    oversized = True
    for page in doc:
        full_scan = False
        for xref, mask, w, h, bits, space, *_ in page.get_images():
            if (not xref or mask or bits != 8 or space not in ("DeviceGray", "DeviceRGB")
                    or min(w, h) < 700 or w*h > 32_000_000):
                continue
            if any(doc.xref_get_key(xref, key)[0] != "null"
                   for key in ("Mask", "SMask", "Decode", "ImageMask")):
                continue
            if not any(r.get_area() >= .65 * page.rect.get_area()
                       for r in page.get_image_rects(xref)):
                continue
            if xref not in converted:
                converted[xref] = _compress_scan(doc, xref, level)
            full_scan |= converted[xref]
        oversized &= full_scan and min(page.rect.width, page.rect.height) >= 1400
    return oversized


IMAGE_SETTINGS = {"hd": (240, 90), "balanced": (160, 80), "compact": (120, 67),
                  "small": (96, 56), "extreme": (72, 38)}


def compress(path, dest, level):
    with open_pdf(path) as doc:
        if level in IMAGE_SETTINGS:
            dpi, quality = IMAGE_SETTINGS[level]
            if level in ("compact", "small", "extreme") and _optimize_scans(doc, level):
                # Oversized page boxes understate the effective DPI of overlays.
                if level in ("small", "extreme"):
                    dpi, quality = (48, 46) if level=="small" else (36, 36)
            doc.rewrite_images(dpi_threshold=dpi + 20, dpi_target=dpi, quality=quality,
                               bitonal=level not in ("small", "extreme"))
        elif level != "lossless":
            raise InputError("请选择压缩等级。")
        doc.save(dest, **SAVE)
        count = len(doc)
    if dest.stat().st_size >= path.stat().st_size:
        shutil.copyfile(path, dest)
    return dest, count


def picture_docx(source, dest):
    """Keep each rendered page on its own Word page, including image-only scans."""
    import io
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.shared import Pt
    word = Document()
    with open_pdf(source) as src:
        for i, page in enumerate(src):
            if i:
                sec = word.add_section(WD_SECTION.NEW_PAGE)
                # Attach the section break to the image paragraph. An extra empty
                # paragraph after a full-height image can cause a blank page.
                empty = word.paragraphs[-1]._p
                para._p.set_sectPr(empty.pPr.sectPr)
                empty.getparent().remove(empty)
            else:
                sec = word.sections[0]
            w, h = page.rect.width, page.rect.height
            scale = min(1, 1500 / max(w, h))
            w, h = w * scale, h * scale
            sec.page_width, sec.page_height = Pt(w), Pt(h)
            sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Pt(0)
            para = word.add_paragraph()
            para.paragraph_format.space_before = para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.line_spacing = Pt(max(1, h - 3))
            zoom = min(2, 2400 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=pdf.Matrix(zoom, zoom))
            para.add_run().add_picture(io.BytesIO(pix.tobytes("png")), width=Pt(w-2), height=Pt(h-6))
        word.save(dest)
        return dest, len(src)


def to_word(source, dest, mode):
    if mode == "picture":
        return picture_docx(source, dest)
    from pdf2docx import Converter
    with open_pdf(source) as doc:
        count = len(doc)
        if not any(p.get_text().strip() for p in doc):
            raise InputError("未检测到可编辑文字。扫描件可选择「保留外观」导出图片版 Word。")
    converter = Converter(str(source))
    try:
        converter.convert(str(dest), multi_processing=False, ignore_page_error=False)
    finally:
        converter.close()
    with zipfile.ZipFile(dest) as z:
        if not re.search(rb"<w:t[ >]", z.read("word/document.xml")):
            raise InputError("未能提取文字，请尝试「保留外观」。")
    return dest, count


def word_export(source, dest):
    import pythoncom
    from win32com.client import DispatchEx
    pythoncom.CoInitialize()
    try:
        word = DispatchEx("Word.Application")
        try:
            word.Visible = False
            word.DisplayAlerts = 0
            word.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
            doc = word.Documents.Open(str(source.resolve()), ReadOnly=True, AddToRecentFiles=False,
                                      ConfirmConversions=False, Visible=False, PasswordDocument="")
            try:
                doc.ExportAsFixedFormat(str(dest.resolve()), 17)
            finally:
                doc.Close(False)
        finally:
            word.Quit(0)
    finally:
        pythoncom.CoUninitialize()


def to_pdf(source, dest):
    inspect_file(source, 0)
    if sys.platform == "win32":
        try:
            word_export(source, dest)
            with open_pdf(dest) as doc:
                return dest, len(doc)
        except Exception:
            pass
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        office = next((str(p) for p in [Path("C:/Program Files/LibreOffice/program/soffice.exe"),
                       Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")] if p.is_file()), None)
    if not office:
        raise InputError("Word 导出失败。请确认文档能正常打开，且已激活 Microsoft Word 或安装 LibreOffice。")
    profile = (dest.parent / "lo-profile").resolve().as_uri()
    subprocess.run([office, "-env:UserInstallation=" + profile, "--headless", "--convert-to", "pdf",
                    "--outdir", str(dest.parent), str(source)], timeout=150, check=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    source.with_suffix(".pdf").replace(dest)
    with open_pdf(dest) as doc:
        return dest, len(doc)


def process(tool, paths, options, folder):
    if tool == "merge":
        if len(paths) < 2:
            raise InputError("请至少添加两个 PDF 文件。")
    elif len(paths) != 1:
        raise InputError("请一次选择一个文件。")
    dest = folder / "result.pdf"
    if tool == "merge":
        return merge(paths, dest)
    if tool == "split":
        return split(paths[0], dest, options.get("pages", ""), options.get("mode", "extract"),
                     options.get("step", "1"))
    if tool == "compress":
        return compress(paths[0], dest, options.get("level", "balanced"))
    if tool == "to_word":
        return to_word(paths[0], dest.with_suffix(".docx"), options.get("mode", "editable"))
    if tool == "to_pdf":
        return to_pdf(paths[0], dest)
    raise InputError("请选择工具。")
