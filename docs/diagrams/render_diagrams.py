
import asyncio, os, re, sys, json
from playwright.async_api import async_playwright
BASE = sys.argv[1]
MM = open(os.environ.get("MERMAID_JS","/tmp/mm/mermaid.min.js")).read()
async def main():
    async with async_playwright() as p:
        b = await getattr(p, os.environ.get('PW_BROWSER','chromium')).launch()
        pg = await b.new_page()
        await pg.set_content("<html><body></body></html>")
        await pg.add_script_tag(content=MM)
        await pg.evaluate("mermaid.initialize({startOnLoad:false, theme:'base', securityLevel:'strict', themeVariables:{primaryColor:'#EEEDE9', primaryBorderColor:'#1B3139', primaryTextColor:'#1B3139', lineColor:'#1B3139', fontFamily:'Arial'}, flowchart:{htmlLabels:true}})")
        res = {}
        for f in sorted(os.listdir(f"{BASE}/mermaid")):
            src = open(f"{BASE}/mermaid/{f}").read()
            m = re.search(r"```mermaid\n(.*?)```", src, re.S)
            code = m.group(1)
            try:
                svg = await pg.evaluate("async (c)=>{const r=await mermaid.render('d'+Math.floor(Math.random()*1e9), c); return r.svg}", code)
                name = f[:-3]
                open(f"{BASE}/svg/{name}.svg","w").write(svg)
                title = src.splitlines()[0].lstrip("# ")
                html = f"""<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>
<style>body{{font-family:Arial,sans-serif;background:#F9F7F4;color:#1B3139;margin:0}}
header{{background:#1B3139;color:#fff;padding:16px 28px}}header h1{{margin:0;font-size:20px}}
header p{{margin:4px 0 0;font-size:12px;color:#FF3621}}main{{padding:24px;display:flex;justify-content:center}}
.card{{background:#fff;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.12);padding:24px;max-width:100%;overflow:auto}}</style></head>
<body><header><h1>{title}</h1><p>Clean Rooms SDK · Matthew Giglia | Field Engineering · v0.1 · 2026-12-07</p></header>
<main><div class="card">{svg}</div></main></body></html>"""
                open(f"{BASE}/html/{name}.html","w").write(html)
                res[f] = "ok"
            except Exception as e:
                res[f] = "ERROR: " + str(e)[:300]
        await b.close()
        print(json.dumps(res, indent=1))
asyncio.run(main())
