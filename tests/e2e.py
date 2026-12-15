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

    def cell(k): return pg.locator(f'.su-cell[aria-label^="Row {k[0]+1}, column {k[1]+1},"]')
    def key(k): return f"{k[0]},{k[1]}"
    KINDS = {
        "row": lambda a, e: a[0] == e[0] and a[1] != e[1],
        "column": lambda a, e: a[1] == e[1] and a[0] != e[0],
        "box-only": lambda a, e: a[0]//3 == e[0]//3 and a[1]//3 == e[1]//3 and a[0] != e[0] and a[1] != e[1],
    }
    failures = []

    def scenario(kind):
        grid = {(c["r"], c["c"]): c["v"] for c in cells(pg)}
        empties = [k for k, v in grid.items() if not v]
        m0 = marks(pg)
        for a in empties:
            used = {grid[k] for k in grid if grid[k] and peers(a, k)}
            for d in range(1, 10):
                if d in used: continue
                bs = [e for e in empties if KINDS[kind](a, e) and d not in m0[key(e)]]
                cc = [e for e in empties if e != a and not peers(a, e) and d not in m0[key(e)]]
                if bs and cc:
                    A, v, B, C = a, d, bs[0], cc[0]
                    break
            else:
                continue
            break
        else:
            print(f"[{kind}] SKIP: no suitable cells"); return
        pg.get_by_test_id("candidate-mode").click()
        for k in (B, C):
            cell(k).click(); pg.keyboard.press(str(v))
        pg.get_by_test_id("normal-mode").click()
        m = marks(pg)
        assert v in m[key(B)] and v in m[key(C)], "setup failed: marks not placed"
        cell(A).click(); pg.keyboard.press(str(v)); pg.wait_for_timeout(2500)
        m = marks(pg)
        sel = pg.locator(".su-cell.selected").get_attribute("aria-label")
        ok = (v not in m[key(B)]) and (v in m[key(C)]) and sel.startswith(f"Row {A[0]+1}, column {A[1]+1},")
        print(f"[{kind}] A={A} v={v} B={B}->{m[key(B)]} C={C}->{m[key(C)]} selected='{sel}' {'PASS' if ok else 'FAIL'}")
        if not ok: failures.append(kind)

    for kind in KINDS: scenario(kind)

    # multi-peer: one number should clear marks across row, column AND box at once
    grid = {(c["r"], c["c"]): c["v"] for c in cells(pg)}
    empties = [k for k, v in grid.items() if not v]
    m0 = marks(pg)
    found = None
    for a in empties:
        used = {grid[k] for k in grid if grid[k] and peers(a, k)}
        for d in range(1, 10):
            if d in used: continue
            picks = [next((e for e in empties if KINDS[k](a, e) and d not in m0[key(e)]), None) for k in KINDS]
            if all(picks): found = (a, d, picks); break
        if found: break
    if found:
        A, v, picks = found
        pg.get_by_test_id("candidate-mode").click()
        for k in picks: cell(k).click(); pg.keyboard.press(str(v))
        pg.get_by_test_id("normal-mode").click()
        cell(A).click(); pg.keyboard.press(str(v)); pg.wait_for_timeout(3500)
        m = marks(pg); left = [k for k in picks if v in m[key(k)]]
        print(f"[all-three] A={A} v={v} targets={picks} still_marked={left} {'PASS' if not left else 'FAIL'}")
        if left: failures.append("all-three")
    else:
        print("[all-three] SKIP: no suitable cells")

    if SHOT: pg.screenshot(path=SHOT)
    print("FAILED: " + ", ".join(failures) if failures else "ALL PASS")
    ctx.close()
    sys.exit(1 if failures else 0)
