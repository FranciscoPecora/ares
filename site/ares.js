// Ares tender map: Europe drawn as a field of real notices, one square per batch, placed inside
// the buyer's country. Brass = carries a CPV 35 code; ember = no CPV 35 code. Shared by the
// landing page (lens mode: ember squares show only under the cursor) and the explorer.
// Country shapes: Natural Earth 1:110m via the world-atlas package; without them, squares
// fall back to a cluster at the country centre.
(function () {
  "use strict";
  // ISO 3166 alpha-3 -> [lat, lon, name, numeric id]
  const C = {
    AUT: [47.6, 14.1, "Austria", 40], BEL: [50.6, 4.6, "Belgium", 56], BGR: [42.7, 25.3, "Bulgaria", 100],
    HRV: [45.2, 15.8, "Croatia", 191], CYP: [35.1, 33.2, "Cyprus", 196], CZE: [49.8, 15.5, "Czechia", 203],
    DNK: [56.0, 9.4, "Denmark", 208], EST: [58.7, 25.5, "Estonia", 233], FIN: [62.6, 26.0, "Finland", 246],
    FRA: [46.6, 2.4, "France", 250], DEU: [51.1, 10.4, "Germany", 276], GRC: [39.4, 22.3, "Greece", 300],
    HUN: [47.2, 19.4, "Hungary", 348], IRL: [53.2, -8.0, "Ireland", 372], ITA: [42.8, 12.6, "Italy", 380],
    LVA: [56.9, 24.8, "Latvia", 428], LTU: [55.3, 23.9, "Lithuania", 440], LUX: [49.8, 6.1, "Luxembourg", 442],
    MLT: [35.9, 14.4, "Malta", 470], NLD: [52.2, 5.5, "Netherlands", 528], POL: [52.0, 19.4, "Poland", 616],
    PRT: [39.6, -8.2, "Portugal", 620], ROU: [45.9, 24.9, "Romania", 642], SVK: [48.7, 19.6, "Slovakia", 703],
    SVN: [46.1, 14.8, "Slovenia", 705], ESP: [40.2, -3.6, "Spain", 724], SWE: [61.0, 15.5, "Sweden", 752],
    NOR: [61.5, 9.0, "Norway", 578], CHE: [46.8, 8.2, "Switzerland", 756], GBR: [53.0, -1.8, "United Kingdom", 826],
    ISL: [64.9, -18.6, "Iceland", 352], LIE: [47.1, 9.55, "Liechtenstein", 438], UKR: [49.0, 31.4, "Ukraine", 804],
    MKD: [41.6, 21.7, "North Macedonia", 807], SRB: [44.0, 20.9, "Serbia", 688], MNE: [42.7, 19.4, "Montenegro", 499],
    ALB: [41.1, 20.0, "Albania", 8], BIH: [44.2, 17.8, "Bosnia and Herzegovina", 70],
    MDA: [47.2, 28.5, "Moldova", 498], TUR: [39.5, 32.0, "Türkiye", 792],
  };
  const BY_ID = {};
  for (const k in C) BY_ID[C[k][3]] = k;
  const LON0 = -25, LON1 = 42, LAT0 = 34, LAT1 = 71.5, KX = Math.cos((52 * Math.PI) / 180);
  const U = (lon) => ((lon - LON0) * KX) / ((LON1 - LON0) * KX);
  const V = (lat) => (LAT1 - lat) / (LAT1 - LAT0);
  const ASPECT = ((LON1 - LON0) * KX) / (LAT1 - LAT0);
  const ATLAS = "https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json";

  function rng(seed) {
    let s = seed >>> 0 || 1;
    return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  }
  function gauss(r) {
    let u = 0, v = 0;
    while (!u) u = r();
    while (!v) v = r();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }

  // Geography, loaded once: outline rings in map units and, per country, the raster cells
  // (map units) that fall inside it.
  let geoPromise = null;
  function geography() {
    if (geoPromise) return geoPromise;
    geoPromise = (async () => {
      if (!window.topojson) throw new Error("no topojson");
      const topo = await (await fetch(ATLAS)).json();
      const fc = window.topojson.feature(topo, topo.objects.countries);
      const rings = [], cells = {};
      const RW = 520, RH = Math.round(RW / ASPECT);
      const off = document.createElement("canvas");
      off.width = RW; off.height = RH;
      const g = off.getContext("2d");
      const keys = Object.keys(C);
      for (const f of fc.features) {
        const polys = f.geometry ? (f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates) : [];
        const k = BY_ID[parseInt(f.id, 10)];
        for (const poly of polys) {
          for (const ring of poly) {
            const pts = ring.map(([lon, lat]) => [U(lon), V(lat)]);
            if (pts.some(([u, v]) => u > -0.1 && u < 1.1 && v > -0.1 && v < 1.1)) rings.push(pts);
          }
          if (k) {
            const idx = keys.indexOf(k) + 1;
            g.fillStyle = `rgb(${idx * 5},0,0)`;
            g.beginPath();
            for (const ring of poly) {
              ring.forEach(([lon, lat], i) => (i ? g.lineTo : g.moveTo).call(g, U(lon) * RW, V(lat) * RH));
              g.closePath();
            }
            g.fill("evenodd");
          }
        }
      }
      const px = g.getImageData(0, 0, RW, RH).data;
      for (let y = 0; y < RH; y++)
        for (let x = 0; x < RW; x++) {
          const i = (y * RW + x) * 4, r = px[i];
          if (px[i + 3] === 255 && r && r % 5 === 0 && !px[i + 1] && !px[i + 2]) {
            const k = keys[r / 5 - 1];
            (cells[k] = cells[k] || []).push([(x + 0.5) / RW, (y + 0.5) / RH]);
          }
        }
      return { rings, cells, cw: 1 / RW, ch: 1 / RH };
    })();
    return geoPromise;
  }

  // counts: [{c, n, out}] -> squares in map units, about maxDots in total.
  function dots(counts, maxDots, seed, geo) {
    const known = counts.filter((x) => C[x.c] && x.n > 0);
    const total = known.reduce((a, x) => a + x.n, 0) || 1;
    const per = Math.max(1, total / maxDots);
    const r = rng(seed || 7), out = [];
    for (const x of known) {
      const [lat, lon] = C[x.c];
      const k = Math.max(1, Math.round(x.n / per));
      const kout = Math.round((k * x.out) / x.n);
      const cells = geo && geo.cells[x.c];
      for (let i = 0; i < k; i++) {
        let u, v;
        if (cells && cells.length) {
          const c = cells[Math.floor(r() * cells.length)];
          u = c[0] + (r() - 0.5) * geo.cw; v = c[1] + (r() - 0.5) * geo.ch;
        } else {
          const s = 0.004 + 0.0012 * Math.sqrt(k);
          u = U(lon) + gauss(r) * s; v = V(lat) + gauss(r) * s * 1.2;
        }
        out.push({ c: x.c, u, v, o: i < kout, ph: r() * Math.PI * 2 });
      }
    }
    return out;
  }

  function TenderMap(canvas, opts) {
    const ctx = canvas.getContext("2d");
    const o = Object.assign({ lens: false, lensR: 120, brass: "#d6b54a", ember: "#3ff2a2",
      line: "rgba(242,241,237,.18)", pad: 0.04, box: null, seed: 11 }, opts || {});
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still) o.lens = false; // no searchlight without motion: show every square
    let W = 0, H = 0, dpr = 1, list = [], counts = [], maxDots = 4000, geo = null, byC = {};
    let hoverC = null, mx = -1e4, my = -1e4, lx = -1e4, ly = -1e4, lastMove = -1e9, t = 0, selected = null;
    const box = { x: 0, y: 0, w: 1, h: 1 };
    function fit() {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      const b = canvas.getBoundingClientRect();
      W = b.width; H = b.height;
      canvas.width = Math.max(1, W * dpr); canvas.height = Math.max(1, H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const bx = o.box ? o.box(W, H) : { x: 0, y: 0, w: W, h: H };
      let w = bx.w * (1 - 2 * o.pad), h = w / ASPECT;
      if (h > bx.h * (1 - 2 * o.pad)) { h = bx.h * (1 - 2 * o.pad); w = h * ASPECT; }
      box.x = bx.x + (bx.w - w) / 2; box.y = bx.y + (bx.h - h) / 2; box.w = w; box.h = h;
      if (still) draw();
    }
    function rebuild() { list = dots(counts, maxDots, o.seed, geo); if (still) draw(); }
    function nearest(x, y) {
      let best = null, bd = 1e9;
      for (const d of list) {
        const q = (box.x + d.u * box.w - x) ** 2 + (box.y + d.v * box.h - y) ** 2;
        if (q < bd) { bd = q; best = d.c; }
      }
      return bd < 400 ? best : null;
    }
    let focus = 0; // 0: every square shown; 1: the cursor lens is on
    function draw() {
      t += 0.01;
      const want = o.lens && performance.now() - lastMove < 2500 ? 1 : 0;
      focus += (want - focus) * 0.08;
      lx += (mx - lx) * 0.16; ly += (my - ly) * 0.16;
      ctx.clearRect(0, 0, W, H);
      if (geo) {
        // Outlines stay inside the map frame and fade towards its edges.
        ctx.save();
        ctx.beginPath(); ctx.rect(box.x, box.y, box.w, box.h); ctx.clip();
        const grad = ctx.createRadialGradient(box.x + box.w * 0.55, box.y + box.h * 0.55, box.w * 0.15,
          box.x + box.w * 0.55, box.y + box.h * 0.55, box.w * 0.62);
        grad.addColorStop(0, o.line); grad.addColorStop(1, "rgba(0,0,0,0)");
        ctx.strokeStyle = grad; ctx.lineWidth = 1; ctx.beginPath();
        for (const ring of geo.rings) {
          let pu = null;
          for (const [u, v] of ring) {
            const x = box.x + u * box.w, y = box.y + v * box.h;
            if (pu === null || Math.abs(u - pu) > 0.5) ctx.moveTo(x, y); else ctx.lineTo(x, y);
            pu = u;
          }
        }
        ctx.stroke();
        ctx.restore();
      }
      const R2 = o.lensR * o.lensR;
      // Few squares (a narrow search) are drawn larger so they stay visible.
      const sz = Math.max(1.3, Math.min(2.6, box.w / 520)) * (list.length < 300 ? 2.4 : list.length < 1500 ? 1.5 : 1);
      for (const d of list) {
        const x = box.x + d.u * box.w + (still ? 0 : Math.sin(t * 1.4 + d.ph) * 0.5);
        const y = box.y + d.v * box.h + (still ? 0 : Math.cos(t * 1.2 + d.ph) * 0.5);
        const dim = selected && d.c !== selected ? 0.3 : 1;
        const hot = hoverC && d.c === hoverC ? 1.25 : 1;
        if (d.o) {
          // Same size and opacity as brass, so the eye reads the real two-to-one ratio.
          let a = 0.58;
          if (o.lens && focus > 0.01) {
            // With the cursor on the map, squares outside the lens dim so the lens reads.
            const q = (x - lx) ** 2 + (y - ly) ** 2;
            const la = q < R2 ? 0.3 + 0.45 * (1 - q / R2) ** 0.5 : 0.12;
            a = 0.58 + (la - 0.58) * focus;
          }
          ctx.globalAlpha = Math.min(1, a * dim * hot); ctx.fillStyle = o.ember;
          ctx.fillRect(x - sz / 2, y - sz / 2, sz, sz);
        } else {
          ctx.globalAlpha = Math.min(1, 0.58 * dim * hot); ctx.fillStyle = o.brass;
          ctx.fillRect(x - sz / 2, y - sz / 2, sz, sz);
        }
      }
      ctx.globalAlpha = 1;
      if (o.onFrame) o.onFrame({ lx, ly, hover: hoverC });
    }
    // Animate only while the canvas is on screen and the tab is visible.
    let visible = true, running = false;
    function loop() {
      if (!visible || document.hidden) { running = false; return; }
      draw(); requestAnimationFrame(loop);
    }
    function wake() { if (!still && !running && visible && !document.hidden) { running = true; requestAnimationFrame(loop); } }
    if ("IntersectionObserver" in window)
      new IntersectionObserver((es) => { visible = es[0].isIntersecting; wake(); }).observe(canvas);
    document.addEventListener("visibilitychange", wake);
    canvas.addEventListener("pointermove", (e) => {
      const b = canvas.getBoundingClientRect();
      mx = e.clientX - b.left; my = e.clientY - b.top; lastMove = performance.now();
      const k = nearest(mx, my);
      if (k !== hoverC) { hoverC = k; if (still) draw(); }
      if (o.onHover) o.onHover(k, e);
    });
    canvas.addEventListener("pointerleave", () => { hoverC = null; lastMove = -1e9; if (o.onHover) o.onHover(null); });
    canvas.addEventListener("click", (e) => {
      const b = canvas.getBoundingClientRect();
      if (o.onClick) o.onClick(nearest(e.clientX - b.left, e.clientY - b.top));
    });
    addEventListener("resize", fit);
    fit();
    geography().then((g) => { geo = g; rebuild(); }).catch(() => {});
    wake();
    return {
      set(c, n) { counts = c; maxDots = n || maxDots; byC = Object.fromEntries(c.map((x) => [x.c, x])); rebuild(); },
      select(k) { selected = k; if (still) draw(); },
      get byC() { return byC; },
      fit,
    };
  }

  window.Ares = { C, TenderMap, name: (k) => (C[k] ? C[k][2] : k) };
})();
