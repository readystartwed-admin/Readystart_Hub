/* Readystart Hub 3D 미리보기: STEP · IGES 를 화면과 따로(Web Worker) 읽는다.
   - 큰 모델을 읽는 1분 가까이 3D 화면 · 단추 · 시간 표시가 멈추지 않게
   - 한 번 읽은 모양은 Hub 에 맡겨 두고(/__cad/mesh), 다음에는 STEP 을 다시 읽지 않고 바로 연다
   주고받는 모양(묶음)은 아래 pack() 형식 하나: 저장해 둔 것을 읽을 때도, 새로 읽을 때도 같다. */
"use strict";
importScripts("vendor/occt-import-js.js");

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

onmessage = async (ev) => {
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
    occt();                                                   // 엔진 준비와 파일 받기를 같이
    const r = await fetch("/__cad/file?p=" + encodeURIComponent(path), { headers: { "X-Readystart": key } });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = new Uint8Array(await r.arrayBuffer());
    const lib = await occt();
    say("read", { bytes: data.length });
    const low = path.toLowerCase().replace(/\.\d+$/, "");
    // 큰 파일은 면을 조금 덜 잘게 나눈다 (모양 차이는 거의 안 보이고, 삼각형 수 · 그리기 · 저장 크기가 절반 아래로)
    const big = data.length > 15 * 1024 * 1024;
    const params = { linearUnit: "millimeter", linearDeflectionType: "bounding_box_ratio",
                     linearDeflection: big ? 0.004 : 0.002, angularDeflection: big ? 0.8 : 0.5 };
    const read = (pr) => (low.endsWith(".igs") || low.endsWith(".iges")) ? lib.ReadIgesFile(data, pr)
                                                                         : lib.ReadStepFile(data, pr);
    const count = (r) => (r && r.success && r.meshes) ? r.meshes.reduce((n, m) => n + m.index.array.length / 3, 0) : 0;
    let res = read(params);
    if (res && res.success && res.meshes && res.meshes.length && count(res) === 0) {
      // 면은 읽었는데 삼각형이 하나도 없음: 모델 크기(경계 상자)를 잘못 재서 면 나누기가 안 된 경우.
      // 크기에 기대지 않는 고정 간격(0.5mm, 메모리도 덜 씀)으로 한 번 더 읽는다
      say("retry", { bytes: data.length });
      res = null;
      res = read({ linearUnit: "millimeter", linearDeflectionType: "absolute_value", linearDeflection: 0.5,
                   angularDeflection: 0.8 });
    }
    if (!res || !res.success || !res.meshes || !res.meshes.length) throw new Error("no geometry");
    if (count(res) === 0) throw new Error("no surfaces (0 triangles)");
    const { buf } = pack(res.meshes);
    const ms = Date.now() - t0;
    postMessage({ type: "done", buf, cached: false, ms });   // 복사해서 보냄: 아래에서 저장에도 쓴다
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
