/* 큰 STEP 을 면 묶음 여러 개로 나눈다 (worker.js 가 쓴다).
   3D 엔진(occt-import-js)은 메모리를 2GB 까지만 쓸 수 있어서, 한 덩어리에 면이 2만 개쯤 되면 면 나누기가 조용히
   모두 실패해 '삼각형 0개' 가 된다. 그래서 STEP 글을 직접 읽어, 면을 조금씩만 담은 작은 STEP 여러 개로 다시 쓴다.
   - 솔리드는 같은 번호의 '면 모음'(SHELL_BASED_SURFACE_MODEL)으로 바꿔 써서 조립 위치가 그대로 따라온다
   - 조각난 면은 엔진이 색을 놓치므로, 색은 여기서 직접 읽어 한 묶음에 한 색의 면만 담는다
   - 묶음마다 그 면에 필요한 줄만 담는다 */
"use strict";
(function (root) {
  const SOLID = new Set(["MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS", "SHELL_BASED_SURFACE_MODEL", "FACETED_BREP"]);
  const SHELL = new Set(["CLOSED_SHELL", "OPEN_SHELL"]);
  const ROOT = new Set(["SHAPE_DEFINITION_REPRESENTATION", "CONTEXT_DEPENDENT_SHAPE_REPRESENTATION",
                        "SHAPE_REPRESENTATION_RELATIONSHIP"]);
  const STYLE = new Set(["STYLED_ITEM", "OVER_RIDING_STYLED_ITEM"]);
  const KEEP = new Set([...SOLID, ...SHELL, ...ROOT, ...STYLE, "ORIENTED_CLOSED_SHELL", "VERTEX_POINT", "ADVANCED_FACE"]);

  function refs(t) {
    const out = [];
    for (let i = t.indexOf("#"); i >= 0; i = t.indexOf("#", i)) {
      let n = 0, c;
      while ((c = t.charCodeAt(++i)) >= 48 && c <= 57) n = n * 10 + c - 48;
      out.push(n);
    }
    return out;
  }

  /** STEP 글 → { at, len, kinds, faces, ... } */
  function index(text) {
    const d0 = text.indexOf("DATA;");
    if (d0 < 0) return null;
    const at = [], len = [], kinds = {};
    for (const k of KEEP) kinds[k] = [];
    const n = text.length;
    let i = d0 + 5;
    while (i < n) {
      let c = text.charCodeAt(i);
      if (c <= 32) { i++; continue; }
      if (c === 47 && text.charCodeAt(i + 1) === 42) { i = text.indexOf("*/", i) + 2; if (i < 2) break; continue; }   // 설명글
      if (c !== 35) break;                                       // ENDSEC;
      let id = 0;
      while ((c = text.charCodeAt(++i)) >= 48 && c <= 57) id = id * 10 + c - 48;
      while (c !== 61 && i < n) c = text.charCodeAt(++i);        // =
      while ((c = text.charCodeAt(++i)) <= 32) { /* 빈칸 */ }
      const s = i;
      // 문장 끝(;) 찾기. 작은따옴표 안의 ; 는 건너뛴다
      let q = text.indexOf("'", i), e = text.indexOf(";", i);
      while (q >= 0 && q < e) {
        const q2 = text.indexOf("'", q + 1);
        if (q2 < 0) return null;
        if (e < q2) e = text.indexOf(";", q2);
        q = text.indexOf("'", q2 + 1);
      }
      if (e < 0) return null;                                    // 잘린 파일
      at[id] = s; len[id] = e - s;
      if (c === 40) {                                            // 여러 형식을 합친 줄
        if (text.slice(s, e).includes("SHAPE_REPRESENTATION_RELATIONSHIP")) kinds.SHAPE_REPRESENTATION_RELATIONSHIP.push(id);
      } else {
        let p = s;
        while ((c = text.charCodeAt(p)) === 95 || (c >= 48 && c <= 57) || (c >= 65 && c <= 90)) p++;
        const k = kinds[text.slice(s, p)];
        if (k) k.push(id);
      }
      i = e + 1;
    }
    return { text, d0, at, len, kinds };
  }

  const get = (ix, id) => ix.at[id] === undefined ? "" : ix.text.substr(ix.at[id], ix.len[id]);
  const typeOf = (t) => t.slice(0, t.indexOf("(")).trim();

  /** 길이 단위 → mm 배율 */
  function unit(text) {
    if (/CONVERSION_BASED_UNIT\s*\(\s*'INCH/i.test(text)) return 25.4;
    const m = /SI_UNIT\s*\(\s*(\$|\.[A-Z]+\.)\s*,\s*\.METRE\.\s*\)/.exec(text);
    return m ? ({ ".MILLI.": 1, ".CENTI.": 10, "$": 1000, ".MICRO.": 0.001 })[m[1]] || 1 : 1;
  }

  /** 실제 꼭짓점으로 잰 모델 크기(가로 · 세로 · 높이 평균, mm). 아주 먼 곳에 중심을 둔 큰 원 때문에 크기를 잘못 재지 않게 */
  function size(ix) {
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (const v of ix.kinds.VERTEX_POINT) {
      const r = refs(get(ix, v));
      const t = get(ix, r[r.length - 1]);
      const p = t.slice(t.lastIndexOf("(") + 1).split(",");
      for (let k = 0; k < 3; k++) {
        const x = parseFloat(p[k]);
        if (x < lo[k]) lo[k] = x;
        if (x > hi[k]) hi[k] = x;
      }
    }
    const s = (hi[0] - lo[0] + hi[1] - lo[1] + hi[2] - lo[2]) / 3;
    return s > 0 && isFinite(s) ? s * unit(ix.text) : 0;
  }

  const NAMED = { red: [1, 0, 0], green: [0, 1, 0], blue: [0, 0, 1], yellow: [1, 1, 0], magenta: [1, 0, 1], cyan: [0, 1, 1],
                  black: [0, 0, 0], white: [1, 1, 1] };

  // 엔진이 주는 색과 같게 (sRGB → 선형)
  const lin = (v) => v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);

  /** 붙어 있는 것(면 · 껍질 · 솔리드) 번호 → 색 [r, g, b] */
  function colors(ix) {
    const memo = new Map(), out = new Map();
    const find = (id, deep) => {
      if (memo.has(id)) return memo.get(id);
      const t = get(ix, id), k = typeOf(t);
      let c = null;
      if (k === "COLOUR_RGB") c = t.slice(t.lastIndexOf("'") + 1).replace(/[^\d.eE+\-,]/g, "").split(",").filter(Boolean).map((v) => lin(+v));
      else if (k === "DRAUGHTING_PRE_DEFINED_COLOUR") c = NAMED[(/'(\w+)'/.exec(t) || [])[1]] || null;
      else if (k !== "CURVE_STYLE" && deep < 9) for (const r of refs(t)) if ((c = find(r, deep + 1))) break;
      memo.set(id, c);
      return c;
    };
    for (const k of STYLE) for (const s of ix.kinds[k]) {      // 덮어쓴 색(OVER_RIDING)이 나중
      const r = refs(get(ix, s)), n = k === "STYLED_ITEM" ? 1 : 2;
      const item = r[r.length - n];
      for (const q of r.slice(0, -n)) { const c = find(q, 0); if (c) { out.set(item, c); break; } }
    }
    return out;
  }

  /** 나눌 계획: 묶음마다 { faces: 껍질 번호 → 면 번호들, n, color }. per: 묶음 하나의 면 수 */
  function plan(ix, per) {
    const col = colors(ix), groups = new Map(), seen = new Set();
    for (const k of SOLID) for (const s of ix.kinds[k]) for (const sh of shellsOf(ix, s)) {
      if (seen.has(sh)) continue;
      seen.add(sh);
      const base = col.get(sh) || col.get(s) || null;
      for (const f of refs(get(ix, sh))) {
        const c = col.get(f) || base, key = c ? c.join() : "";
        if (!groups.has(key)) groups.set(key, { color: c, list: [] });
        groups.get(key).list.push([sh, f]);
      }
    }
    const parts = [];
    for (const { color, list } of groups.values())
      for (let i = 0; i < list.length; i += per) parts.push(part(list.slice(i, i + per), color));
    return parts;
  }

  function part(list, color) {
    const faces = new Map();
    for (const [sh, f] of list) { if (!faces.has(sh)) faces.set(sh, []); faces.get(sh).push(f); }
    return { list, faces, n: list.length, color };
  }

  /** 읽지 못한 묶음을 반으로 */
  function halve(p) {
    const h = p.list.length >> 1;
    return [part(p.list.slice(0, h), p.color), part(p.list.slice(h), p.color)];
  }

  function shellsOf(ix, solid) {
    const out = [];
    for (const r of refs(get(ix, solid))) {
      const t = get(ix, r), k = typeOf(t);
      if (SHELL.has(k)) out.push(r);
      else if (k === "ORIENTED_CLOSED_SHELL") for (const q of refs(t)) if (SHELL.has(typeOf(get(ix, q)))) out.push(q);
    }
    return out;
  }

  /** 줄 안의 목록에서 bad 번호들을 뺀다 */
  function drop(t, bad) {
    return t.replace(/\(([#\d,\s]*)\)/g, (m, l) => {
      if (!l.includes("#")) return m;
      return "(" + l.split(",").filter(x => !bad(parseInt(x.trim().slice(1), 10))).join(",") + ")";
    });
  }

  /** 묶음 하나의 STEP 글 */
  function build(ix, p) {
    const part = p.faces;
    const solids = new Map();                        // 솔리드 → 이 묶음에 면이 있는 껍질들
    const all = new Set();
    for (const k of SOLID) for (const s of ix.kinds[k]) {
      all.add(s);
      const sh = shellsOf(ix, s).filter(x => part.has(x));
      if (sh.length) solids.set(s, sh);
    }
    const gone = (id) => all.has(id) && !solids.has(id);
    const done = new Set(), out = [];
    const walk = (from) => {
      const st = [from];
      while (st.length) {
        const id = st.pop();
        if (done.has(id) || ix.at[id] === undefined) continue;
        done.add(id);
        let t;
        if (solids.has(id)) {
          t = "SHELL_BASED_SURFACE_MODEL('',(" + solids.get(id).map(x => "#" + x).join(",") + "))";
        } else if (part.has(id)) {
          t = "OPEN_SHELL('',(" + part.get(id).map(x => "#" + x).join(",") + "))";
        } else {
          t = get(ix, id);
          if (t.includes("REPRESENTATION")) t = drop(t, gone);
        }
        out.push("#" + id + "=" + t + ";");
        for (const r of refs(t)) if (!done.has(r)) st.push(r);
      }
    };
    for (const k of ROOT) for (const r of ix.kinds[k]) walk(r);
    return ix.text.slice(0, ix.d0) + "DATA;\n" + out.join("\n") + "\nENDSEC;\nEND-ISO-10303-21;\n";
  }

  root.rsSplit = { index, size, plan, halve, build, faces: (ix) => ix.kinds.ADVANCED_FACE.length };
})(typeof self !== "undefined" ? self : globalThis);
