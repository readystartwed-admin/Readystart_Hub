/* Readystart Hub 3D 미리보기: STEP · IGES 를 화면과 따로(Web Worker) 읽는다.
   - 큰 모델을 읽는 1분 가까이 3D 화면 · 단추 · 시간 표시가 멈추지 않게
   - 한 번 읽은 모양은 Hub 에 맡겨 두고(/__cad/mesh), 다음에는 STEP 을 다시 읽지 않고 바로 연다
   주고받는 모양(묶음)은 아래 pack() 형식 하나: 저장해 둔 것을 읽을 때도, 새로 읽을 때도 같다. */
"use strict";
importScripts("vendor/occt-import-js.js", "split.js");

const MAGIC = 0x314d5352;            // "RSM1"
let occtReady = null;
function occt() {
  if (!occtReady) occtReady = occtimportjs({ locateFile: (f) => "vendor/" + f });
  return occtReady;
}

function say(stage, extra) { postMessage(Object.assign({ type: "stage", stage }, extra || {})); }

// 모양 묶음: "RSM1" u32 · 머리 길이 u32 · 머리(JSON) · 4바이트 맞춤 · [메시마다 위치 f32 · 법선 i16 · 번호 u32]
function pack(meshes) {
  const head = { v: 1, tris: 0, meshes: [] };
  let off = 0;
  const parts = [];
  const a4 = (n) => (n + 3) & ~3;
  for (const m of meshes) {
    const pos = Float32Array.from(m.attributes.position.array);
    const nsrc = m.attributes.normal ? m.attributes.normal.array : null;
    const idx = Uint32Array.from(m.index.array);
    const h = { color: m.color || null, nPos: pos.length, nIdx: idx.length, hasN: !!nsrc, groups: [] };
    if (m.brep_faces && m.brep_faces.some(f => f.color))
      for (const f of m.brep_faces) h.groups.push([f.first, f.last, f.color || null]);
    head.tris += idx.length / 3;
    h.oPos = off; parts.push(pos); off += pos.byteLength;
    if (nsrc) {
      const nrm = new Int16Array(nsrc.length);
      for (let i = 0; i < nsrc.length; i++) nrm[i] = Math.max(-32767, Math.min(32767, Math.round(nsrc[i] * 32767)));
      h.oNrm = off; parts.push(nrm); off = a4(off + nrm.byteLength);
    }
    h.oIdx = off; parts.push(idx); off += idx.byteLength;
    head.meshes.push(h);
  }
  const hj = new TextEncoder().encode(JSON.stringify(head));
  const base = a4(8 + hj.length);
  const out = new ArrayBuffer(base + off);
  const dv = new DataView(out);
  dv.setUint32(0, MAGIC, true);
  dv.setUint32(4, hj.length, true);
  new Uint8Array(out, 8, hj.length).set(hj);
  let p = base;
  for (const t of parts) {
    new Uint8Array(out, p, t.byteLength).set(new Uint8Array(t.buffer, t.byteOffset, t.byteLength));
    p += t.byteLength;
    if (t instanceof Int16Array) p = base + a4(p - base);
  }
  return { buf: out, tris: head.tris };
}

async function gzip(buf, back) {
  const s = new Blob([buf]).stream().pipeThrough(back ? new DecompressionStream("gzip") : new CompressionStream("gzip"));
  return await new Response(s).arrayBuffer();
}

async function cached(path, key) {
  try {
    const r = await fetch("/__cad/mesh?p=" + encodeURIComponent(path), { headers: { "X-Readystart": key } });
    if (r.status !== 200) return null;
    const buf = await gzip(await r.arrayBuffer(), true);
    if (buf.byteLength < 8 || new DataView(buf).getUint32(0, true) !== MAGIC) return null;
    const hl = new DataView(buf).getUint32(4, true);
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hl)));
    if (!(head.tris > 0)) return null;               // 예전에 잘못 맡겨진 빈 모양(삼각형 0개)은 쓰지 않고 다시 읽는다
    return buf;
  } catch (e) {
    return null;
  }
}

// 색이 같은 면끼리 한 덩어리로 (면마다 따로 그리면 면이 2만 개인 모델은 화면이 몹시 느리다)
function merge(meshes, only) {
  const by = new Map();
  for (const m of meshes) {
    const pos = m.attributes.position.array, nrm = m.attributes.normal ? m.attributes.normal.array : null, idx = m.index.array;
    const faces = only === undefined && m.brep_faces && m.brep_faces.some(f => f.color) ? m.brep_faces
      : [{ first: 0, last: idx.length / 3 - 1, color: null }];
    for (const f of faces) {
      if (f.last < f.first) continue;
      const c = only !== undefined ? only : f.color || m.color || null, k = (c ? c.join() : "") + (nrm ? "n" : "");
      let b = by.get(k);
      if (!b) by.set(k, b = { color: c, pos: [], nrm: nrm ? [] : null, idx: [], nv: 0, ni: 0 });
      let lo = Infinity, hi = -1;
      for (let i = f.first * 3; i < (f.last + 1) * 3; i++) { const v = idx[i]; if (v < lo) lo = v; if (v > hi) hi = v; }
      const ix = new Uint32Array((f.last - f.first + 1) * 3);
      for (let i = 0; i < ix.length; i++) ix[i] = idx[f.first * 3 + i] - lo + b.nv;
      b.pos.push(Float32Array.from(pos.slice(lo * 3, hi * 3 + 3)));
      if (nrm) b.nrm.push(Float32Array.from(nrm.slice(lo * 3, hi * 3 + 3)));
      b.idx.push(ix); b.nv += hi - lo + 1; b.ni += ix.length;
    }
  }
  const cat = (list, T, n) => { const o = new T(n); let p = 0; for (const a of list) { o.set(a, p); p += a.length; } return o; };
  return [...by.values()].map((b) => ({ color: b.color, index: { array: cat(b.idx, Uint32Array, b.ni) },
    attributes: { position: { array: cat(b.pos, Float32Array, b.nv * 3) },
                  normal: b.nrm ? { array: cat(b.nrm, Float32Array, b.nv * 3) } : null } }));
}

// 큰 STEP: 면 묶음으로 나눠, 일꾼 2 ~ 3개가 하나씩 읽는다 (엔진 메모리 한도 2GB 를 넘지 않고, 더 빠르다)
const PER = 2500;                       // 묶음 하나의 면 수
function readParts(ix, params) {
  const todo = rsSplit.plan(ix, PER), all = todo.reduce((n, p) => n + p.n, 0);
  const got = [];
  let okFaces = 0, lost = 0, live = 0;
  const cores = (self.navigator && navigator.hardwareConcurrency) || 4;
  const n = Math.min(todo.length, cores >= 12 ? 3 : cores >= 4 ? 2 : 1);
  say("parts", { done: 0, total: 100 });
  return new Promise((resolve) => {
    const start = () => {
      live++;
      const w = new Worker("worker.js");
      let cur = null;
      const next = () => {
        cur = todo.shift();
        if (!cur) {
          w.terminate();
          if (--live === 0) resolve({ meshes: merge2(got), lost });
          return;
        }
        const step = new TextEncoder().encode(rsSplit.build(ix, cur));
        w.postMessage({ step, params, color: cur.color }, [step.buffer]);
      };
      const bad = () => {                       // 못 읽은 묶음은 반으로 나눠 다시, 아주 작아져도 안 되면 그 면만 뺀다
        if (cur.n > 40) todo.push(...rsSplit.halve(cur));
        else { okFaces += cur.n; lost += cur.n; }
      };
      const tell = () => say("parts", { done: Math.min(99, Math.round(okFaces * 100 / all)), total: 100 });
      w.onmessage = (e) => {
        if (e.data.meshes && e.data.meshes.length) { got.push(...e.data.meshes); okFaces += cur.n; } else bad();
        tell();
        next();
      };
      w.onerror = (e) => {                      // 엔진이 통째로 멈춤 → 새 일꾼으로
        if (e.preventDefault) e.preventDefault();
        w.terminate(); bad(); tell(); live--; start();
      };
      next();
    };
    for (let i = 0; i < n; i++) start();
  });
}
function merge2(list) { return merge(list.map((m) => ({ ...m, brep_faces: null }))); }

async function onePart({ step, params, color }) {
  let out = [];
  try {
    const lib = await occt();
    const r = lib.ReadStepFile(step, params);
    if (r && r.success && r.meshes) out = merge(r.meshes, color).filter((m) => m.index.array.length);
  } catch (e) { occtReady = null; }              // 메모리가 모자라 터졌으면 엔진을 새로 띄운다
  postMessage({ meshes: out }, out.flatMap((m) => [m.index.array.buffer, m.attributes.position.array.buffer,
                                                   ...(m.attributes.normal ? [m.attributes.normal.array.buffer] : [])]));
}

onmessage = async (ev) => {
  if (ev.data.step) { onePart(ev.data); return; }
  const { path, key } = ev.data;
  const t0 = Date.now();
  try {
    say("cache");
    const hit = await cached(path, key);
    if (hit) {
      postMessage({ type: "done", buf: hit, cached: true, ms: Date.now() - t0 }, [hit]);
      return;
    }
    say("engine");
    const r = await fetch("/__cad/file?p=" + encodeURIComponent(path), { headers: { "X-Readystart": key } });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = new Uint8Array(await r.arrayBuffer());
    say("read", { bytes: data.length });
    const low = path.toLowerCase().replace(/\.\d+$/, "");
    // 큰 파일은 면을 조금 덜 잘게 나눈다 (모양 차이는 거의 안 보이고, 삼각형 수 · 그리기 · 저장 크기가 절반 아래로)
    const big = data.length > 15 * 1024 * 1024;
    const params = { linearUnit: "millimeter", linearDeflectionType: "bounding_box_ratio",
                     linearDeflection: big ? 0.004 : 0.002, angularDeflection: big ? 0.8 : 0.5 };
    const count = (r) => (r && r.success && r.meshes) ? r.meshes.reduce((n, m) => n + m.index.array.length / 3, 0) : 0;
    const iges = low.endsWith(".igs") || low.endsWith(".iges");
    // 면이 많은 STEP 은 나눠 읽는다. 작은 것은 전처럼 한 번에, 그래서 모양이 안 나오면 그때 나눠 읽는다
    const split = async () => {
      if (iges) return null;
      let ix = null;
      try { ix = rsSplit.index(new TextDecoder("latin1").decode(data)); } catch (e) { return null; }
      if (!ix || !rsSplit.faces(ix)) return null;
      return ix;
    };
    const byParts = async (ix) => {
      const size = rsSplit.size(ix) || 250;
      const r = await readParts(ix, { linearUnit: "millimeter", linearDeflectionType: "absolute_value",
                                      linearDeflection: size * params.linearDeflection, angularDeflection: params.angularDeflection });
      return r.meshes.length ? { success: true, meshes: r.meshes, lost: r.lost } : null;
    };
    let res = null, ix = data.length > 6 * 1024 * 1024 ? await split() : null;
    if (ix && rsSplit.faces(ix) > 4000) res = await byParts(ix);
    if (!res) {
      const lib = await occt();
      try { res = (iges ? lib.ReadIgesFile : lib.ReadStepFile)(data, params); } catch (e) { occtReady = null; }
      if (count(res) === 0) {
        say("retry", { bytes: data.length });
        ix = ix || await split();
        const r2 = ix ? await byParts(ix) : null;
        if (r2) res = r2;
      } else if (res.meshes.reduce((n, m) => n + (m.brep_faces ? m.brep_faces.length : 0), 0) > 1500) {
        res.meshes = merge(res.meshes);
      }
    }
    if (!res || !res.success || !res.meshes || !res.meshes.length) throw new Error("no geometry");
    if (count(res) === 0) throw new Error("no surfaces (0 triangles)");
    const { buf } = pack(res.meshes);
    const ms = Date.now() - t0;
    postMessage({ type: "done", buf, cached: false, ms, lost: res.lost || 0 });   // 복사해서 보냄: 아래에서 저장에도 쓴다
    say("saving");
    try {
      const z = await gzip(buf, false);
      await fetch("/__cad/mesh?p=" + encodeURIComponent(path), { method: "PUT", body: z,
                  headers: { "X-Readystart": key, "Content-Type": "application/octet-stream", "X-Read-Ms": String(ms) } });
    } catch (e) { /* 맡기지 못해도 보기는 된다 */ }
    say("saved");
  } catch (e) {
    postMessage({ type: "error", msg: String(e && e.message || e) });
  }
};
