"""Exercise the generated report in a real Chromium browser, with an isolated profile."""
import argparse
import html
import re
from pathlib import Path
import subprocess
import tempfile
from build_dashboard import ROOT, generate

CHECK = r"""<script>
(function(){
  const failures=[];
  function check(ok,msg){if(!ok)failures.push(msg)}
  try{
    const select=document.querySelector('#seed');
    const rows=document.querySelectorAll('#metrics tr');
    check(rows.length===9,'expected nine metric rows');
    check(document.querySelectorAll('#kpis .value').length===4,'expected four KPIs');
    check(document.querySelectorAll('#events tr').length>0,'missing recovery events');
    if(select.options.length>1){
      check(document.querySelector('#selection-context').textContent.includes('not a pooled percentile'),'aggregate note missing');
      const before=document.querySelector('#metrics').textContent;
      select.selectedIndex=1;
      select.dispatchEvent(new Event('change'));
      check(document.querySelector('#metrics').textContent!==before,'selection did not update report');
      check(document.querySelector('#selection-context').textContent.includes('Showing one experiment'),'selection note incorrect');
      select.selectedIndex=0;
      select.dispatchEvent(new Event('change'));
      check(document.querySelector('#metrics').textContent===before,'aggregate reset failed');
    } else {
      check(select.options.length===1 && select.disabled,'single-experiment selector not disabled');
      check(document.querySelector('#selection-context').textContent.includes('Showing one experiment'),'single experiment note incorrect');
    }
    const utilization=document.querySelector('#bars [role=meter]');
    check(utilization.getAttribute('aria-valuemax')==='100','wrong utilization scale');
    check(document.documentElement.scrollWidth<=window.innerWidth+1,'page overflows viewport');
  }catch(e){failures.push(String(e))}
  document.body.dataset.smokeResult=failures.length?'FAIL':'PASS';
  document.body.dataset.viewport=String(window.innerWidth);
  const result=document.createElement('pre');
  result.id='smoke-details';
  result.textContent=failures.join('; ');
  document.body.append(result);
})();
</script>"""

def verify(browser, width, source):
    with tempfile.TemporaryDirectory(prefix="capacity-browser-") as temp:
        root=Path(temp)
        report=source.read_text(encoding="utf-8").replace("</body>",CHECK+"</body>")
        # Fixed-width iframe tests actual document viewport, independent of browser
        # minimum window size. The parent records the child result after load.
        page=root/"smoke.html"
        wrapper=(
            '<!doctype html><html><body style="margin:0">'
            '<script>function inspect(frame){const b=frame.contentDocument.body;'
            'document.body.dataset.smokeResult=b.dataset.smokeResult||"MISSING";'
            'document.body.dataset.viewport=b.dataset.viewport||"0";'
            'document.getElementById("result").textContent=b.querySelector("#smoke-details")?.textContent||"";}</script>'
            '<pre id="result"></pre>'
            f'<iframe title="Report under test" style="border:0;width:{width}px;height:850px" '
            f'onload="inspect(this)" srcdoc="{html.escape(report,quote=True)}"></iframe></body></html>'
        )
        page.write_text(wrapper,encoding="utf-8")
        args=[str(browser),"--headless=new","--disable-gpu","--no-first-run",
              "--no-default-browser-check",f"--user-data-dir={root/'profile'}",
              "--window-size=1500,1000","--dump-dom",page.as_uri()]
        result=subprocess.run(args,capture_output=True,timeout=60)
        dom=result.stdout.decode("utf-8",errors="replace")
        body=re.search(r'<body[^>]*>',dom)
        attrs=body.group(0) if body else ""
        viewport=re.search(r'data-viewport="(\d+)"',attrs)
        actual=int(viewport.group(1)) if viewport else 0
        if result.returncode or 'data-smoke-result="PASS"' not in attrs or actual!=width:
            detail=re.search(r'<pre id="result">(.*?)</pre>',dom,re.S)
            raise RuntimeError(f"Browser check failed at {width}px (actual {actual}): {detail.group(1) if detail else result.stderr.decode(errors='replace')[-1000:]}")
        print(f"PASS: {source.name} at verified {actual}px viewport")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",required=True,type=Path)
    args=parser.parse_args()
    for width in (1280,390,320):
        verify(args.browser,width,ROOT/"docs/index.html")
    with tempfile.TemporaryDirectory() as temp:
        temp=Path(temp)
        benchmark=temp/"scenario.json"
        subprocess.run([__import__("sys").executable,str(ROOT/"nova_capacity.py"),"--scenario",str(ROOT/"examples/scenario.json"),"--output",str(benchmark)],check=True)
        report=generate(benchmark=benchmark,output=temp/"scenario.html")
        verify(args.browser,390,report)
