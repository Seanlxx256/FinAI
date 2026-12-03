"""Smoke-test the local decision dashboard against an isolated decision journal."""
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

def check(journal):
    server=subprocess.Popen([sys.executable,"cli.py","decision-ops","--db",str(journal),"dashboard","--port","0"],
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        address=server.stdout.readline().strip().split()
        if not address:
            raise RuntimeError(server.stderr.read()[-400:])
        origin=address[-1].rstrip("/")
        with urlopen(origin+"/",timeout=3) as r:
            assert r.headers["Cache-Control"]=="no-store"
            home=r.read().decode()
        cases=re.findall(r'<a href="(/case/[0-9a-f]{64})">',home)
        checked=0
        for url in cases:
            with urlopen(origin+url,timeout=3) as r:
                doc=r.read().decode()
            if not all(label in doc for label in ("Vendor claim","Comparison","Evidence","Review","Revision")):
                raise AssertionError("missing case detail")
            checked+=1
        try:
            urlopen(origin+"/case/invalid",timeout=3)
        except HTTPError as error:
            assert error.code==404
        else:
            raise AssertionError("invalid route did not fail")
        if not checked:
            raise AssertionError("no decisions available to test")
        return {"bind":"127.0.0.1","list_http":200,"detail_pages_http_200":checked,"invalid_path_http":404,"cache":"no-store"}
    finally:
        server.terminate()
        server.communicate(timeout=5)

if __name__=="__main__":
    print(json.dumps(check(Path(sys.argv[1])),indent=2))
