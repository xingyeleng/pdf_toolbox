"""Local-only web UI for the PDF toolbox."""
import logging
import multiprocessing
import os
import secrets
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

from flask import Flask, Response, abort, jsonify, render_template, request
from waitress import create_server

import engine


app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=512 * 1024 * 1024, TRUSTED_HOSTS=["127.0.0.1", "localhost"])
TOKEN = secrets.token_urlsafe(32)
busy = threading.Lock()  # PyMuPDF documents must not be accessed from parallel threads.
last_visit = time.monotonic()


@app.before_request
def protect():
    global last_visit
    if request.method == "POST":
        if request.headers.get("X-Local-Token") != TOKEN:
            abort(403)
        last_visit = time.monotonic()


@app.after_request
def headers(response):
    response.headers.update({
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
    })
    return response


@app.get("/")
def home():
    return render_template("index.html", token=TOKEN)


@app.post("/ping")
def ping():
    return "", 204


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="文件总大小超过 512 MB，请分批处理。"), 413


def run_job(conn, tool, paths, options, folder):
    try:
        output, count = engine.process(tool, paths, options, folder)
        conn.send((output, count, None))
    except engine.InputError as exc:
        conn.send((None, 0, str(exc)))
    except Exception:
        logging.exception("Conversion failed")
        conn.send((None, 0, "转换未完成。请检查文件是否损坏、加密，或尝试其他模式。"))
    finally:
        conn.close()


def isolated_job(*args):
    # Isolate native PDF parsers and office automation from the UI server.
    receive, send = multiprocessing.Pipe(False)
    worker = multiprocessing.Process(target=run_job, args=(send, *args))
    worker.start()
    send.close()
    try:
        if not receive.poll(300):
            raise engine.InputError("处理超过 5 分钟，请拆分文件后重试。")
        output, count, error = receive.recv()
        if error:
            raise engine.InputError(error)
        return output, count
    finally:
        receive.close()
        worker.join(2)
        if worker.is_alive():
            worker.terminate()
            worker.join()
        worker.close()


def stream_result(directory, path):
    try:
        with path.open("rb") as f:
            while chunk := f.read(256 * 1024):
                yield chunk
    finally:
        directory.cleanup()


@app.post("/inspect")
@app.post("/process")
def handle():
    global last_visit
    directory = tempfile.TemporaryDirectory(prefix="paper-pdf-", ignore_cleanup_errors=True)
    folder = Path(directory.name)
    streaming = False
    try:
        tool = request.form.get("tool", "")
        if tool not in {"merge", "split", "compress", "to_pdf", "to_word"}:
            raise engine.InputError("工具不存在。")
        allowed = {".docx", ".doc"} if tool == "to_pdf" else {".pdf"}
        files = request.files.getlist("files")
        if not files:
            raise engine.InputError("请先选择文件。")
        paths = []
        for i, upload in enumerate(files):
            suffix = Path(upload.filename or "").suffix.lower()
            if suffix not in allowed:
                raise engine.InputError("请选择正确的文件格式。")
            target = folder / f"input{i}{suffix}"
            upload.save(target)
            paths.append(target)
        with busy:
            if request.path == "/inspect":
                return jsonify(engine.inspect_file(paths[0], 36 if tool == "split" else 1))
            path, count = isolated_job(tool, paths, request.form.to_dict(), folder)
            mime = {".pdf": "application/pdf", ".zip": "application/zip",
                    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
            response = Response(stream_result(directory, path), mimetype=mime[path.suffix])
            response.content_length = path.stat().st_size
            response.headers["X-Count"] = str(count)
            response.headers["X-Extension"] = path.suffix
            streaming = True
            return response
    except engine.InputError as exc:
        return jsonify(error=str(exc)), 400
    except (OSError, EOFError, RuntimeError):
        logging.exception("Cannot process input")
        return jsonify(error="处理失败，请检查文件能否正常打开及磁盘空间是否充足。"), 400
    finally:
        last_visit = time.monotonic()
        if not streaming:
            directory.cleanup()


def main():
    server = create_server(app, host="127.0.0.1", port=0, channel_timeout=360,
                           max_request_body_size=514 * 1024 * 1024)
    url = f"http://127.0.0.1:{server.effective_port}/"
    if os.getenv("PAPER_TEST"):
        Path("build").mkdir(exist_ok=True)
        Path("build/test-port.txt").write_text(url, encoding="ascii")
        if sys.stdout:
            print(url, flush=True)
    else:
        if sys.stdout:
            print("JXQi PDF  " + url, flush=True)
        webbrowser.open(url)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while thread.is_alive():
            thread.join(5)
            if os.getenv("PAPER_TEST") and not Path("build/test-port.txt").exists():
                break
            if not busy.locked() and time.monotonic() - last_visit > 180:
                break
    except KeyboardInterrupt:
        pass
    finally:
        server.close()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
