# NYT Sudoku Auto-Clear Candidates

Chrome extension for https://www.nytimes.com/puzzles/sudoku. When you place a number,
that number is removed from the pencil-mark candidates of every empty cell in the same
row, column and 3x3 box.

## Install
1. Open `chrome://extensions`, enable **Developer mode**.
2. **Load unpacked** and select this folder.
3. Reload the NYT Sudoku page.

## Notes
- It works by selecting each affected cell and clicking its candidate, then re-selecting your cell, so each removal appears as an undo step.
- Desktop only (NYT hides the per-candidate click targets on touch devices).
- NYT can change its markup; selectors are at the top of `content.js`.
