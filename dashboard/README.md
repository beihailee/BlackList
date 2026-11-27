# BlackList dashboard

The layout follows shadcn/ui's [Dashboard block](https://ui.shadcn.com/blocks/dashboard). Card, Button, Badge and Table are copied from the official New York v4 registry under the included MIT license. The research views read the project's existing `/api/overview` and CSV endpoints; the ``链上扩展`` (expansion) view renders the `expansion` block assembled by `scripts/expansion_overview.py` and degrades per block when an artifact is missing.

Start the existing launcher or run `python3 scripts/dashboard.py --live` from the project root. The checked-in `dist` contains the local runtime assets. The frontend rebuild was verified with Node.js 24 and npm 11:

```bash
cd dashboard
npm ci
npm run build
```
