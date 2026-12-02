"""Exercise the generated report in a real Chromium browser, with an isolated profile."""
import argparse
from pathlib import Path
import subprocess
import tempfile
from build_dashboard import ROOT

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
    check(document.querySelector('#selection-context').textContent.includes('not a pooled percentile'),'aggregate note missing');
    const before=document.querySelector('#metrics').textContent;
    select.selectedIndex=1;
    select.dispatchEvent(new Event('change'));
    check(document.querySelector('#metrics').textContent!==before,'selection did not update report');
    check(document.querySelector('#selection-context').textContent.includes('Showing one experiment'),'selection note incorrect');
    select.selectedIndex=0;
    select.dispatchEvent(new Event('change'));
    check(document.querySelector('#metrics').textContent===before,'aggregate reset failed');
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

def verify(browser, width):
    with tempfile.TemporaryDirectory(prefix="nova-browser-") as temp:
        root=Path(temp)
        html=(ROOT/"docs/index.html").read_text(encoding="utf-8")
        page=root/"smoke.html"
        page.write_text(html.replace("</body>",CHECK+"</body>"),encoding="utf-8")
        args=[str(browser),"--headless=new","--disable-gpu","--no-first-run",
              "--no-default-browser-check",f"--user-data-dir={root/'profile'}",
              f"--window-size={width},900","--dump-dom",page.as_uri()]
        result=subprocess.run(args,capture_output=True,timeout=60)
        dom=result.stdout.decode("utf-8",errors="replace")
        if result.returncode or 'data-smoke-result="PASS"' not in dom:
            import re
            detail=re.search(r'<pre id="smoke-details">(.*?)</pre>',dom,re.S)
            raise RuntimeError(f"Browser check failed at {width}px: {detail.group(1) if detail else result.stderr.decode(errors='replace')[-1000:]}")
        import re
        viewport=re.search(r'data-viewport="(\d+)"',dom)
        print(f"PASS: requested {width}px; actual viewport {viewport.group(1) if viewport else 'unknown'}px")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",required=True,type=Path)
    args=parser.parse_args()
    for width in (1280,390):
        verify(args.browser,width)
