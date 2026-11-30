// Atlas IKPS Jawa Timur: peta 2D yang dapat "diangkat" menjadi 3D.
// Murni canvas 2D + proyeksi ortografis, jadi tidak memerlukan layanan peta, CDN, atau kunci API.
const D2R = Math.PI / 180;
const HMAX = 40;          // tinggi kolom tertinggi (satuan peta)
const HMIN = 5;           // tinggi kolom terendah
const LIFT = 5;           // kenaikan saat disorot di 3D
const GREY = "#D3D9D2";
const BOX = { all: [0, 0, 555, 390], main: [0, 185, 397, 204] };
const FLAT_AREA = 14;      // cincin lebih kecil dari ini (satuan peta²) tidak diekstrusi
const TILT = [26 * D2R, 66 * D2R];
const START_TILT = 52 * D2R;
const START_YAW = -22 * D2R;
const LIGHT = (() => { const x = -0.45, y = 0.89, n = Math.hypot(x, y); return [x / n, y / n]; })();

const hex = (h) => {
  const s = h.replace("#", "");
  return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
};
const mixc = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const rgb = (c, k = 1) =>
  `rgb(${Math.max(0, Math.min(255, Math.round(c[0] * k)))},${Math.max(0, Math.min(255, Math.round(c[1] * k)))},${Math.max(0, Math.min(255, Math.round(c[2] * k)))})`;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const fmt = (v, d = 1) =>
  v == null || Number.isNaN(v) ? "—" : v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

function parsePath(d) {
  const rings = [];
  const re = /M([^MZ]*)Z/g;
  let m;
  while ((m = re.exec(d))) {
    const nums = m[1].trim().split(/[\s,]+/).map(Number);
    let n = nums.length >> 1;
    if (n > 1 && nums[0] === nums[2 * n - 2] && nums[1] === nums[2 * n - 1]) n -= 1;
    if (n < 3) continue;
    const xy = new Float32Array(n * 2);
    for (let i = 0; i < n * 2; i++) xy[i] = nums[i];
    rings.push(xy);
  }
  return rings;
}

function pip(xy, px, py) {
  let inside = false;
  const n = xy.length / 2;
  for (let i = 0, j = n - 1; i < n; j = i++) {
    const xi = xy[2 * i], yi = xy[2 * i + 1], xj = xy[2 * j], yj = xy[2 * j + 1];
    if (yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function prep(row) {
  const rings = parsePath(row.path).map((xy) => {
    const n = xy.length / 2;
    let a = 0;
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n;
      a += xy[2 * i] * xy[2 * j + 1] - xy[2 * j] * xy[2 * i + 1];
    }
    return { xy, n, area: a / 2 };
  });
  rings.forEach((r) => { r.flat = Math.abs(r.area) < FLAT_AREA; });
  rings.forEach((r, i) => {
    let depth = 0;
    rings.forEach((o, j) => {
      if (i !== j && Math.abs(o.area) > Math.abs(r.area) && pip(o.xy, r.xy[0], r.xy[1])) depth += 1;
    });
    r.hole = depth % 2 === 1;
    const s = (r.area > 0 ? 1 : -1) * (r.hole ? -1 : 1);
    r.nx = new Float32Array(r.n);
    r.ny = new Float32Array(r.n);
    for (let k = 0; k < r.n; k++) {
      const j = (k + 1) % r.n;
      const dx = r.xy[2 * j] - r.xy[2 * k], dy = r.xy[2 * j + 1] - r.xy[2 * k + 1];
      const len = Math.hypot(dx, dy) || 1;
      r.nx[k] = (s * dy) / len;
      r.ny[k] = (-s * dx) / len;
    }
    const sx = new Float32Array(r.n), sy = new Float32Array(r.n);
    for (let k = 0; k < r.n; k++) {
      let ax = 0, ay = 0;
      for (let d = -2; d <= 2; d++) {
        const q = (k + d + r.n * 4) % r.n;
        ax += r.nx[q]; ay += r.ny[q];
      }
      const m = Math.hypot(ax, ay) || 1;
      sx[k] = ax / m; sy[k] = ay / m;
    }
    r.nx = sx; r.ny = sy;
  });
  // titik pusat: cincin eksterior terbesar (dipakai untuk urutan gambar dan skala "pop")
  const main = rings.filter((r) => !r.hole).sort((a, b) => Math.abs(b.area) - Math.abs(a.area))[0] || rings[0];
  let cx = 0, cy = 0, aa = 0;
  for (let i = 0; i < main.n; i++) {
    const j = (i + 1) % main.n;
    const cr = main.xy[2 * i] * main.xy[2 * j + 1] - main.xy[2 * j] * main.xy[2 * i + 1];
    cx += (main.xy[2 * i] + main.xy[2 * j]) * cr;
    cy += (main.xy[2 * i + 1] + main.xy[2 * j + 1]) * cr;
    aa += cr;
  }
  if (Math.abs(aa) < 1e-6) { cx = main.xy[0]; cy = main.xy[1]; } else { cx /= 3 * aa; cy /= 3 * aa; }
  return { path: row.path, rings, cx, cy, parent: null };
}

function blur(src, w, h, sigma) {
  // pendekatan Gaussian dengan tiga kali kotak (box blur) terpisah
  const wi = Math.sqrt((12 * sigma * sigma) / 3 + 1);
  let wl = Math.floor(wi);
  if (wl % 2 === 0) wl -= 1;
  const wu = wl + 2;
  const m = Math.round((12 * sigma * sigma - 3 * wl * wl - 12 * wl - 9) / (-4 * wl - 12));
  const sizes = [0, 1, 2].map((i) => (i < m ? wl : wu));
  let a = src, b = new Float32Array(src.length);
  const pass = (inp, out, r, horizontal) => {
    const len = horizontal ? w : h, lines = horizontal ? h : w;
    const stride = horizontal ? 1 : w, step = horizontal ? w : 1;
    const norm = 1 / (2 * r + 1);
    for (let l = 0; l < lines; l++) {
      const base = l * step;
      let acc = 0;
      for (let k = -r; k <= r; k++) acc += inp[base + clamp(k, 0, len - 1) * stride];
      for (let k = 0; k < len; k++) {
        out[base + k * stride] = acc * norm;
        acc += inp[base + clamp(k + r + 1, 0, len - 1) * stride] - inp[base + clamp(k - r, 0, len - 1) * stride];
      }
    }
  };
  for (const s of sizes) {
    const r = (s - 1) / 2;
    pass(a, b, r, true);
    pass(b, a, r, false);
  }
  return a;
}

function create(root) {
  const canvas = root.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  const stage = root.querySelector(".stage");
  const tip = root.querySelector(".tooltip");
  const legend = root.querySelector(".legend");
  const legendTitle = root.querySelector(".legend-title");
  const srList = root.querySelector(".sr-list");
  const tools3d = root.querySelector(".tools3d");
  const hint = root.querySelector(".hint");
  const zoomBtn = root.querySelector(".zoom");
  const pickCanvas = document.createElement("canvas");
  const pctx = pickCanvas.getContext("2d", { willReadFrequently: true });
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const S = {
    root, canvas, ctx, pctx, W: 0, H: 0, dpr: 1,
    data: null, rows: [], byId: {}, geo: {}, order: [],
    view: "2d", mode: "kelas", zoom: "main",
    t: 0, tTarget: 0,
    box: BOX.main.slice(), yaw3d: START_YAW, tilt3d: START_TILT,
    cur: {}, tgt: {}, hov: {}, hovTarget: null,
    heat: null, heatKey: "", picked: null, pickDirty: true, raf: 0, last: 0,
    pointer: null, drag: null, setTrigger: null,
  };
  try {
    const v = sessionStorage.getItem("ikps_atlas_view"), m = sessionStorage.getItem("ikps_atlas_mode");
    if (v === "3d") { S.view = "3d"; S.tTarget = 1; S.t = 1; }
    if (m === "gradasi" || m === "heat" || m === "kelas") S.mode = m;
  } catch (e) { /* penyimpanan peramban dapat diblokir */ }

  const remember = () => {
    try { sessionStorage.setItem("ikps_atlas_view", S.view); sessionStorage.setItem("ikps_atlas_mode", S.mode); } catch (e) { /* abaikan */ }
  };

  // ---------- warna ----------
  const ramp = (t) => {
    const stops = S.data.scale.ramp.map(hex);
    const x = clamp(t, 0, 1) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    return mixc(stops[i], stops[i + 1], x - i);
  };
  const norm = (v) => {
    const { vmin, vmax } = S.data.scale;
    return vmax > vmin ? clamp((v - vmin) / (vmax - vmin), 0, 1) : 0.5;
  };
  const classColor = (v) => {
    const { cuts, colors } = S.data.scale;
    let i = 0;
    while (i < cuts.length && v >= cuts[i]) i += 1;
    return hex(colors[Math.min(i, colors.length - 1)]);
  };
  const colorFor = (row) => {
    if (!row.active || row.value == null) return hex(GREY);
    return S.mode === "kelas" ? classColor(row.value) : ramp(norm(row.value));
  };
  const heightFor = (row) => (!row.active || row.value == null ? 0 : HMIN + norm(row.value) * (HMAX - HMIN));

  function retarget(instant) {
    S.rows.forEach((row) => {
      S.tgt[row.id] = { c: colorFor(row), h: heightFor(row) };
      if (instant || !S.cur[row.id]) S.cur[row.id] = { c: S.tgt[row.id].c.slice(), h: S.tgt[row.id].h };
      if (S.hov[row.id] == null) S.hov[row.id] = 0;
    });
    S.pickDirty = true;
  }

  // ---------- heatmap (interpolasi antarwilayah, dihitung sekali per metrik) ----------
  function buildHeat() {
    const key = S.data.key + "|" + S.rows.map((r) => (r.active ? r.id : "")).join("");
    if (S.heatKey === key) return;
    S.heatKey = key;
    const w = BOX.all[2], h = BOX.all[3];
    const off = document.createElement("canvas");
    off.width = w; off.height = h;
    const o = off.getContext("2d", { willReadFrequently: true });
    S.rows.forEach((row) => {
      if (!row.active || row.value == null) return;
      const g = S.geo[row.id];
      o.fillStyle = `rgb(${Math.round(1 + 254 * norm(row.value))},0,0)`;
      o.beginPath();
      g.rings.forEach((r) => {
        o.moveTo(r.xy[0], r.xy[1]);
        for (let i = 1; i < r.n; i++) o.lineTo(r.xy[2 * i], r.xy[2 * i + 1]);
        o.closePath();
      });
      o.fill("evenodd");
    });
    const px = o.getImageData(0, 0, w, h).data;
    const val = new Float32Array(w * h), msk = new Float32Array(w * h);
    for (let i = 0; i < w * h; i++) {
      const a = px[4 * i + 3] / 255;
      msk[i] = a;
      val[i] = a > 0 ? (px[4 * i] / 255) * a : 0;
    }
    const activeCount = S.rows.filter((r) => r.active).length;
    const sigma = activeCount < 6 ? 16 : 9;
    const bv = blur(val, w, h, sigma), bm = blur(msk, w, h, sigma);
    const out = o.createImageData(w, h);
    for (let i = 0; i < w * h; i++) {
      if (bm[i] < 0.002) continue;
      const c = ramp(clamp(bv[i] / bm[i], 0, 1));
      out.data[4 * i] = c[0]; out.data[4 * i + 1] = c[1]; out.data[4 * i + 2] = c[2]; out.data[4 * i + 3] = 255;
    }
    o.putImageData(out, 0, 0);
    S.heat = off;
  }

  // ---------- proyeksi ----------
  function proj() {
    const te = ease(S.t);
    const yaw = S.yaw3d * te;
    const tau = S.tilt3d * te;
    const cY = Math.cos(yaw), sY = Math.sin(yaw), cT = Math.cos(tau), sT = Math.sin(tau);
    const [bx, by, bw, bh] = S.box;
    const ccx = bx + bw / 2, ccy = by + bh / 2;
    const zTop = (HMAX + LIFT) * te;
    let umin = Infinity, umax = -Infinity, ymin = Infinity, ymax = -Infinity;
    [[bx, by], [bx + bw, by], [bx, by + bh], [bx + bw, by + bh]].forEach(([x, y]) => {
      const u = (x - ccx) * cY - (y - ccy) * sY;
      const v = (x - ccx) * sY + (y - ccy) * cY;
      umin = Math.min(umin, u); umax = Math.max(umax, u);
      ymin = Math.min(ymin, v * cT - zTop * sT); ymax = Math.max(ymax, v * cT);
    });
    const pad = 16;
    const s = Math.min((S.W - 2 * pad) / (umax - umin), (S.H - 2 * pad) / (ymax - ymin));
    const ox = S.W / 2 - (s * (umin + umax)) / 2;
    const oy = S.H / 2 - (s * (ymin + ymax)) / 2;
    return { te, yaw, tau, cY, sY, cT, sT, ccx, ccy, s, ox, oy };
  }
  const pt = (P, x, y, z) => {
    const u = (x - P.ccx) * P.cY - (y - P.ccy) * P.sY;
    const v = (x - P.ccx) * P.sY + (y - P.ccy) * P.cY;
    return [P.ox + P.s * u, P.oy + P.s * (v * P.cT - z * P.sT)];
  };

  function order(P) {
    const keys = S.rows.map((r) => {
      const g = S.geo[r.id];
      return { id: r.id, k: (g.cx - P.ccx) * P.sY + (g.cy - P.ccy) * P.cY };
    });
    const byKey = {};
    keys.forEach((e) => (byKey[e.id] = e));
    keys.forEach((e) => {
      const par = S.geo[e.id].parent;
      if (par && byKey[par] && e.k < byKey[par].k) e.k = byKey[par].k + 0.01;
    });
    return keys.sort((a, b) => a.k - b.k).map((e) => e.id);
  }

  function ringPath(c, P, g, z, scale) {
    g.rings.forEach((r) => {
      for (let i = 0; i < r.n; i++) {
        let x = r.xy[2 * i], y = r.xy[2 * i + 1];
        if (scale !== 1) { x = g.cx + (x - g.cx) * scale; y = g.cy + (y - g.cy) * scale; }
        const p = pt(P, x, y, r.flat ? 0 : z);
        if (i === 0) c.moveTo(p[0], p[1]); else c.lineTo(p[0], p[1]);
      }
      c.closePath();
    });
  }

  function walls(c, P, g, h, base, pick) {
    const BUCKETS = 6, lo = 0.36, hi = 0.88;
    const bucket = [];
    g.rings.forEach((r, ri) => {
      const b = new Int8Array(r.n);
      for (let i = 0; i < r.n; i++) {
        if (r.flat) { b[i] = -1; continue; }
        const nu = r.nx[i] * P.cY - r.ny[i] * P.sY;
        const nv = r.nx[i] * P.sY + r.ny[i] * P.cY;
        if (nv <= 0.001) { b[i] = -1; continue; }
        const f = 0.62 + 0.26 * (nu * LIGHT[0] + nv * LIGHT[1]);
        b[i] = clamp(Math.floor(((f - lo) / (hi - lo)) * BUCKETS), 0, BUCKETS - 1);
      }
      bucket[ri] = b;
    });
    for (let k = 0; k < (pick ? 1 : BUCKETS); k++) {
      c.beginPath();
      let any = false;
      g.rings.forEach((r, ri) => {
        const b = bucket[ri];
        for (let i = 0; i < r.n; i++) {
          if (b[i] < 0 || (!pick && b[i] !== k)) continue;
          const j = (i + 1) % r.n;
          const x1 = r.xy[2 * i], y1 = r.xy[2 * i + 1], x2 = r.xy[2 * j], y2 = r.xy[2 * j + 1];
          const a = pt(P, x1, y1, h), bb = pt(P, x2, y2, h), d = pt(P, x2, y2, 0), e = pt(P, x1, y1, 0);
          c.moveTo(a[0], a[1]); c.lineTo(bb[0], bb[1]); c.lineTo(d[0], d[1]); c.lineTo(e[0], e[1]); c.closePath();
          any = true;
        }
      });
      if (!any) continue;
      if (!pick) {
        const f = lo + ((k + 0.5) / BUCKETS) * (hi - lo);
        const wall = mixc([base[0] * f, base[1] * f, base[2] * f], [30, 48, 66], 0.12);
        c.fillStyle = rgb(wall);
        c.strokeStyle = rgb(wall);
        c.lineWidth = 0.6;
        c.fill("nonzero");
        c.stroke();
      } else c.fill("nonzero");
    }
  }

  function scene(c, P, pick) {
    const ids = S.order;
    if (!pick && P.te > 0.02) {
      c.save();
      c.shadowColor = `rgba(31,52,69,${0.28 * P.te})`;
      c.shadowBlur = 26 * S.dpr;
      c.shadowOffsetY = 16 * S.dpr * P.te;
      c.fillStyle = "#cfd8d0";
      c.beginPath();
      S.rows.forEach((r) => { if (r.active) ringPath(c, P, S.geo[r.id], 0, 1); });
      c.fill("evenodd");
      c.restore();
    }
    ids.forEach((id, idx) => {
      const row = S.byId[id], g = S.geo[id], cur = S.cur[id];
      if (!row || !g || !cur) return;
      const hov = pick ? 0 : S.hov[id] || 0;
      const h = (cur.h + (row.active && P.te > 0.05 ? LIFT * hov : 0)) * P.te;
      const scale = pick ? 1 : 1 + (P.te < 0.3 ? 0.045 * hov * (1 - P.te / 0.3) : 0);
      const base = pick ? null : cur.c;
      if (pick) {
        c.fillStyle = `rgb(${idx + 1},0,0)`;
        if (h * P.sT * P.s > 0.5) walls(c, P, g, h, null, true);
        c.beginPath(); ringPath(c, P, g, h, 1); c.fill("evenodd");
        return;
      }
      if (h * P.sT * P.s > 0.6) walls(c, P, g, h, base, false);
      c.save();
      if (hov > 0.02 && row.active && P.te < 0.3) {
        c.shadowColor = `rgba(31,52,69,${0.35 * hov})`;
        c.shadowBlur = 14 * hov;
        c.shadowOffsetY = 5 * hov;
      }
      c.beginPath();
      ringPath(c, P, g, h, scale);
      const lift = 1 + 0.07 * hov;
      if (S.mode === "heat" && row.active && row.value != null && S.heat) {
        c.fillStyle = rgb(base);
        c.fill("evenodd");
        c.shadowColor = "transparent";
        c.save();
        c.clip("evenodd");
        const k = P.s;
        c.transform(
          k * P.cY, k * P.cT * P.sY, -k * P.sY, k * P.cT * P.cY,
          P.ox + k * (-P.ccx * P.cY + P.ccy * P.sY),
          P.oy + k * P.cT * (-P.ccx * P.sY - P.ccy * P.cY) - k * h * P.sT,
        );
        c.imageSmoothingEnabled = true;
        c.drawImage(S.heat, 0, 0);
        c.restore();
        if (hov > 0.02) { c.fillStyle = `rgba(255,255,255,${0.14 * hov})`; c.fill("evenodd"); }
      } else {
        c.fillStyle = rgb(base, lift > 1 ? 1 : 1);
        c.fill("evenodd");
        if (hov > 0.02) { c.fillStyle = `rgba(255,255,255,${0.16 * hov})`; c.shadowColor = "transparent"; c.fill("evenodd"); }
      }
      c.restore();
      c.lineJoin = "round";
      c.strokeStyle = row.active ? "rgba(252,251,244,.92)" : "rgba(252,251,244,.8)";
      c.lineWidth = P.te > 0.4 ? 0.7 : 0.9;
      c.beginPath(); ringPath(c, P, g, h, scale); c.stroke();
    });
  }

  function overlay(c, P) {
    // sorotan fokus dan daerah yang sedang ditunjuk
    S.rows.forEach((row) => {
      const cur = S.cur[row.id], g = S.geo[row.id];
      if (!cur || !g || !row.active) return;
      const hov = S.hov[row.id] || 0;
      if (!row.focus && hov < 0.05) return;
      const h = (cur.h + LIFT * hov) * P.te;
      c.save();
      c.lineJoin = "round";
      c.strokeStyle = row.focus ? "#152635" : "rgba(21,38,53,.75)";
      c.lineWidth = row.focus ? 2.2 : 1.4;
      c.beginPath();
      ringPath(c, P, g, h, 1 + (P.te < 0.3 ? 0.045 * hov * (1 - P.te / 0.3) : 0));
      c.stroke();
      c.restore();
      if (row.focus) {
        const p = pt(P, g.cx, g.cy, h + 2);
        const label = row.name;
        c.font = '600 12px "Plus Jakarta Sans","Segoe UI",Arial,sans-serif';
        const tw = c.measureText(label).width + 20;
        const x = clamp(p[0] - tw / 2, 6, S.W - tw - 6), y = clamp(p[1] - 30, 6, S.H - 30);
        c.fillStyle = "rgba(21,38,53,.92)";
        c.beginPath();
        if (c.roundRect) c.roundRect(x, y, tw, 24, 12); else c.rect(x, y, tw, 24);
        c.fill();
        c.fillStyle = "#fff";
        c.textBaseline = "middle";
        c.fillText(label, x + 10, y + 12.5);
      }
    });
  }

  function draw() {
    if (!S.data || !S.W) return;
    const P = proj();
    S.P = P;
    S.order = order(P);
    const c = S.ctx;
    c.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    c.clearRect(0, 0, S.W, S.H);
    scene(c, P, false);
    overlay(c, P);
    S.pickDirty = true;
  }

  function pickAt(x, y) {
    if (!S.data || !S.W) return null;
    const P = S.P || proj();
    const pc = S.pctx;
    if (pickCanvas.width !== S.W || pickCanvas.height !== S.H) { pickCanvas.width = S.W; pickCanvas.height = S.H; }
    pc.setTransform(1, 0, 0, 1, 0, 0);
    pc.clearRect(0, 0, S.W, S.H);
    const saveDpr = S.dpr; S.dpr = 1;
    scene(pc, P, true);
    S.dpr = saveDpr;
    if (x < 0 || y < 0 || x >= S.W || y >= S.H) return null;
    const px = pc.getImageData(Math.floor(x), Math.floor(y), 1, 1).data;
    if (px[3] < 250) return null;
    const row = S.byId[S.order[px[0] - 1]];
    return row && row.active ? row : null;
  }

  // ---------- animasi ----------
  function tick(ts) {
    const dt = Math.min(0.05, (ts - (S.last || ts)) / 1000);
    S.last = ts;
    let moving = false;
    const k = (tau) => (reduce ? 1 : 1 - Math.exp(-dt / tau));
    if (S.t !== S.tTarget) {
      const step = reduce ? 1 : dt / 0.95;
      S.t = S.t < S.tTarget ? Math.min(S.tTarget, S.t + step) : Math.max(S.tTarget, S.t - step);
      moving = true;
    }
    const kb = k(0.14);
    for (let i = 0; i < 4; i++) {
      const target = BOX[S.zoom][i];
      const d = target - S.box[i];
      if (Math.abs(d) > 0.05) { S.box[i] += d * kb; moving = true; } else S.box[i] = target;
    }
    const kc = k(0.11);
    S.rows.forEach((row) => {
      const cur = S.cur[row.id], tgt = S.tgt[row.id];
      if (!cur || !tgt) return;
      for (let i = 0; i < 3; i++) {
        const d = tgt.c[i] - cur.c[i];
        if (Math.abs(d) > 0.6) { cur.c[i] += d * kc; moving = true; } else cur.c[i] = tgt.c[i];
      }
      const dh = tgt.h - cur.h;
      if (Math.abs(dh) > 0.05) { cur.h += dh * kc; moving = true; } else cur.h = tgt.h;
      const goal = S.hovTarget === row.id ? 1 : 0;
      const dv = goal - S.hov[row.id];
      if (Math.abs(dv) > 0.01) { S.hov[row.id] += dv * k(0.07); moving = true; } else S.hov[row.id] = goal;
    });
    draw();
    S.raf = moving ? requestAnimationFrame(tick) : 0;
    if (!moving) S.last = 0;
  }
  const kick = () => { if (!S.raf) S.raf = requestAnimationFrame(tick); };

  // ---------- UI ----------
  function sync() {
    root.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === S.view)));
    root.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === S.mode)));
    zoomBtn.textContent = S.zoom === "main" ? "Seluruh kepulauan" : "Perbesar daratan utama";
    const three = S.view === "3d";
    tools3d.hidden = !three;
    hint.hidden = !three;
    canvas.classList.toggle("rotatable", three);
    root.dataset.zoom = S.zoom;
    renderLegend();
  }

  function renderLegend() {
    if (!S.data) return;
    legend.replaceChildren();
    legendTitle.textContent = S.data.title;
    const { scale } = S.data;
    if (S.mode === "kelas") {
      scale.labels.forEach((label, i) => {
        const chip = document.createElement("span");
        chip.className = "chip";
        const sw = document.createElement("i");
        sw.style.background = scale.colors[Math.min(i, scale.colors.length - 1)];
        chip.append(sw, document.createTextNode(label));
        legend.append(chip);
      });
    } else {
      const wrap = document.createElement("div");
      wrap.className = "grad";
      const bar = document.createElement("div");
      bar.className = "bar-g";
      bar.style.background = `linear-gradient(90deg,${scale.ramp.join(",")})`;
      const ends = document.createElement("div");
      ends.className = "ends";
      const a = document.createElement("span"), b = document.createElement("span");
      a.textContent = fmt(scale.vmin) + " (terendah)";
      b.textContent = fmt(scale.vmax) + " (tertinggi)";
      ends.append(a, b);
      wrap.append(bar, ends);
      legend.append(wrap);
    }
    if (S.rows.some((r) => !r.active)) {
      const chip = document.createElement("span");
      chip.className = "chip";
      const sw = document.createElement("i");
      sw.style.background = GREY;
      chip.append(sw, document.createTextNode("Di luar kelompok atau rentang skor"));
      legend.append(chip);
    }
    if (S.mode === "heat") {
      const n = document.createElement("div");
      n.className = "note";
      n.textContent = "Heatmap menghaluskan skor antarwilayah yang berdekatan. Nilai tepat setiap daerah ada pada tooltip.";
      legend.append(n);
    }
  }

  function renderSr() {
    srList.replaceChildren();
    S.rows.filter((r) => r.active).forEach((row) => {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = row.name;
      b.setAttribute("aria-label", `${row.name}. ${row.metric}. Jadikan fokus`);
      b.onfocus = () => { S.hovTarget = row.id; kick(); };
      b.onblur = () => { if (S.hovTarget === row.id) { S.hovTarget = null; kick(); } };
      b.onclick = () => S.setTrigger && S.setTrigger("picked", row.id);
      li.append(b);
      srList.append(li);
    });
  }

  function showTip(row, ev) {
    tip.replaceChildren();
    const mk = (cls, txt, tag = "div") => { const el = document.createElement(tag); if (cls) el.className = cls; el.textContent = txt; return el; };
    tip.append(mk("", row.name, "strong"), mk("m", row.metric));
    if (row.rank) tip.append(mk("s", row.rank));
    tip.append(mk("s", row.detail), mk("s", row.priority));
    tip.hidden = false;
    const rect = stage.getBoundingClientRect();
    const px = ev.clientX - rect.left, py = ev.clientY - rect.top;
    tip.style.left = Math.max(6, Math.min(rect.width - tip.offsetWidth - 8, px + 14)) + "px";
    tip.style.top = Math.max(6, Math.min(rect.height - tip.offsetHeight - 8, py + 14)) + "px";
  }

  function hoverAt(ev) {
    const rect = canvas.getBoundingClientRect();
    const row = pickAt(ev.clientX - rect.left, ev.clientY - rect.top);
    const id = row ? row.id : null;
    canvas.classList.toggle("hit", !!row);
    if (id !== S.hovTarget) { S.hovTarget = id; kick(); }
    if (row) showTip(row, ev); else tip.hidden = true;
    return row;
  }

  function setView(v) {
    if (S.view === v) return;
    S.view = v;
    S.tTarget = v === "3d" ? 1 : 0;
    remember(); sync(); tip.hidden = true; kick();
  }
  function setMode(m) {
    if (S.mode === m) return;
    S.mode = m;
    if (m === "heat") buildHeat();
    retarget(false);
    remember(); sync(); kick();
  }
  function setZoom(z) { S.zoom = z; sync(); tip.hidden = true; kick(); }
  function rotate(dir) {
    if (dir === 0) { S.yaw3d = START_YAW; S.tilt3d = START_TILT; } else S.yaw3d += dir * 18 * D2R;
    kick();
  }

  root.querySelectorAll("[data-view]").forEach((b) => (b.onclick = () => setView(b.dataset.view)));
  root.querySelectorAll("[data-mode]").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));
  root.querySelectorAll("[data-rot]").forEach((b) => (b.onclick = () => rotate(Number(b.dataset.rot))));
  zoomBtn.onclick = () => setZoom(S.zoom === "main" ? "all" : "main");

  canvas.addEventListener("pointerdown", (ev) => {
    S.drag = { x: ev.clientX, y: ev.clientY, moved: 0, yaw: S.yaw3d, tilt: S.tilt3d };
    try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* abaikan */ }
  });
  canvas.addEventListener("pointermove", (ev) => {
    if (S.drag && ev.buttons) {
      const dx = ev.clientX - S.drag.x, dy = ev.clientY - S.drag.y;
      S.drag.moved = Math.max(S.drag.moved, Math.hypot(dx, dy));
      if (S.view === "3d" && S.drag.moved > 4) {
        S.yaw3d = S.drag.yaw + dx * 0.45 * D2R;
        S.tilt3d = clamp(S.drag.tilt + dy * 0.35 * D2R, TILT[0], TILT[1]);
        canvas.classList.add("dragging");
        tip.hidden = true;
        draw();
      }
      return;
    }
    hoverAt(ev);
  });
  canvas.addEventListener("pointerup", (ev) => {
    const d = S.drag;
    S.drag = null;
    canvas.classList.remove("dragging");
    try { canvas.releasePointerCapture(ev.pointerId); } catch (e) { /* abaikan */ }
    if (d && d.moved < 5) {
      const rect = canvas.getBoundingClientRect();
      const row = pickAt(ev.clientX - rect.left, ev.clientY - rect.top);
      if (row && S.setTrigger) { tip.hidden = true; S.setTrigger("picked", row.id); }
    }
  });
  canvas.addEventListener("pointerleave", () => {
    if (S.drag) return;
    S.hovTarget = null; tip.hidden = true; canvas.classList.remove("hit"); kick();
  });
  canvas.addEventListener("dblclick", () => { if (S.view === "3d") rotate(0); });
  canvas.addEventListener("keydown", (ev) => {
    if (S.view !== "3d") return;
    const map = { ArrowLeft: -1, ArrowRight: 1, Home: 0 };
    if (ev.key in map) { ev.preventDefault(); rotate(map[ev.key]); }
    if (ev.key === "ArrowUp" || ev.key === "ArrowDown") {
      ev.preventDefault();
      S.tilt3d = clamp(S.tilt3d + (ev.key === "ArrowUp" ? -6 : 6) * D2R, TILT[0], TILT[1]);
      kick();
    }
  });

  const resize = () => {
    const r = stage.getBoundingClientRect();
    if (!r.width || !r.height) return;
    S.W = Math.round(r.width); S.H = Math.round(r.height);
    S.dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(S.W * S.dpr);
    canvas.height = Math.round(S.H * S.dpr);
    draw();
  };
  if (window.ResizeObserver) new ResizeObserver(resize).observe(stage); else window.addEventListener("resize", resize);

  S.update = (data, setTrigger) => {
    S.setTrigger = setTrigger;
    const first = !S.data;
    S.data = data;
    S.rows = data.rows;
    S.byId = {};
    data.rows.forEach((row) => {
      S.byId[row.id] = row;
      if (!S.geo[row.id] || S.geo[row.id].path !== row.path) S.geo[row.id] = prep(row);
    });
    // daerah yang berada di dalam lubang daerah lain (kota kantong) digambar setelah daerah induknya
    data.rows.forEach((a) => {
      const g = S.geo[a.id];
      g.parent = null;
      data.rows.forEach((b) => {
        if (a.id === b.id) return;
        const holes = S.geo[b.id].rings.filter((r) => r.hole);
        const r0 = g.rings[0];
        if (r0 && holes.some((h) => pip(h.xy, r0.xy[0], r0.xy[1]))) g.parent = b.id;
      });
    });
    if (S.mode === "heat") buildHeat();
    retarget(first);
    renderSr();
    sync();
    if (first) {
      S.box = BOX[S.zoom].slice();
      resize();
    }
    kick();
  };
  return S;
}

export default function ({ parentElement, data, setTriggerValue }) {
  const root = parentElement.querySelector(".atlas");
  if (!root) return;
  if (!root.__atlas) root.__atlas = create(root);
  root.__atlas.update(data, setTriggerValue);
}
