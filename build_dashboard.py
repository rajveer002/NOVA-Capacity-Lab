"""Generate an offline HTML report from the checked-in experiment artifacts."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def generate():
    data={"bench":json.loads((ROOT/"benchmark.json").read_text(encoding="utf-8")),
          "recovery":json.loads((ROOT/"recovery-demo.json").read_text(encoding="utf-8"))}
    encoded=json.dumps(data,separators=(",",":")).replace("<","\\u003c")
    template=(ROOT/"dashboard.template.html").read_text(encoding="utf-8")
    if template.count("__DATA__")!=1: raise ValueError("Invalid template")
    dest=ROOT/"docs"/"index.html"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(template.replace("__DATA__",encoded),encoding="utf-8")
    return dest
if __name__=="__main__":
    print(generate())
