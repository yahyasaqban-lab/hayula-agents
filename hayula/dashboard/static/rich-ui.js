/* Hayula Rich UI — Safe, Zero-Dep, CSP-Compliant Inline Micro-Widget Renderer
 * Parses fenced ```openui-lang / ```hayula-ui blocks with hoisting, reactive $variables,
 * built-in @functions, and SVG charts using strictly safe DOM APIs (no eval, no innerHTML).
 */
(function (rootScope) {
  'use strict';

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const BLOCK_RE = /```(?:openui-lang|hayula-ui)\s*\n([\s\S]*?)```/g;
  const PALETTE = {
    brand: '#f59e0b',
    blue: '#3b82f6',
    green: '#22c55e',
    purple: '#a855f7',
    teal: '#14b8a6',
    red: '#ef4444',
    pink: '#ec4899',
    yellow: '#eab308',
    cyan: '#06b6d4',
    bluedeep: '#1d4ed8',
    gray: '#94a3b8',
  };
  const SERIES_COLORS = [
    PALETTE.brand, PALETTE.blue, PALETTE.green, PALETTE.purple,
    PALETTE.teal, PALETTE.pink, PALETTE.cyan, PALETTE.yellow,
  ];

  /* ── Tokenizer ─────────────────────────────────────────── */
  function tokenize(src) {
    const tokens = [];
    let i = 0;
    const n = src.length;
    while (i < n) {
      const ch = src[i];
      if (ch === ' ' || ch === '\t' || ch === '\r') { i++; continue; }
      if (ch === '\n') { tokens.push({ type: 'NL', val: '\n' }); i++; continue; }
      if (ch === '/' && src[i + 1] === '/') {
        while (i < n && src[i] !== '\n') i++;
        continue;
      }
      if (ch === '"') {
        let s = '';
        i++;
        while (i < n && src[i] !== '"') {
          if (src[i] === '\\' && i + 1 < n) {
            const nxt = src[i + 1];
            s += nxt === 'n' ? '\n' : nxt === 't' ? '\t' : nxt;
            i += 2;
          } else {
            s += src[i++];
          }
        }
        if (i < n) i++;
        tokens.push({ type: 'STR', val: s });
        continue;
      }
      if (/[0-9]/.test(ch) || (ch === '.' && /[0-9]/.test(src[i + 1] || ''))) {
        let num = '';
        while (i < n && /[0-9.]/.test(src[i])) num += src[i++];
        tokens.push({ type: 'NUM', val: parseFloat(num) });
        continue;
      }
      if (/[A-Za-z_$@]/.test(ch)) {
        let id = ch;
        i++;
        while (i < n && /[A-Za-z0-9_$]/.test(src[i])) id += src[i++];
        if (id === 'true') tokens.push({ type: 'BOOL', val: true });
        else if (id === 'false') tokens.push({ type: 'BOOL', val: false });
        else if (id === 'null') tokens.push({ type: 'NULL', val: null });
        else tokens.push({ type: 'ID', val: id });
        continue;
      }
      const two = src.slice(i, i + 2);
      if (['==', '!=', '<=', '>=', '&&', '||'].includes(two)) {
        tokens.push({ type: 'OP', val: two });
        i += 2;
        continue;
      }
      if ('=+-*/%<>!?:()[]{},.'.includes(ch)) {
        tokens.push({ type: 'PUNC', val: ch });
        i++;
        continue;
      }
      i++;
    }
    tokens.push({ type: 'EOF', val: '' });
    return tokens;
  }

  /* ── Recursive-Descent Parser (with hoisting) ──────────── */
  function parseProgram(src) {
    const tokens = tokenize(src);
    let pos = 0;
    const peek = () => tokens[pos] || { type: 'EOF', val: '' };
    const next = () => tokens[pos++] || { type: 'EOF', val: '' };
    const skipNL = () => { while (peek().type === 'NL') next(); };
    const matchPunc = (v) => {
      if (peek().type === 'PUNC' && peek().val === v) { next(); return true; }
      return false;
    };

    function parseExpr() { return parseTernary(); }
    function parseTernary() {
      let node = parseOr();
      if (matchPunc('?')) {
        const t = parseExpr();
        matchPunc(':');
        const f = parseExpr();
        return { kind: 'ternary', cond: node, thenBranch: t, elseBranch: f };
      }
      return node;
    }
    function parseOr() {
      let left = parseAnd();
      while (peek().type === 'OP' && peek().val === '||') {
        const op = next().val;
        left = { kind: 'bin', op, left, right: parseAnd() };
      }
      return left;
    }
    function parseAnd() {
      let left = parseEq();
      while (peek().type === 'OP' && peek().val === '&&') {
        const op = next().val;
        left = { kind: 'bin', op, left, right: parseEq() };
      }
      return left;
    }
    function parseEq() {
      let left = parseRel();
      while (peek().type === 'OP' && (peek().val === '==' || peek().val === '!=')) {
        const op = next().val;
        left = { kind: 'bin', op, left, right: parseRel() };
      }
      return left;
    }
    function parseRel() {
      let left = parseAdd();
      while (
        (peek().type === 'OP' && (peek().val === '<=' || peek().val === '>=')) ||
        (peek().type === 'PUNC' && (peek().val === '<' || peek().val === '>'))
      ) {
        const op = next().val;
        left = { kind: 'bin', op, left, right: parseAdd() };
      }
      return left;
    }
    function parseAdd() {
      let left = parseMul();
      while (peek().type === 'PUNC' && (peek().val === '+' || peek().val === '-')) {
        const op = next().val;
        left = { kind: 'bin', op, left, right: parseMul() };
      }
      return left;
    }
    function parseMul() {
      let left = parseUnary();
      while (peek().type === 'PUNC' && (peek().val === '*' || peek().val === '/' || peek().val === '%')) {
        const op = next().val;
        left = { kind: 'bin', op, left, right: parseUnary() };
      }
      return left;
    }
    function parseUnary() {
      if (peek().type === 'PUNC' && (peek().val === '-' || peek().val === '!')) {
        const op = next().val;
        return { kind: 'unary', op, expr: parseUnary() };
      }
      return parsePostfix();
    }
    function parsePostfix() {
      let node = parsePrimary();
      for (;;) {
        if (matchPunc('(')) {
          const args = [];
          skipNL();
          while (peek().type !== 'EOF' && !(peek().type === 'PUNC' && peek().val === ')')) {
            args.push(parseExpr());
            skipNL();
            if (!matchPunc(',')) break;
            skipNL();
          }
          matchPunc(')');
          node = { kind: 'call', callee: node.kind === 'id' ? node.name : '', args };
        } else if (matchPunc('.')) {
          const prop = next().val;
          node = { kind: 'member', obj: node, prop };
        } else if (matchPunc('[')) {
          const idx = parseExpr();
          matchPunc(']');
          node = { kind: 'index', obj: node, idx };
        } else {
          break;
        }
      }
      return node;
    }
    function parsePrimary() {
      const tok = peek();
      if (tok.type === 'STR' || tok.type === 'NUM' || tok.type === 'BOOL' || tok.type === 'NULL') {
        next();
        return { kind: 'lit', value: tok.val };
      }
      if (tok.type === 'ID') {
        next();
        return { kind: 'id', name: tok.val };
      }
      if (matchPunc('(')) {
        skipNL();
        const e = parseExpr();
        skipNL();
        matchPunc(')');
        return e;
      }
      if (matchPunc('[')) {
        const items = [];
        skipNL();
        while (peek().type !== 'EOF' && !(peek().type === 'PUNC' && peek().val === ']')) {
          items.push(parseExpr());
          skipNL();
          if (!matchPunc(',')) break;
          skipNL();
        }
        matchPunc(']');
        return { kind: 'array', items };
      }
      if (matchPunc('{')) {
        const entries = [];
        skipNL();
        while (peek().type !== 'EOF' && !(peek().type === 'PUNC' && peek().val === '}')) {
          const kTok = next();
          const key = String(kTok.val);
          skipNL();
          matchPunc(':');
          skipNL();
          const val = parseExpr();
          entries.push([key, val]);
          skipNL();
          if (!matchPunc(',')) break;
          skipNL();
        }
        matchPunc('}');
        return { kind: 'object', entries };
      }
      next();
      return { kind: 'lit', value: null };
    }

    const defs = Object.create(null);
    const stateInits = Object.create(null);
    skipNL();
    while (peek().type !== 'EOF') {
      if (peek().type === 'ID') {
        const name = next().val;
        if (matchPunc('=')) {
          const expr = parseExpr();
          if (name.startsWith('$')) stateInits[name] = expr;
          else defs[name] = expr;
        } else {
          while (peek().type !== 'NL' && peek().type !== 'EOF') next();
        }
      } else {
        next();
      }
      skipNL();
    }
    return { defs, stateInits };
  }

  /* ── Safe Evaluator ────────────────────────────────────── */
  function createEvaluator(program, state) {
    const cache = Object.create(null);
    const visiting = new Set();

    function evalBuiltIn(name, args) {
      const a0 = args[0];
      switch (name) {
        case '@Count': return Array.isArray(a0) ? a0.length : 0;
        case '@First': return Array.isArray(a0) ? a0[0] : null;
        case '@Last': return Array.isArray(a0) ? a0[a0.length - 1] : null;
        case '@Sum': return Array.isArray(a0) ? a0.reduce((s, v) => s + (Number(v) || 0), 0) : 0;
        case '@Avg': return Array.isArray(a0) && a0.length ? a0.reduce((s, v) => s + (Number(v) || 0), 0) / a0.length : 0;
        case '@Min': return Array.isArray(a0) && a0.length ? Math.min(...a0.map(Number)) : 0;
        case '@Max': return Array.isArray(a0) && a0.length ? Math.max(...a0.map(Number)) : 0;
        case '@Round': {
          const dec = Number(args[1] || 0);
          const f = Math.pow(10, dec);
          return Math.round((Number(a0) || 0) * f) / f;
        }
        case '@Abs': return Math.abs(Number(a0) || 0);
        case '@Floor': return Math.floor(Number(a0) || 0);
        case '@Ceil': return Math.ceil(Number(a0) || 0);
        case '@Pow': return Math.pow(Number(a0) || 0, Number(args[1] || 0));
        case '@Format': {
          const num = Number(a0);
          if (!Number.isFinite(num)) return String(a0 ?? '');
          const dec = args[1] !== undefined && args[1] !== null ? Math.max(0, Math.min(8, Number(args[1]))) : 0;
          return num.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec });
        }
        case '@Sort': {
          if (!Array.isArray(a0)) return [];
          const field = args[1];
          const dir = args[2] === 'desc' ? -1 : 1;
          return [...a0].sort((x, y) => {
            const vx = field ? x?.[field] : x;
            const vy = field ? y?.[field] : y;
            return vx < vy ? -dir : vx > vy ? dir : 0;
          });
        }
        case '@Filter': {
          if (!Array.isArray(a0)) return [];
          const [, field, op, val] = args;
          return a0.filter((item) => {
            const v = item?.[field];
            if (op === '==') return v == val;
            if (op === '!=') return v != val;
            if (op === '>') return v > val;
            if (op === '<') return v < val;
            if (op === '>=') return v >= val;
            if (op === '<=') return v <= val;
            if (op === 'contains') return String(v ?? '').toLowerCase().includes(String(val ?? '').toLowerCase());
            return false;
          });
        }
        default: return null;
      }
    }

    function evalNode(node, locals) {
      if (!node) return null;
      switch (node.kind) {
        case 'lit': return node.value;
        case 'id': {
          if (locals && Object.prototype.hasOwnProperty.call(locals, node.name)) return locals[node.name];
          if (node.name.startsWith('$')) {
            return Object.prototype.hasOwnProperty.call(state, node.name) ? state[node.name] : null;
          }
          if (Object.prototype.hasOwnProperty.call(cache, node.name)) return cache[node.name];
          if (!Object.prototype.hasOwnProperty.call(program.defs, node.name)) return null;
          if (visiting.has(node.name)) return null;
          visiting.add(node.name);
          const v = evalNode(program.defs[node.name], null);
          visiting.delete(node.name);
          cache[node.name] = v;
          return v;
        }
        case 'array': return node.items.map((it) => evalNode(it, locals));
        case 'object': {
          const obj = {};
          for (const [k, v] of node.entries) obj[k] = evalNode(v, locals);
          return obj;
        }
        case 'member': {
          const target = evalNode(node.obj, locals);
          if (Array.isArray(target)) return target.map((el) => (el && typeof el === 'object' ? el[node.prop] : undefined));
          return target && typeof target === 'object' ? target[node.prop] : null;
        }
        case 'index': {
          const target = evalNode(node.obj, locals);
          const idx = evalNode(node.idx, locals);
          return target != null ? target[idx] : null;
        }
        case 'unary': {
          const v = evalNode(node.expr, locals);
          return node.op === '-' ? -Number(v) : !v;
        }
        case 'bin': {
          const l = evalNode(node.left, locals);
          const r = evalNode(node.right, locals);
          switch (node.op) {
            case '+': return (typeof l === 'string' || typeof r === 'string') ? String(l ?? '') + String(r ?? '') : Number(l) + Number(r);
            case '-': return Number(l) - Number(r);
            case '*': return Number(l) * Number(r);
            case '/': return Number(r) === 0 ? 0 : Number(l) / Number(r);
            case '%': return Number(r) === 0 ? 0 : Number(l) % Number(r);
            case '==': return l == r;
            case '!=': return l != r;
            case '<': return l < r;
            case '>': return l > r;
            case '<=': return l <= r;
            case '>=': return l >= r;
            case '&&': return Boolean(l && r);
            case '||': return Boolean(l || r);
            default: return null;
          }
        }
        case 'ternary':
          return evalNode(node.cond, locals) ? evalNode(node.thenBranch, locals) : evalNode(node.elseBranch, locals);
        case 'call': {
          if (node.callee === '@Each') {
            const arr = evalNode(node.args[0], locals);
            const varName = node.args[1]?.kind === 'lit' ? String(node.args[1].value) : (node.args[1]?.name || 'item');
            const tmpl = node.args[2];
            if (!Array.isArray(arr) || !tmpl) return [];
            return arr.map((el) => evalNode(tmpl, Object.assign({}, locals || {}, { [varName]: el })));
          }
          if (node.callee.startsWith('@')) {
            return evalBuiltIn(node.callee, node.args.map((a) => evalNode(a, locals)));
          }
          // Component call — preserve $binding variable names on args
          const evalArgs = node.args.map((a) => evalNode(a, locals));
          const bindings = node.args.map((a) => (a && a.kind === 'id' && a.name.startsWith('$') ? a.name : null));
          return { __comp: node.callee, args: evalArgs, bindings };
        }
        default: return null;
      }
    }

    return { evalNode };
  }

  /* ── Safe DOM & SVG Renderer ───────────────────────────── */
  function makeEl(doc, tag, cls, text) {
    const el = doc.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  function makeSvg(doc, tag, attrs) {
    const el = doc.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== undefined && v !== null) el.setAttribute(k, String(v));
      }
    }
    return el;
  }

  function fmtUnit(val, unit) {
    const n = Number(val);
    const s = Number.isFinite(n) ? (Math.abs(n) >= 1000 ? Math.round(n).toLocaleString() : String(Math.round(n * 100) / 100)) : String(val ?? '');
    if (!unit) return s;
    if (['$', '€', '£', '¥'].includes(unit)) return unit + s;
    return s + (unit === '%' ? '%' : ' ' + unit);
  }

  function renderChart(doc, args) {
    const [variant, data, xAxis, yAxis, title, unit, orientation] = args;
    const wrap = makeEl(doc, 'div', 'hrui-chart');
    if (title) wrap.appendChild(makeEl(doc, 'div', 'hrui-chart-title', title));
    if (!Array.isArray(data) || !data.length) {
      wrap.appendChild(makeEl(doc, 'div', 'hrui-muted', 'No data'));
      return wrap;
    }
    const series = Array.isArray(yAxis) ? yAxis : [yAxis];
    const allVals = [];
    for (const row of data) {
      for (const s of series) allVals.push(Number(row?.[s]) || 0);
    }
    const maxVal = Math.max(1, ...allVals);

    if (variant === 'bar' && orientation === 'horizontal') {
      const rowH = Math.max(24, series.length * 16 + 10);
      const h = data.length * rowH + 20;
      const w = 440;
      const labelW = 120;
      const plotW = w - labelW - 60;
      const svg = makeSvg(doc, 'svg', { viewBox: `0 0 ${w} ${h}`, class: 'hrui-svg' });
      data.forEach((row, idx) => {
        const y0 = 10 + idx * rowH;
        const lbl = makeSvg(doc, 'text', { x: labelW - 8, y: y0 + 13, 'text-anchor': 'end', class: 'hrui-axis-lbl' });
        lbl.textContent = String(row?.[xAxis] ?? '').slice(0, 18);
        svg.appendChild(lbl);
        series.forEach((s, si) => {
          const val = Math.max(0, Number(row?.[s]) || 0);
          const bw = Math.max(2, (val / maxVal) * plotW);
          const by = y0 + si * 15;
          svg.appendChild(makeSvg(doc, 'rect', {
            x: labelW, y: by, width: bw, height: 12, rx: 3,
            fill: SERIES_COLORS[si % SERIES_COLORS.length],
          }));
          const vl = makeSvg(doc, 'text', { x: labelW + bw + 5, y: by + 10, class: 'hrui-val-lbl' });
          vl.textContent = fmtUnit(val, unit);
          svg.appendChild(vl);
        });
      });
      wrap.appendChild(svg);
    } else if (variant === 'line') {
      const w = 440, h = 190, padL = 44, padR = 16, padT = 16, padB = 30;
      const plotW = w - padL - padR, plotH = h - padT - padB;
      const svg = makeSvg(doc, 'svg', { viewBox: `0 0 ${w} ${h}`, class: 'hrui-svg' });
      svg.appendChild(makeSvg(doc, 'line', { x1: padL, y1: padT + plotH, x2: padL + plotW, y2: padT + plotH, class: 'hrui-grid' }));
      series.forEach((s, si) => {
        const pts = data.map((row, idx) => {
          const x = padL + (data.length === 1 ? plotW / 2 : (idx / (data.length - 1)) * plotW);
          const y = padT + plotH - ((Number(row?.[s]) || 0) / maxVal) * plotH;
          return [x, y];
        });
        const d = pts.map((p, idx) => `${idx === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
        svg.appendChild(makeSvg(doc, 'path', { d, fill: 'none', stroke: SERIES_COLORS[si % SERIES_COLORS.length], 'stroke-width': 2.2 }));
        pts.forEach((p) => {
          svg.appendChild(makeSvg(doc, 'circle', { cx: p[0].toFixed(1), cy: p[1].toFixed(1), r: 3.2, fill: SERIES_COLORS[si % SERIES_COLORS.length] }));
        });
      });
      data.forEach((row, idx) => {
        const x = padL + (data.length === 1 ? plotW / 2 : (idx / (data.length - 1)) * plotW);
        const lbl = makeSvg(doc, 'text', { x, y: h - 8, 'text-anchor': 'middle', class: 'hrui-axis-lbl' });
        lbl.textContent = String(row?.[xAxis] ?? '').slice(0, 10);
        svg.appendChild(lbl);
      });
      wrap.appendChild(svg);
    } else {
      const w = 440, h = 190, padL = 40, padR = 16, padT = 16, padB = 30;
      const plotW = w - padL - padR, plotH = h - padT - padB;
      const groupW = plotW / data.length;
      const barW = Math.max(6, Math.min(32, (groupW - 10) / series.length));
      const svg = makeSvg(doc, 'svg', { viewBox: `0 0 ${w} ${h}`, class: 'hrui-svg' });
      svg.appendChild(makeSvg(doc, 'line', { x1: padL, y1: padT + plotH, x2: padL + plotW, y2: padT + plotH, class: 'hrui-grid' }));
      data.forEach((row, idx) => {
        const gx = padL + idx * groupW + (groupW - barW * series.length) / 2;
        series.forEach((s, si) => {
          const val = Math.max(0, Number(row?.[s]) || 0);
          const bh = Math.max(2, (val / maxVal) * plotH);
          const bx = gx + si * barW;
          const by = padT + plotH - bh;
          svg.appendChild(makeSvg(doc, 'rect', {
            x: bx, y: by, width: Math.max(4, barW - 2), height: bh, rx: 3,
            fill: SERIES_COLORS[si % SERIES_COLORS.length],
          }));
        });
        const lbl = makeSvg(doc, 'text', { x: padL + idx * groupW + groupW / 2, y: h - 8, 'text-anchor': 'middle', class: 'hrui-axis-lbl' });
        lbl.textContent = String(row?.[xAxis] ?? '').slice(0, 12);
        svg.appendChild(lbl);
      });
      wrap.appendChild(svg);
    }

    if (series.length > 1) {
      const leg = makeEl(doc, 'div', 'hrui-legend');
      series.forEach((s, si) => {
        const item = makeEl(doc, 'span', 'hrui-legend-item');
        const sw = makeSvg(doc, 'svg', { width: 10, height: 10, viewBox: '0 0 10 10' });
        sw.appendChild(makeSvg(doc, 'rect', { width: 10, height: 10, rx: 2, fill: SERIES_COLORS[si % SERIES_COLORS.length] }));
        item.appendChild(sw);
        item.appendChild(makeEl(doc, 'span', '', s));
        leg.appendChild(item);
      });
      wrap.appendChild(leg);
    }
    return wrap;
  }

  function renderPieChart(doc, args) {
    const [data, title] = args;
    const wrap = makeEl(doc, 'div', 'hrui-chart');
    if (title) wrap.appendChild(makeEl(doc, 'div', 'hrui-chart-title', title));
    if (!Array.isArray(data) || !data.length) return wrap;
    const total = data.reduce((s, d) => s + Math.max(0, Number(d?.value) || 0), 0) || 1;
    const svg = makeSvg(doc, 'svg', { viewBox: '0 0 160 160', class: 'hrui-pie-svg' });
    let angle = -Math.PI / 2;
    const cx = 80, cy = 80, r = 64;
    const leg = makeEl(doc, 'div', 'hrui-legend');
    data.forEach((d, idx) => {
      const val = Math.max(0, Number(d?.value) || 0);
      const frac = val / total;
      const nextAngle = angle + frac * Math.PI * 2;
      const x1 = cx + r * Math.cos(angle), y1 = cy + r * Math.sin(angle);
      const x2 = cx + r * Math.cos(nextAngle), y2 = cy + r * Math.sin(nextAngle);
      const large = frac > 0.5 ? 1 : 0;
      const color = SERIES_COLORS[idx % SERIES_COLORS.length];
      if (frac >= 0.999) {
        svg.appendChild(makeSvg(doc, 'circle', { cx, cy, r, fill: color }));
      } else if (frac > 0) {
        svg.appendChild(makeSvg(doc, 'path', {
          d: `M${cx},${cy} L${x1.toFixed(2)},${y1.toFixed(2)} A${r},${r} 0 ${large},1 ${x2.toFixed(2)},${y2.toFixed(2)} Z`,
          fill: color,
        }));
      }
      angle = nextAngle;
      const item = makeEl(doc, 'span', 'hrui-legend-item');
      const sw = makeSvg(doc, 'svg', { width: 10, height: 10, viewBox: '0 0 10 10' });
      sw.appendChild(makeSvg(doc, 'rect', { width: 10, height: 10, rx: 2, fill: color }));
      item.appendChild(sw);
      item.appendChild(makeEl(doc, 'span', '', `${d?.name ?? ''} (${Math.round(frac * 100)}%)`));
      leg.appendChild(item);
    });
    const row = makeEl(doc, 'div', 'hrui-pie-row');
    row.appendChild(svg);
    row.appendChild(leg);
    wrap.appendChild(row);
    return wrap;
  }

  function mountBlock(container, src) {
    const doc = container.ownerDocument;
    const program = parseProgram(src);
    const state = Object.create(null);

    // Initialize reactive $variables
    const initEval = createEvaluator(program, state);
    for (const [k, expr] of Object.entries(program.stateInits)) {
      state[k] = initEval.evalNode(expr, null);
    }

    const host = makeEl(doc, 'div', 'hrui-root');
    host.setAttribute('dir', 'auto');
    container.appendChild(host);

    function rerender(focusKey) {
      const ev = createEvaluator(program, state);
      const tree = program.defs.root ? ev.evalNode(program.defs.root, null) : null;
      host.textContent = '';
      if (!tree) {
        host.appendChild(makeEl(doc, 'pre', 'hrui-fallback', src));
        return;
      }
      host.appendChild(renderNode(tree));
      if (focusKey) {
        const target = host.querySelector(`[data-hrui-bind="${focusKey}"]`);
        if (target && typeof target.focus === 'function') target.focus();
      }
    }

    function appendChildren(parent, children) {
      if (children === null || children === undefined) return;
      if (Array.isArray(children)) {
        for (const c of children) appendChildren(parent, c);
      } else if (typeof children === 'object' && children.__comp) {
        parent.appendChild(renderNode(children));
      } else {
        parent.appendChild(makeEl(doc, 'span', '', String(children)));
      }
    }

    function renderNode(node) {
      if (node === null || node === undefined) return makeEl(doc, 'span', '');
      if (typeof node !== 'object' || !node.__comp) return makeEl(doc, 'span', '', String(node));
      const { __comp: name, args, bindings } = node;

      switch (name) {
        case 'Column': {
          const el = makeEl(doc, 'div', `hrui-col hrui-gap-${args[1] || 'md'}`);
          appendChildren(el, args[0]);
          return el;
        }
        case 'Row': {
          const el = makeEl(doc, 'div', `hrui-row hrui-gap-${args[1] || 'md'}`);
          appendChildren(el, args[0]);
          return el;
        }
        case 'Card': {
          const el = makeEl(doc, 'div', 'hrui-card');
          if (args[1]) el.appendChild(makeEl(doc, 'div', 'hrui-card-title', args[1]));
          if (args[2]) el.appendChild(makeEl(doc, 'div', 'hrui-muted', args[2]));
          appendChildren(el, args[0]);
          return el;
        }
        case 'StatisticCard': {
          const [title, value, label, swatchColor, valueVariant, metrics] = args;
          const el = makeEl(doc, 'div', 'hrui-stat');
          const hdr = makeEl(doc, 'div', 'hrui-stat-hdr');
          if (swatchColor && PALETTE[swatchColor]) {
            const dot = makeSvg(doc, 'svg', { width: 10, height: 10, viewBox: '0 0 10 10' });
            dot.appendChild(makeSvg(doc, 'circle', { cx: 5, cy: 5, r: 4, fill: PALETTE[swatchColor] }));
            hdr.appendChild(dot);
          }
          hdr.appendChild(makeEl(doc, 'span', 'hrui-stat-title', title || ''));
          el.appendChild(hdr);
          el.appendChild(makeEl(doc, 'div', `hrui-stat-val hrui-var-${valueVariant || 'default'}`, value ?? ''));
          if (label) el.appendChild(makeEl(doc, 'div', 'hrui-muted', label));
          if (Array.isArray(metrics)) {
            const list = makeEl(doc, 'div', 'hrui-stat-metrics');
            for (const m of metrics) {
              const row = makeEl(doc, 'div', 'hrui-stat-mrow');
              row.appendChild(makeEl(doc, 'span', 'hrui-muted', m?.label ?? ''));
              row.appendChild(makeEl(doc, 'strong', '', m?.value ?? ''));
              list.appendChild(row);
            }
            el.appendChild(list);
          }
          return el;
        }
        case 'Alert': {
          const el = makeEl(doc, 'div', `hrui-alert hrui-alert-${args[2] || 'info'}`);
          if (args[1]) el.appendChild(makeEl(doc, 'div', 'hrui-alert-title', args[1]));
          appendChildren(el, args[0]);
          return el;
        }
        case 'Badge': {
          const el = makeEl(doc, 'span', `hrui-badge hrui-badge-${args[1] || 'default'}`);
          appendChildren(el, args[0]);
          return el;
        }
        case 'Typography':
          return makeEl(doc, 'div', `hrui-typo hrui-var-${args[1] || 'default'} hrui-sz-${args[2] || 'default'}`, args[0] ?? '');
        case 'Markdown':
          return makeEl(doc, 'div', 'hrui-md', args[0] ?? '');
        case 'Swatch': {
          const el = makeEl(doc, 'span', 'hrui-legend-item');
          const sw = makeSvg(doc, 'svg', { width: 10, height: 10, viewBox: '0 0 10 10' });
          sw.appendChild(makeSvg(doc, 'rect', { width: 10, height: 10, rx: 2, fill: PALETTE[args[0]] || PALETTE.gray }));
          el.appendChild(sw);
          if (args[1]) el.appendChild(makeEl(doc, 'span', '', args[1]));
          return el;
        }
        case 'Checklist': {
          const [items, title] = args;
          const bind = bindings[2];
          const checkedSet = new Set(Array.isArray(bind ? state[bind] : args[2]) ? (bind ? state[bind] : args[2]) : []);
          const box = makeEl(doc, 'div', 'hrui-card hrui-checklist');
          if (title) box.appendChild(makeEl(doc, 'div', 'hrui-card-title', title));
          const addItem = (item, nested) => {
            if (!item || typeof item !== 'object') return;
            const label = makeEl(doc, 'label', nested ? 'hrui-chk-row hrui-chk-sub' : 'hrui-chk-row');
            const cb = doc.createElement('input');
            cb.type = 'checkbox';
            const txt = String(item.text || '');
            cb.checked = bind ? checkedSet.has(txt) : Boolean(item.checked);
            cb.addEventListener('change', () => {
              if (bind) {
                const nextSet = new Set(Array.isArray(state[bind]) ? state[bind] : []);
                if (cb.checked) nextSet.add(txt); else nextSet.delete(txt);
                state[bind] = Array.from(nextSet);
                rerender();
              } else {
                item.checked = cb.checked;
              }
            });
            label.appendChild(cb);
            label.appendChild(makeEl(doc, 'span', cb.checked ? 'hrui-chk-done' : '', txt));
            box.appendChild(label);
            if (Array.isArray(item.children)) {
              for (const sub of item.children) addItem(sub, true);
            }
          };
          if (Array.isArray(items)) items.forEach((it) => addItem(it, false));
          return box;
        }
        case 'Slider': {
          const [label, min, max, value, step, unit] = args;
          const bind = bindings[3];
          const cur = Number(bind ? state[bind] : (value ?? min ?? 0));
          const wrap = makeEl(doc, 'div', 'hrui-ctrl');
          const hdr = makeEl(doc, 'div', 'hrui-ctrl-hdr');
          hdr.appendChild(makeEl(doc, 'span', '', label || ''));
          hdr.appendChild(makeEl(doc, 'strong', '', fmtUnit(cur, unit)));
          const inp = doc.createElement('input');
          inp.type = 'range';
          inp.className = 'hrui-slider';
          inp.min = String(min ?? 0);
          inp.max = String(max ?? 100);
          inp.step = String(step ?? 1);
          inp.value = String(cur);
          if (bind) inp.setAttribute('data-hrui-bind', bind);
          inp.addEventListener('input', () => {
            if (bind) { state[bind] = parseFloat(inp.value); rerender(bind); }
          });
          wrap.appendChild(hdr);
          wrap.appendChild(inp);
          return wrap;
        }
        case 'NumberInput': {
          const [label, value, min, max, step, unit] = args;
          const bind = bindings[1];
          const cur = Number(bind ? state[bind] : (value ?? 0));
          const wrap = makeEl(doc, 'div', 'hrui-ctrl');
          wrap.appendChild(makeEl(doc, 'div', 'hrui-ctrl-hdr', unit ? `${label || ''} (${unit})` : (label || '')));
          const inp = doc.createElement('input');
          inp.type = 'number';
          inp.className = 'hrui-input';
          if (min != null) inp.min = String(min);
          if (max != null) inp.max = String(max);
          if (step != null) inp.step = String(step);
          inp.value = String(cur);
          if (bind) inp.setAttribute('data-hrui-bind', bind);
          inp.addEventListener('change', () => {
            const v = parseFloat(inp.value);
            if (bind && Number.isFinite(v)) { state[bind] = v; rerender(bind); }
          });
          wrap.appendChild(inp);
          return wrap;
        }
        case 'Select': {
          const [label, options, value] = args;
          const bind = bindings[2];
          const cur = String((bind ? state[bind] : value) ?? (Array.isArray(options) ? options[0] : ''));
          const wrap = makeEl(doc, 'div', 'hrui-ctrl');
          if (label) wrap.appendChild(makeEl(doc, 'div', 'hrui-ctrl-hdr', label));
          const sel = doc.createElement('select');
          sel.className = 'hrui-select';
          if (bind) sel.setAttribute('data-hrui-bind', bind);
          if (Array.isArray(options)) {
            for (const opt of options) {
              const o = doc.createElement('option');
              o.value = String(opt);
              o.textContent = String(opt);
              if (String(opt) === cur) o.selected = true;
              sel.appendChild(o);
            }
          }
          sel.addEventListener('change', () => {
            if (bind) { state[bind] = sel.value; rerender(bind); }
          });
          wrap.appendChild(sel);
          return wrap;
        }
        case 'Chart': return renderChart(doc, args);
        case 'PieChart': return renderPieChart(doc, args);
        case 'Weather': {
          const [loc, cur, forecast] = args;
          const card = makeEl(doc, 'div', 'hrui-card');
          card.appendChild(makeEl(doc, 'div', 'hrui-card-title', loc || 'Weather'));
          if (cur && typeof cur === 'object') {
            card.appendChild(makeEl(doc, 'div', 'hrui-stat-val', `${cur.temperature ?? '--'}° ${cur.conditionLabel || cur.condition || ''}`));
          }
          if (Array.isArray(forecast) && forecast.length) {
            const row = makeEl(doc, 'div', 'hrui-row hrui-gap-sm');
            for (const d of forecast.slice(0, 7)) {
              const day = makeEl(doc, 'div', 'hrui-stat');
              day.appendChild(makeEl(doc, 'div', 'hrui-muted', d?.label ?? ''));
              day.appendChild(makeEl(doc, 'strong', '', `${d?.high ?? '-'}° / ${d?.low ?? '-'}°`));
              row.appendChild(day);
            }
            card.appendChild(row);
          }
          return card;
        }
        case 'Stock': {
          const [stocks, ranges] = args;
          const card = makeEl(doc, 'div', 'hrui-card');
          const row = makeEl(doc, 'div', 'hrui-row hrui-gap-sm');
          if (Array.isArray(stocks)) {
            for (const s of stocks.slice(0, 4)) {
              const vals = ranges?.[0]?.values?.[s.ticker];
              const last = Array.isArray(vals) && vals.length ? vals[vals.length - 1] : '';
              const st = makeEl(doc, 'div', 'hrui-stat');
              st.appendChild(makeEl(doc, 'div', 'hrui-stat-title', `${s.ticker || ''} · ${s.name || ''}`));
              st.appendChild(makeEl(doc, 'div', 'hrui-stat-val', last !== '' ? `${s.currency || ''} ${last}` : '—'));
              row.appendChild(st);
            }
          }
          card.appendChild(row);
          return card;
        }
        default: {
          const fb = makeEl(doc, 'div', 'hrui-card');
          appendChildren(fb, args[0]);
          return fb;
        }
      }
    }

    rerender();
    return { state, rerender };
  }

  function hasBlocks(text) {
    if (typeof text !== 'string') return false;
    BLOCK_RE.lastIndex = 0;
    return BLOCK_RE.test(text);
  }

  function renderInto(container, text) {
    const doc = container.ownerDocument;
    const raw = String(text || '');
    BLOCK_RE.lastIndex = 0;
    let last = 0;
    let m;
    while ((m = BLOCK_RE.exec(raw)) !== null) {
      const before = raw.slice(last, m.index).trim();
      if (before) container.appendChild(makeEl(doc, 'div', 'hrui-prose', before));
      mountBlock(container, m[1]);
      last = m.index + m[0].length;
    }
    const after = raw.slice(last).trim();
    if (after) container.appendChild(makeEl(doc, 'div', 'hrui-prose', after));
  }

  const api = {
    parseProgram,
    createEvaluator,
    hasBlocks,
    mountBlock,
    renderInto,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
  if (rootScope) {
    rootScope.HayulaRichUI = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
