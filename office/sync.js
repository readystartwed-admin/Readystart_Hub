/* Readystart Hub 2.6.0: 설계사무소 · 사옥 3D 에서 바꾼 내용을 로그인한 계정에 온라인 저장한다.
   다른 PC 에서 같은 계정으로 로그인하면 같은 카드 · 일정 · 넣은 모델 · 명함 사진 · 설정이 보인다.

   - 페이지의 다른 스크립트보다 먼저 읽는다 (<head> 맨 위). 처음에 계정의 저장 내용을 받아
     localStorage 에 넣어 두므로, 페이지는 예전처럼 localStorage 만 읽으면 된다.
   - localStorage 의 'rs-' 로 시작하는 값, IndexedDB 'rs-hq-models' · 'rs-office-glb' 의 항목을 저장한다.
   - 페이지가 값을 바꾸면 (setItem / removeItem / IndexedDB put · delete) 잠시 뒤 Hub 로 보내고,
     Hub 가 로그인한 계정(Supabase)에 저장한다. 인터넷이 끊겼거나 로그인 전이면 표시해 두었다가 다음에 보낸다.
   - Hub 와 이 페이지 사이 통신은 Hub 안의 작은 웹 서버(127.0.0.1)로 하고, 주소에 붙은 일회용 열쇠(?k=)가 맞아야 한다.
   - IndexedDB 를 읽는 페이지 코드는 RSSync.ready 를 기다린 뒤 읽는다 (계정에서 받은 모델이 먼저 들어가게). */
/* Hub 2.9.14: Hub 에서 다른 메뉴(대시보드 등)로 가 있으면 Hub 가 window.__rsHidden = true 로 알려 준다.
   그동안은 3D 화면을 초당 60장 대신 4장만 그려서, 보이지도 않는 화면이 그래픽카드를 계속 쓰지 않게 한다
   (사옥 3D 가 숨겨진 채로 그래픽카드 3D 를 약 70% 써서 대시보드 애니메이션이 버벅였다). */
(function () {
  const raf = window.requestAnimationFrame.bind(window);
  window.__rsHidden = false;
  window.requestAnimationFrame = function (cb) {
    if (window.__rsHidden) return setTimeout(function () { cb(performance.now()); }, 250);
    return raf(cb);
  };
})();
(function () {
  'use strict';
  const KEY = new URLSearchParams(location.search).get('k') || '';
  const DBS = ['rs-hq-models', 'rs-office-glb'];          // 저장소 이름 (둘 다 object store 'm')
  const SYNCED = k => typeof k === 'string' && k.startsWith('rs-') && !k.startsWith('rs-sync-');
  const META = 'rs-sync-meta';
  const LS = window.localStorage;
  const rawSet = Storage.prototype.setItem, rawDel = Storage.prototype.removeItem;
  const lget = k => { try { return LS.getItem(k); } catch (e) { return null; } };
  const lset = (k, v) => { try { rawSet.call(LS, k, v); } catch (e) { } };
  const ldel = k => { try { rawDel.call(LS, k); } catch (e) { } };
  const lkeys = () => { const out = []; try { for (let i = 0; i < LS.length; i++) { const k = LS.key(i); if (SYNCED(k)) out.push(k); } } catch (e) { } return out; };
  let meta; try { meta = JSON.parse(lget(META)) || {}; } catch (e) { meta = {}; }
  meta.known = meta.known || {}; meta.dirty = meta.dirty || {};
  const saveMeta = () => lset(META, JSON.stringify(meta));
  const S = window.RSSync = { online: false, user: null, ready: Promise.resolve(), status: 'local' };

  function call(method, path, body, type) {
    const h = { 'X-Readystart': KEY };
    if (type) h['Content-Type'] = type;
    return fetch(path, { method, headers: h, body, keepalive: !!body && body.length < 60000 })
      .then(r => { if (!r.ok) throw new Error('sync ' + r.status); return r; });
  }

  // ---------------------------------------------------------------- 처음: 계정의 저장 내용 받기 (동기)
  let st = null;
  if (KEY) {
    try {
      const x = new XMLHttpRequest();
      x.open('GET', '/__sync/state', false);
      x.setRequestHeader('X-Readystart', KEY);
      x.send(null);
      if (x.status === 200) st = JSON.parse(x.responseText);
    } catch (e) { }
  }
  let wipe = false;
  const pend = { set: {}, del: [] };
  if (st && st.online && st.user) {
    S.online = true; S.user = st.user; S.status = 'online';
    if (meta.user && meta.user !== st.user) {      // 이 PC 에 남은 것은 다른 계정의 내용 → 지우고 이 계정 것으로
      lkeys().forEach(ldel);
      meta = { user: st.user, known: {}, dirty: {} };
      wipe = true;
    }
    meta.user = st.user;
    const kv = st.kv || {};
    for (const k of lkeys()) {
      if (k in kv || meta.dirty[k]) continue;
      if (meta.known[k]) { ldel(k); delete meta.known[k]; }   // 다른 PC 에서 지움
      else pend.set[k] = lget(k);                            // 처음 올리는 이 PC 의 내용
    }
    for (const k in kv) {
      if (k.startsWith('blob:') || !SYNCED(k)) continue;
      if (meta.dirty[k]) continue;
      lset(k, kv[k]); meta.known[k] = 1;
    }
    for (const k in meta.dirty) {                            // 인터넷이 끊겼을 때 바꾼 것
      if (k.startsWith('blob:')) continue;
      const v = lget(k);
      if (v === null) pend.del.push(k); else pend.set[k] = v;
    }
    saveMeta();
  } else if (st && st.reason) {
    S.status = st.reason;
  }

  // ---------------------------------------------------------------- localStorage 바뀜 → 보내기
  let timer = 0;
  function flushKV() {
    clearTimeout(timer); timer = 0;
    if (!S.online) return;
    const set = Object.assign({}, pend.set), del = pend.del.slice();
    pend.set = {}; pend.del = [];
    if (!Object.keys(set).length && !del.length) return;
    call('PUT', '/__sync/kv', JSON.stringify({ set, del }), 'application/json').then(() => {
      for (const k in set) { if (lget(k) === set[k]) { delete meta.dirty[k]; meta.known[k] = 1; } }
      for (const k of del) { if (lget(k) === null) { delete meta.dirty[k]; delete meta.known[k]; } }
      saveMeta();
    }).catch(e => console.warn('[sync] kv', e));
  }
  const later = () => { if (!timer) timer = setTimeout(flushKV, 800); };
  Storage.prototype.setItem = function (k, v) {
    rawSet.call(this, k, v);
    if (this === LS && SYNCED(k)) { meta.dirty[k] = 1; saveMeta(); pend.set[k] = String(v); pend.del = pend.del.filter(q => q !== k); later(); }
  };
  Storage.prototype.removeItem = function (k) {
    rawDel.call(this, k);
    if (this === LS && SYNCED(k)) { meta.dirty[k] = 1; saveMeta(); delete pend.set[k]; if (!pend.del.includes(k)) pend.del.push(k); later(); }
  };
  addEventListener('pagehide', flushKV);

  // ---------------------------------------------------------------- IndexedDB 값 ↔ 파일 한 개
  // 값 안의 ArrayBuffer · Blob · File 은 뒤쪽 바이트로 빼고, 나머지는 JSON 머리말에 둔다.
  async function pack(v) {
    const parts = [];
    async function walk(x) {
      if (x instanceof ArrayBuffer) { parts.push(new Uint8Array(x)); return { $b: parts.length - 1, k: 'ab' }; }
      if (ArrayBuffer.isView(x)) { parts.push(new Uint8Array(x.buffer, x.byteOffset, x.byteLength)); return { $b: parts.length - 1, k: 'ab' }; }
      if (x instanceof Blob) {
        parts.push(new Uint8Array(await x.arrayBuffer()));
        const o = { $b: parts.length - 1, k: x instanceof File ? 'file' : 'blob', type: x.type };
        if (x instanceof File) { o.name = x.name; o.lm = x.lastModified; }
        return o;
      }
      if (Array.isArray(x)) { const out = []; for (const y of x) out.push(await walk(y)); return out; }
      if (x && typeof x === 'object') { const out = {}; for (const k in x) out[k] = await walk(x[k]); return { $o: out }; }
      return x;
    }
    const tree = await walk(v);
    const sizes = parts.map(p => p.byteLength);
    const h2 = new TextEncoder().encode(JSON.stringify({ v: tree, sizes }));
    const total = 4 + h2.length + sizes.reduce((a, b) => a + b, 0);
    const out = new Uint8Array(total);
    new DataView(out.buffer).setUint32(0, h2.length, true);
    out.set(h2, 4);
    let o = 4 + h2.length;
    for (const p of parts) { out.set(p, o); o += p.byteLength; }
    return out;
  }
  function unpack(buf) {
    const u = new Uint8Array(buf), n = new DataView(u.buffer, u.byteOffset).getUint32(0, true);
    const h = JSON.parse(new TextDecoder().decode(u.subarray(4, 4 + n)));
    const offs = []; let o = 4 + n;
    for (const s of h.sizes) { offs.push([o, s]); o += s; }
    const part = i => u.buffer.slice(u.byteOffset + offs[i][0], u.byteOffset + offs[i][0] + offs[i][1]);
    function walk(x) {
      if (Array.isArray(x)) return x.map(walk);
      if (x && typeof x === 'object') {
        if ('$b' in x) {
          const b = part(x.$b);
          if (x.k === 'ab') return b;
          if (x.k === 'file') return new File([b], x.name || 'file', { type: x.type || '', lastModified: x.lm || Date.now() });
          return new Blob([b], { type: x.type || '' });
        }
        if ('$o' in x) { const out = {}; for (const k in x.$o) out[k] = walk(x.$o[k]); return out; }
      }
      return x;
    }
    return walk(h.v);
  }

  // ---------------------------------------------------------------- IndexedDB 바뀜 → 보내기
  let quiet = false;                     // 계정에서 받아 넣는 중 (다시 보내지 않게)
  const bkey = (db, id) => 'blob:' + db + '/' + String(id);
  const verOf = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const bq = new Map();                  // 보낼 차례인 항목 (같은 항목은 마지막 것만)
  let bbusy = false;
  async function pushBlob(k, value) {
    const ver = verOf();
    if (value === undefined) await call('DELETE', '/__sync/blob?b=' + encodeURIComponent(k));
    else await call('PUT', '/__sync/blob?b=' + encodeURIComponent(k) + '&v=' + ver, await pack(value), 'application/octet-stream');
    if (value === undefined) delete meta.known[k]; else meta.known[k] = ver;
    delete meta.dirty[k]; saveMeta();
  }
  async function drain() {
    if (bbusy || !S.online) return;
    bbusy = true;
    try {
      while (bq.size) {
        const [k, value] = bq.entries().next().value; bq.delete(k);
        try { await pushBlob(k, value); } catch (e) { console.warn('[sync] blob', k, e); }
      }
    } finally { bbusy = false; }
  }
  function queueBlob(db, id, value) {
    const k = bkey(db, id);
    meta.dirty[k] = 1; saveMeta();
    bq.set(k, value); setTimeout(drain, 300);
  }
  const P = IDBObjectStore.prototype, rawPut = P.put, rawAdd = P.add, rawIdbDel = P.delete;
  const ours = s => { try { return DBS.includes(s.transaction.db.name); } catch (e) { return false; } };
  function after(req, f) { req.addEventListener('success', f); return req; }
  P.put = function (v, id) { const r = rawPut.apply(this, arguments); if (!quiet && ours(this)) { const db = this.transaction.db.name; after(r, () => queueBlob(db, id, v)); } return r; };
  P.add = function (v, id) { const r = rawAdd.apply(this, arguments); if (!quiet && ours(this)) { const db = this.transaction.db.name; after(r, () => queueBlob(db, id, v)); } return r; };
  P.delete = function (id) { const r = rawIdbDel.apply(this, arguments); if (!quiet && ours(this) && !(id instanceof IDBKeyRange)) { const db = this.transaction.db.name; after(r, () => queueBlob(db, id, undefined)); } return r; };

  // ---------------------------------------------------------------- 처음: 모델 · 사진 맞추기 (비동기, 페이지는 ready 를 기다림)
  const open = name => new Promise((res, rej) => { const r = indexedDB.open(name, 1); r.onupgradeneeded = () => r.result.createObjectStore('m'); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const tx = (d, mode, f) => new Promise((res, rej) => { const t = d.transaction('m', mode); let q; quiet = true; try { q = f(t.objectStore('m')); } finally { quiet = false; } t.oncomplete = () => res(q && q.result); t.onerror = () => rej(t.error); });

  async function syncBlobs() {
    const kv = st.kv || {};
    const remote = {};
    for (const k in kv) if (k.startsWith('blob:')) remote[k] = kv[k];
    for (const name of DBS) {
      let d; try { d = await open(name); } catch (e) { continue; }
      try {
        if (wipe) await tx(d, 'readwrite', s => s.clear());
        const local = await tx(d, 'readonly', s => s.getAllKeys());
        const pre = 'blob:' + name + '/';
        for (const id of local) {                          // 이 PC 에만 있는 것
          const k = bkey(name, id);
          if (k in remote || meta.dirty[k]) continue;
          if (meta.known[k]) { await tx(d, 'readwrite', s => s.delete(id)); delete meta.known[k]; }  // 다른 PC 에서 지움
          else { const v = await tx(d, 'readonly', s => s.get(id)); meta.dirty[k] = 1; bq.set(k, v); }  // 처음 올림
        }
        for (const k in remote) {                          // 계정에 있는 것: 새로 바뀐 것만 받기
          if (!k.startsWith(pre) || meta.dirty[k] || meta.known[k] === remote[k]) continue;
          const id = k.slice(pre.length);
          try {
            const r = await call('GET', '/__sync/blob?b=' + encodeURIComponent(k));
            const v = unpack(await r.arrayBuffer());
            await tx(d, 'readwrite', s => s.put(v, id));
            meta.known[k] = remote[k];
          } catch (e) { console.warn('[sync] get', k, e); }
        }
        for (const k in meta.dirty) {                      // 인터넷이 끊겼을 때 바꾼 것
          if (!k.startsWith(pre) || bq.has(k)) continue;
          const id = k.slice(pre.length);
          const v = await tx(d, 'readonly', s => s.get(id));
          bq.set(k, v === undefined ? undefined : v);
        }
      } finally { d.close(); }
    }
    saveMeta();
  }
  if (S.online) {
    S.ready = syncBlobs().catch(e => console.warn('[sync] start', e)).then(() => { flushKV(); setTimeout(drain, 500); });
  }

  // 다른 화면(사옥 3D ↔ 설계사무소)으로 갈 때 열쇠를 같이 넘긴다
  S.go = url => { location.href = url + location.search; };
})();
