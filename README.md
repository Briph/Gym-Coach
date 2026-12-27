# Gym Coach

A mobile-first workout tracker: machine how-tos with animations, set logging, and a coach that sets your next weight, reps and sets.

- **In Claude:** published as a Claude artifact. Paste `index.html` into the Gym Coach chat to republish. Data syncs to your Claude account.
- **As a web page:** upload `index.html`, `manifest.webmanifest`, `icon.png` and `sw.js` to a public GitHub repo and turn on GitHub Pages (Settings → Pages → Deploy from a branch → `main`, `/ (root)`). Open the address in Safari, then Share → Add to Home Screen. Data is saved on that phone only, so use Settings → Copy backup now and then.

## Tests

```bash
pip install playwright && playwright install chromium   # once
cd tests
python3 test_sweep.py && python3 test_sync_mock.py && python3 test_guided.py && python3 test_pyramid.py && python3 test_fixes.py
```
