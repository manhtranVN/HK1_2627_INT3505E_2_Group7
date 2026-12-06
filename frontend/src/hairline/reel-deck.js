/**
 * Reel Deck: an archival screening tray holding eight film canisters leaning
 * back at rest. Moving the pointer over the resting top edges stands the
 * targeted reel upright and lifts it while neighbouring canisters part outward
 * on a staggered 700ms ease-out clock. Twin spool hubs encode each reel index.
 */
const {
  Cam, clamp, facing, fillet, fit, hull, open, poly, proj, rad, ringAt, rrect, run, seg,
  tdone, tset, tval, tween, disposer, mk, place, pointer, reflect, register,
} = HL;

const N = 8, W = 86, H = 56, G = 13, TW = 24, TH = 7, TABS = [6, 31, 56], TK = 1.6;
const REST = -12, BACK = -24, FWD = 20, LIFT = 16;
const X0 = -5, X1 = W + 5, Y0 = -9, Y1 = (N - 1) * G + 9, WH = 20, WR = 6, WT = 2.4;

const LR = (pts) => (pts[0][0] <= pts[pts.length - 1][0] ? pts : pts.slice().reverse());

function tray(P, front, outer, inner) {
  const far = [
    [poly(hull(ringAt(P, outer, 0).concat(ringAt(P, outer, WH)))), 'sil'],
    [poly(ringAt(P, inner, WH)), 'nf'],
    [open(ringAt(P, run(inner, (q) => !front(q)), 2.5)), 'nf lo'],
  ];
  const iF = LR(ringAt(P, run(inner, front), WH));
  const oT = LR(ringAt(P, run(outer, front), WH));
  const oB = LR(ringAt(P, run(outer, front), 0));
  const hx = (X0 + X1) / 2, onFront = (ring) => ring.map((q) => P(q.u, Y1, q.v));
  const near = [
    [poly([...iF, oT[oT.length - 1], ...oB.slice().reverse(), oT[0]]), 'fo'],
    [open(oT), 'nf lo'],
    [open(iF), 'nf'],
    [open([oT[0], ...oB, oT[oT.length - 1]]), 'nf sil'],
    [poly(onFront(rrect(hx - 12, 6.5, hx + 12, 12.5, 3, 5))), 'nf'],
    [poly(onFront(rrect(hx - 10, 8, hx + 10, 11, 1.5, 5))), 'nf lo'],
  ];
  return { far, near };
}

function canister(i) {
  const n = N - i, t0 = TABS[(N - 1 - i) % 3];
  const shape = fillet(
    [[0, 0], [W, 0], [W, H], [t0 + TW, H], [t0 + TW, H + TH], [t0, H + TH], [t0, H], [0, H]],
    [1.2, 1.2, 3.2, 1.8, 2.4, 2.4, 1.8, 3.2],
  );
  return { n, t0, shape };
}

function pose(P, i, t0, shape, th, lift) {
  const yb = i * G, s = Math.sin(rad(th)), c = Math.cos(rad(th));
  const w = (u, v) => P(u, yb + v * s, v * c + lift);
  const wb = (u, v) => P(u, yb + v * s - TK * c, v * c + TK * s + lift);
  const hubs = [];
  for (let k = 0; k < 8; k += 1) {
    hubs.push(w(t0 + TW / 2 + ((k % 4) - 1.5) * 3.8, H + TH / 2 + (0.5 - Math.floor(k / 4)) * 2.8));
  }
  const slot = fillet([[10, H - 15], [W - 10, H - 15], [W - 10, H - 6], [10, H - 6]], [1.6, 1.6, 1.6, 1.6], 3);
  return {
    back: poly(shape.map((p) => wb(p[0], p[1]))),
    face: poly(shape.map((p) => w(p[0], p[1]))),
    slot: poly(slot.map((p) => w(p[0], p[1]))),
    guides: [H - 22, H - 30, H - 38].map((v) => seg(w(8, v), w(W - 8, v))).join(''),
    hubs,
  };
}

function mount({ stage, svg, read }, value) {
  const bag = disposer();
  let stag = value;

  const C = Cam(45, 0.5, 1.6);
  fit(C, [[X0, Y0, 0], [X1, Y1, -8], [X1, Y0, 0], [X0, Y1, 0], [X0, Y0, H + TH], [X1, Y0, H + TH + LIFT]], 200, 166);
  const P = proj(C), front = facing(C);
  const outer = rrect(X0, Y0, X1, Y1, WR, 6), inner = rrect(X0 + WT, Y0 + WT, X1 - WT, Y1 - WT, WR - WT, 6);
  const paths = tray(P, front, outer, inner);

  const g = mk('g', {}, svg);
  reflect(svg, g, P, front, outer, 0, 14);
  for (const [d, cls] of paths.far) mk('path', { d, class: cls }, g);

  const canisters = [];
  for (let i = 0; i < N; i += 1) {
    const { n, t0, shape } = canister(i);
    const grp = mk('g', {}, g);
    const back = mk('path', { class: 'lo' }, grp), face = mk('path', { class: 'sil' }, grp);
    const slot = mk('path', { class: 'nf' }, grp), guides = mk('path', { class: 'nf lo' }, grp);
    const hubs = [];
    for (let k = 0; k < 8; k += 1) hubs.push(mk('circle', { r: 1.05, class: `dot ${k === n - 1 ? 'm' : 'off'}` }, grp));
    canisters.push({ n, t0, shape, back, face, slot, guides, hubs, a: tween(REST), z: tween(0) });
  }

  for (const [d, cls] of paths.near) mk('path', { d, class: cls }, g);

  const top = (i) => P(W / 2, i * G + H * Math.sin(rad(REST)), H * Math.cos(rad(REST)));
  const c0 = top(0), c1 = top(1), d = [c1[0] - c0[0], c1[1] - c0[1]];
  const px0 = P(0, 0, 0), px1 = P(1, 0, 0), ex = [px1[0] - px0[0], px1[1] - px0[1]];
  const HALF = W / 2 + 6, det = d[0] * ex[1] - d[1] * ex[0];

  function hit([x, y]) {
    const qx = x - c0[0], qy = y - c0[1];
    const s = (qx * ex[1] - qy * ex[0]) / det, r = (d[0] * qy - d[1] * qx) / det;
    if (Math.abs(r) > HALF || s < -0.5 || s > N + 1) return -1;
    return clamp(Math.round(s), 0, N - 1);
  }

  function draw(i, th, lift) {
    const cd = canisters[i], q = pose(P, i, cd.t0, cd.shape, th, lift);
    cd.back.setAttribute('d', q.back);
    cd.face.setAttribute('d', q.face);
    cd.slot.setAttribute('d', q.slot);
    cd.guides.setAttribute('d', q.guides);
    for (let k = 0; k < 8; k += 1) place(cd.hubs[k], q.hubs[k]);
  }

  for (let i = 0; i < N; i += 1) draw(i, REST, 0);
  const restIndex = N - 1;
  canisters[restIndex].face.classList.add('hi');
  read.textContent = 'rest';

  let active = -1, last = '';
  const { wake, unregister } = register(stage, (_dt, now) => {
    let busy = false;
    for (let i = 0; i < N; i += 1) {
      const cd = canisters[i];
      if (!tdone(cd.a, now) || !tdone(cd.z, now)) {
        draw(i, tval(cd.a, now), tval(cd.z, now));
        busy = true;
      }
    }
    return busy;
  });
  bag.add(unregister);

  function choose(a) {
    if (a === active) return;
    active = a;
    const now = performance.now();
    for (let i = 0; i < N; i += 1) {
      const cd = canisters[i];
      cd.face.classList.toggle('hi', i === (a < 0 ? restIndex : a));
      cd.hubs.forEach((p, k) => p.setAttribute('class', k === cd.n - 1 ? (i === a ? 'dot' : 'dot m') : 'dot off'));
      const targetAngle = a < 0 ? REST : i < a ? BACK : i > a ? FWD : 0;
      const delay = a < 0 ? (N - 1 - i) * stag * 0.4 : Math.abs(i - a) * stag;
      tset(cd.a, targetAngle, now, delay);
      tset(cd.z, i === a ? LIFT : 0, now, delay);
    }
    const nextRead = a < 0 ? 'rest' : `reel ${String(canisters[a].n).padStart(2, '0')}`;
    if (nextRead !== last) { read.textContent = nextRead; last = nextRead; }
    wake();
  }

  bag.add(pointer(stage, { move: (p) => choose(hit(p)), leave: () => choose(-1) }));
  bag.add(() => svg.replaceChildren());
  return { set(v) { stag = v; }, destroy: bag.dispose };
}

hairline({
  name: 'reel-deck',
  means: 'Eight film reels resting in a screening tray; hover a reel to lift and inspect it.',
  rules: [1, 2, 4, 5, 8, 9],
  range: [20, 44, 72],
  tour: [[248, 104], [218, 119], [160, 148], null],
  mount,
});
