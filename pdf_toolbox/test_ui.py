"""End-to-end test against the packaged app (or the Python server with --source)."""
import os
import base64
import sys
import time
import subprocess
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright
from test_engine import ROOT, samples, labels
from pypdf import PdfReader

PROJECT = Path(__file__).resolve().parent
BUILD = PROJECT / "build"
os.chdir(PROJECT)
if not (ROOT / "甲.pdf").exists():
    samples()
port = BUILD/"test-port.txt"
port.unlink(missing_ok=True)
exe = sys.argv[sys.argv.index("--exe")+1] if "--exe" in sys.argv else "dist/JXQi PDF.exe"
args = [sys.executable, "app.py"] if "--source" in sys.argv else [exe]
proc = subprocess.Popen(args, env=dict(os.environ, PAPER_TEST="1"))


def run(page):
    errors=[]
    page.on("pageerror", lambda e:errors.append(str(e)))
    page.set_default_timeout(50000)
    page.goto(port.read_text())
    page.wait_for_selector("#split")
    page.screenshot(path=BUILD/"home.png", full_page=True)
    page.set_viewport_size({"width":390, "height":844})
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    page.screenshot(path=BUILD/"mobile.png",full_page=True)
    page.set_viewport_size({"width":1280, "height":850})
    page.click("#help")
    page.click(".close")

    def choose(tool, *inputs):
        page.click("#"+tool)
        with page.expect_file_chooser() as selection:
            page.click("#drop")
        selection.value.set_files([ROOT/name for name in inputs])
        page.wait_for_selector(".file:visible, #error:visible")
        if page.is_visible("#error"):
            raise AssertionError(page.inner_text("#error"))

    def save(name):
        page.click("#run")
        page.wait_for_selector("#error:visible, #download:visible", timeout=310000)
        if page.is_visible("#error"):
            raise AssertionError(page.inner_text("#error"))
        with page.expect_download() as pending:
            page.click("#download")
        path=BUILD/name
        pending.value.save_as(path)
        print(name, page.inner_text("#summary"), path.stat().st_size,flush=True)
        page.click("#back")
        return path

    choose("split","甲.pdf")
    page.locator(".thumb").nth(2).click()
    page.locator(".thumb").first.click()
    page.screenshot(path=BUILD/"split.png", full_page=True)
    assert labels(save("ui-split.pdf"))==list("CA")
    choose("split","甲.pdf")
    page.click("[value=parts]")
    page.fill("#pages","6")
    page.click("#run")
    page.wait_for_selector("#error")
    page.fill("#pages","1-3")
    page.fill("#step","2")
    with zipfile.ZipFile(save("ui-parts.zip")) as z:
        assert len(z.namelist())==2
    choose("merge","甲.pdf","乙.pdf")
    page.locator('[title="上移"]').last.click()
    assert labels(save("ui-merge.pdf"))==list("DABC")
    jobs=[]
    def count_jobs(req):
        if req.url.endswith("/process"):
            jobs.append(req.url)
    page.on("request",count_jobs)
    def estimate(level):
        page.check(f'input[value="{level}"]')
        panel=page.locator('#estimate[data-bytes][aria-busy="false"]')
        panel.wait_for()
        value=int(panel.get_attribute("data-bytes"))
        display=panel.locator("strong").inner_text()
        assert display==page.evaluate("n=>size(n)",value)
        print(level,display,panel.locator("span").inner_text(),flush=True)
        return value
    choose("compress","甲.pdf")
    assert page.locator('input[name="level"]').count()==6
    assert page.is_checked('input[value="balanced"]')
    expected=estimate("balanced")
    assert expected<(ROOT/"甲.pdf").stat().st_size
    page.click("#compare")
    page.wait_for_selector(".level-size:not(:empty)",timeout=60000)
    page.get_by_text("已对比全部",exact=True).wait_for(timeout=120000)
    assert page.locator(".level-size:not(:empty)").count()==6
    assert page.is_checked('input[value="balanced"]')
    page.screenshot(path=BUILD/"compression-preview.png",full_page=True)
    small=estimate("small")
    assert estimate("extreme")<small<estimate("compact")<expected<estimate("hd")<=estimate("lossless")
    assert estimate("balanced")==expected
    assert save("ui-compress.pdf").stat().st_size==expected
    assert len(jobs)==6, "Results should be reused when switching back and downloading"
    for level in ("small","lossless","hd","compact","extreme"):
        choose("compress","甲.pdf")
        n=estimate(level)
        assert save("ui-"+level+".pdf").stat().st_size==n
    choose("compress","甲.pdf")
    page.check('input[value="small"]')
    page.check('input[value="lossless"]')
    with page.expect_file_chooser() as replacement:
        page.click("#drop")
    replacement.value.set_files(ROOT/"乙.pdf")
    page.get_by_text("乙.pdf",exact=True).wait_for()
    n=estimate("balanced")
    assert n<=(ROOT/"乙.pdf").stat().st_size
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    page.screenshot(path=BUILD/"compression-mobile.png",full_page=True)
    page.set_viewport_size({"width":1280,"height":850})
    replacement_pdf=save("ui-replaced.pdf")
    assert replacement_pdf.stat().st_size==n and labels(replacement_pdf)==["D"]
    before=len(jobs)
    choose("compress","甲.pdf")
    assert save("ui-immediate.pdf").stat().st_size==expected
    assert len(jobs)==before+1, (before,len(jobs))
    if "--scan" in sys.argv:
        scan=Path(sys.argv[sys.argv.index("--scan")+1]).resolve()
        choose("compress",scan)
        n=estimate("small")
        page.click("#compare")
        page.get_by_text("已对比全部",exact=True).wait_for(timeout=240000)
        assert page.is_checked('input[value="small"]')
        assert page.locator("#estimate strong").inner_text()==page.locator('[data-level="small"]').inner_text()
        print("Full comparison",page.locator(".level-size").all_inner_texts(),flush=True)
        page.screenshot(path=BUILD/"scan-preview.png",full_page=True)
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.screenshot(path=BUILD/"scan-mobile.png",full_page=True)
        page.set_viewport_size({"width":1280,"height":850})
        compressed=save("ui-scan.pdf")
        assert compressed.stat().st_size==n<=scan.stat().st_size
        assert len(PdfReader(compressed).pages)==len(PdfReader(scan).pages)
    choose("to_word","甲.pdf")
    with zipfile.ZipFile(save("ui-word.docx")) as z:
        assert "中文排版测试" in z.read("word/document.xml").decode()
    choose("to_word","甲.pdf")
    page.click("[value=picture]")
    with zipfile.ZipFile(save("ui-picture.docx")) as z:
        assert z.read("word/document.xml").count(b"<w:drawing>")==3
    page.evaluate("""content=>{
        const d = new DataTransfer();
        const bytes = Uint8Array.from(atob(content), c => c.charCodeAt(0));
        d.items.add(new File([bytes], 'sample.pdf', {type:'application/pdf'}));
        document.querySelector('#quick').dispatchEvent(new DragEvent('drop',{dataTransfer:d}));
    }""", base64.b64encode((ROOT/"乙.pdf").read_bytes()).decode())
    page.locator(".choice").first.click()
    page.wait_for_selector(".file")
    assert labels(save("ui-drop.pdf"))==["D"]
    if "--skip-word" not in sys.argv:
        choose("to_pdf","样本.docx")
        pdf=PdfReader(save("ui-export.pdf"))
        assert len(pdf.pages)==2 and "42" in pdf.pages[0].extract_text()
    assert not errors,errors
    print("All UI tests passed.",flush=True)


try:
    for i in range(240):
        if port.exists() and port.stat().st_size:
            break
        if proc.poll() is not None:
            raise RuntimeError("Server startup failed")
        time.sleep(.25)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",headless=True)
        try:
            run(browser.new_page(viewport={"width":1280,"height":850}, accept_downloads=True))
        finally:
            browser.close()
finally:
    port.unlink(missing_ok=True)
    proc.wait(timeout=30)
