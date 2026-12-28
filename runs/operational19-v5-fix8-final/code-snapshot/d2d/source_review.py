"""Read one pinned public original with a bounded offline secondary reader."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
from urllib.parse import urldefrag, urljoin, urlsplit

from .content.decode import decode_text, inflate
from .content.parse import parse_document
from .snapshots import pinned_pair, atomic_write

_TOOLS = Path(__file__).resolve().parents[1]/"tools"


def _run_local(command, directory, environment, seconds):
    # Kill the whole worker group on timeout, including the browser or compiler.
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=directory,
                          env=environment, start_new_session=True) as worker:
        try:
            out, _ = worker.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            os.killpg(worker.pid,signal.SIGKILL)
            worker.wait()
            return None, "worker_timeout"
    if worker.returncode or len(out) > 2_000_000:
        return None, "reader_unavailable"
    try:
        return json.loads(out), None
    except (UnicodeError, ValueError):
        return None, "invalid_reader_output"


def inspect(cache, url, sha, kind, page=1):
    if kind not in ("ocr","render") or type(page) is not int or not 1 <= page <= 1000:
        raise ValueError("select one valid reader and page")
    raw, meta, _ = pinned_pair(cache,url,sha)
    if len(raw)>12_000_000 or meta.get("http_status")!=200:
        raise ValueError("secondary reader requires an HTTP 200 snapshot within the 12 MB budget")
    parsed = parse_document(raw,url=url,content_type=meta.get("content_type",""),
                            content_encoding=meta.get("content_encoding",""),http_status=meta["http_status"])
    quality = parsed["quality_status"]
    report = {"url":url,"source_sha256":sha,"source_quality":quality,"source_fetched_at":meta.get("fetched_at"),
              "kind":kind,"page":page if kind=="ocr" else None,"review_required":True}
    if quality in ("access_challenge","error_page") or parsed["format"]!=("pdf" if kind=="ocr" else "html"):
        return dict(report,status="ineligible_source")
    # Pass only display, runtime and temporary-directory settings. No model or vendor credentials.
    env = {k:v for k,v in os.environ.items() if k in
           ("PATH","HOME","TMPDIR","LANG","LC_ALL","NODE_PATH","CA_EVIDENCE_CHROMIUM","PLAYWRIGHT_BROWSERS_PATH")}
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        if kind == "ocr":
            executable = shutil.which("swift") if sys.platform=="darwin" else None
            if not executable:
                return dict(report,status="reader_unavailable")
            source = directory/"page.pdf"
            source.write_bytes(inflate(raw,meta.get("content_encoding",""))[0])
            command = [executable,"-module-cache-path",str(directory/"modules"),str(_TOOLS/"review_pdf_page.swift"),str(source),str(page)]
        else:
            executable = shutil.which("node")
            if not executable:
                return dict(report,status="reader_unavailable")
            source = directory/"source.html"
            data = inflate(raw,meta.get("content_encoding",""))[0]
            source.write_text(decode_text(data,meta.get("content_type",""))["text"],encoding="utf-8")
            command = [executable,str(_TOOLS/"render_offline_source.cjs"),str(source)]
        result, error = _run_local(command,directory,env,90 if kind=="ocr" else 20)
    if error:
        return dict(report,status=error)
    if kind=="render":
        from .sources.issuer import link_date
        import re
        hints, directories = {}, set()
        for link in result.pop("links",[]):
            try:
                target = urldefrag(urljoin(url,link["href"])).url
                parts = urlsplit(target)
            except ValueError:
                continue
            if (parts.scheme!="https" or parts.netloc!=urlsplit(url).netloc or target==url
                    or not re.search(r"(?:dividend|distribution|declares|quarterly results)",link["label"],re.I)):
                continue
            if (re.fullmatch(r"(?:dividend(?:s| history| information)?|quarterly results|distributions?)",
                             link["label"].strip(),re.I)
                    or re.search(r"/(?:dividend-history|quarterly-results)(?:/default\.aspx)?/?$",parts.path,re.I)):
                directories.add(target)
                continue
            day = link_date(target,link["label"])
            hints[target] = {"url":target,"date_hint":str(day) if day else None}
        result.update(archive_enumeration="unproven",article_hints=list(hints.values())[:20],
                      directory_links=sorted(directories)[:20])
    text = ("\n".join(line["text"] for line in result["lines"]) if kind=="ocr" else result["text"]).strip()
    return dict(report, **result, status="review_text_available" if text else "no_review_text",
                text_sha256=hashlib.sha256(text.encode()).hexdigest(),text_chars=len(text))


def command(args):
    report = inspect(args.cache,args.url,args.sha256,args.kind,args.page)
    atomic_write(args.output,(json.dumps(report,indent=2,ensure_ascii=False)+"\n").encode())
    print(json.dumps({k:v for k,v in report.items() if k not in ("text","lines")},indent=2))
