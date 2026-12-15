"""E2E test: load the extension in Chromium and run it against the real NYT Sudoku page."""
import sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

EXT = str(Path(__file__).resolve().parent.parent)
SHOT = sys.argv[1] if len(sys.argv) > 1 else None

def cells(pg):
    return pg.evaluate("""() => [...document.querySelectorAll('.su-cell')].map(el => {
      const m = /Row (\\d+), column (\\d+)/.exec(el.getAttribute('aria-label'));
      const v = el.querySelector('.su-cell__value');
      return {r:+m[1]-1, c:+m[2]-1, v: v ? +v.getAttribute('data-candidate') : 0};
    })""")

def marks(pg):
    """Map (r,c) of each empty cell -> sorted list of pencil marks shown."""
    return pg.evaluate("""() => {
      const cs=[...document.querySelectorAll('.su-cell')].map(el=>{const m=/Row (\\d+), column (\\d+)/.exec(el.getAttribute('aria-label'));
        return {k:(+m[1]-1)+','+(+m[2]-1), v: !!el.querySelector('.su-cell__value')}}).filter(x=>!x.v);
      const bx=[...document.querySelectorAll('.su-candidates')]; const out={};
      cs.forEach((c,i)=>out[c.k]=[...bx[i].querySelectorAll('.su-candidate')].map(s=>+s.getAttribute('data-candidate')).sort());
      return out; }""")

def peers(a, b):
    return a != b and (a[0]==b[0] or a[1]==b[1] or (a[0]//3==b[0]//3 and a[1]//3==b[1]//3))

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        tempfile.mkdtemp(), channel="chromium", headless=True,
        args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"],
        viewport={"width": 1280, "height": 1000})
    pg = ctx.pages[0]
    pg.on("console", lambda m: print("console:", m.text) if "error" in m.type else None)
    pg.goto("https://www.nytimes.com/puzzles/sudoku"); pg.wait_for_timeout(3000)
    pg.get_by_role("button", name="Reject all").click()
    pg.get_by_role("button", name="Easy").click(); pg.wait_for_timeout(1500)
    for name in ("Play", "Continue", "Resume"):
        b = pg.get_by_role("button", name=name)
        if b.count(): b.first.click(); break
    pg.wait_for_selector(".su-cell", timeout=15000)
    pg.wait_for_timeout(1500)

    cs = cells(pg)
    grid = {(c["r"], c["c"]): c["v"] for c in cs}
    empties = [k for k, v in grid.items() if not v]
    # pick A and a legal digit v for it, plus peer-empty B and non-peer-empty C
    A = v = B = C = None
    for a in empties:
        used = {grid[k] for k in grid if grid[k] and peers(a, k)}
        for d in range(1, 10):
            if d in used: continue
            bs = [e for e in empties if peers(a, e)]
            cc = [e for e in empties if e != a and not peers(a, e)]
            if bs and cc: A, v, B, C = a, d, bs[0], cc[0]; break
        if A: break
    print(f"A={A} value={v}  peer B={B}  non-peer C={C}")

    def cell(k): return pg.locator(f'.su-cell[aria-label^="Row {k[0]+1}, column {k[1]+1},"]')
    pg.get_by_test_id("candidate-mode").click()          # candidate-entry mode
    for k in (B, C):
        cell(k).click(); pg.keyboard.press(str(v))
    pg.get_by_test_id("normal-mode").click()
    m = marks(pg); print("before:", f"B{B}={m[f'{B[0]},{B[1]}']}", f"C{C}={m[f'{C[0]},{C[1]}']}")
    assert v in m[f"{B[0]},{B[1]}"] and v in m[f"{C[0]},{C[1]}"], "setup failed: marks not placed"

    cell(A).click(); pg.keyboard.press(str(v)); pg.wait_for_timeout(2500)
    m = marks(pg); print("after: ", f"B{B}={m.get(f'{B[0]},{B[1]}')}", f"C{C}={m.get(f'{C[0]},{C[1]}')}")
    if SHOT: pg.screenshot(path=SHOT)
    assert v not in m[f"{B[0]},{B[1]}"], "FAIL: peer candidate was not cleared"
    assert v in m[f"{C[0]},{C[1]}"], "FAIL: unrelated candidate was wrongly cleared"
    print("PASS")
    ctx.close()
