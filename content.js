// NYT Sudoku: auto-remove manual candidates that a newly placed number rules out.
//
// DOM facts (from NYT's sudoku bundle):
//  - cells:        div.su-cell[data-cell], aria-label "Row r, column c, <value|empty|prefilled v>"
//  - cell value:   svg.su-cell__value[data-candidate=v] inside the cell
//  - candidates:   div.su-candidates (sibling of cells, same top/left style as its cell)
//                  containing svg.su-candidate[data-candidate=n]
//  - toggling:     click svg.su-candidate-button[data-candidate=n] in the SELECTED cell
(() => {
  const BOARD = '[role="grid"][aria-label="Sudoku puzzle"]';
  const raf = () => new Promise((r) => requestAnimationFrame(() => r()));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  let known = null;      // Map cellEl-key -> value, last seen
  let busy = false;
  let rerun = false;

  const readCells = (board) =>
    [...board.querySelectorAll('.su-cell')].map((el) => {
      const m = /Row (\d+), column (\d+)/.exec(el.getAttribute('aria-label') || '');
      const v = el.querySelector('.su-cell__value');
      return {
        el,
        row: m ? +m[1] - 1 : -1,
        col: m ? +m[2] - 1 : -1,
        value: v ? +v.getAttribute('data-candidate') : 0,
        prefilled: el.classList.contains('prefilled'),
      };
    });

  const snapshot = (cells) => {
    const m = new Map();
    for (const c of cells) m.set(c.row * 9 + c.col, c.value);
    return m;
  };

  const peers = (a, b) =>
    a !== b &&
    (a.row === b.row ||
      a.col === b.col ||
      (Math.floor(a.row / 3) === Math.floor(b.row / 3) &&
        Math.floor(a.col / 3) === Math.floor(b.col / 3)));

  // Candidate svgs of a cell, found through the cell's index in DOM order among EMPTY cells
  // (NYT renders one .su-candidates per empty cell, in the same order as the cells).
  const candidateMap = (board, cells) => {
    const boxes = [...board.querySelectorAll('.su-candidates')];
    const empties = cells.filter((c) => !c.value);
    const map = new Map();
    if (boxes.length === empties.length) {
      empties.forEach((c, i) => map.set(c, boxes[i]));
    }
    return map;
  };

  const lit = (box, n) => box && box.querySelector(`.su-candidate[data-candidate="${n}"]`);

  async function clearFor(board, placed) {
    // placed: [{row,col,value}] newly entered numbers
    const startSel = board.querySelector('.su-cell.selected');
    let cells = readCells(board);
    const jobs = [];
    const cmap = candidateMap(board, cells);
    for (const p of placed) {
      for (const c of cells) {
        if (c.value || !peers(p, c)) continue;
        if (lit(cmap.get(c), p.value)) jobs.push({ cell: c, n: p.value });
      }
    }
    for (const job of jobs) {
      job.cell.el.click();                       // select the cell
      await raf();
      const fresh = readCells(board);
      const box = candidateMap(board, fresh);
      const target = fresh.find((c) => c.row === job.cell.row && c.col === job.cell.col);
      const b = target && box.get(target);
      const btn = b && b.querySelector(`.su-candidate-button[data-candidate="${job.n}"]`);
      if (btn) { btn.dispatchEvent(new MouseEvent('click', { bubbles: true })); await raf(); }
    }
    if (startSel) { startSel.click(); await raf(); }
  }

  async function check() {
    const board = document.querySelector(BOARD);
    if (!board) return;
    if (busy) { rerun = true; return; }
    const cells = readCells(board);
    if (cells.length !== 81) return;
    const now = snapshot(cells);
    if (!known) { known = now; return; }
    const placed = [];
    for (const c of cells) {
      const prev = known.get(c.row * 9 + c.col) || 0;
      if (c.value && !prev && !c.prefilled) placed.push({ row: c.row, col: c.col, value: c.value });
    }
    known = now;
    if (!placed.length) return;
    busy = true;
    try { await clearFor(board, placed); } finally {
      await sleep(50);
      const b = document.querySelector(BOARD);
      if (b) known = snapshot(readCells(b));
      busy = false;
      if (rerun) { rerun = false; check(); }
    }
  }

  let timer = null;
  const schedule = () => { clearTimeout(timer); timer = setTimeout(check, 30); };
  new MutationObserver(() => { if (!busy) schedule(); }).observe(document.body, {
    childList: true, subtree: true, attributes: true, attributeFilter: ['aria-label', 'class'],
  });
  schedule();
})();
