/* How cards make room for each other: what is written in frontend/flow.js, on usual pages and on thousands by chance. */
import { push, drop, hit } from "../custom_components/stillpanel/frontend/flow.js";
const room = { x: 0, y: 0, w: 12, h: 16 }, R = (id, x, y, w, h) => ({ id, x, y, w, h });
const go = (cards, id, want, over) => { const c = cards.find((q) => q.id === id), o = cards.filter((q) => q !== c), r = drop(o, c, { ...c, ...want }, over, room); if (!r) return null; const all = [r.to, ...o.map((q) => ({ ...q, ...r.moved[q.id] }))]; all.forEach((a, i) => all.forEach((b, j) => { if (i < j && hit(a, b)) throw Error("lie on each other " + a.id + b.id); })); return all.sort((a, b) => a.y - b.y || a.x - b.x).map((q) => `${q.id}${q.x},${q.y}`).join(" "); };
let bad = 0; const is = (name, a, b) => { if (a !== b) bad++; console.log(a === b ? "ok  " : "BAD ", name, a === b ? "" : `${a}  WANTED  ${b}`); };
const rows = [R("A", 0, 0, 12, 4), R("B", 0, 4, 12, 4), R("C", 0, 8, 12, 4), R("D", 0, 12, 12, 4)], four = [1, 2, 3, 4].map((n) => R("n" + n + ":", (n - 1) * 3, 0, 3, 3));
is("the lower of two on the upper one", go(rows.slice(0, 2), "B", { y: 1 }, { x: 5, y: 2 }), "B0,0 A0,4");
is("the last row to the top", go(rows, "D", { y: 0 }, { x: 5, y: 1 }), "D0,0 A0,4 B0,8 C0,12");
is("the first row down", go(rows, "A", { y: 8 }, { x: 5, y: 9 }), "B0,0 C0,4 A0,8 D0,12");
is("small: the last to the front", go(four, "n4:", { x: 0 }, { x: 1, y: 1 }), "n4:0,0 n1:3,0 n2:6,0 n3:9,0");
is("small: the first to the third", go(four, "n1:", { x: 6 }, { x: 7, y: 1 }), "n2:0,0 n3:3,0 n1:6,0 n4:9,0");
is("small: room at the right", go([...four.slice(0, 2), R("Z", 0, 3, 3, 3)], "Z", { y: 0 }, { x: 1, y: 1 }), "Z0,0 n1:3,0 n2:6,0");
is("small: no room at the right, so down", go([...four, R("Z", 0, 6, 3, 3)], "Z", { y: 0 }, { x: 1, y: 1 }), "Z0,0 n1:3,0 n2:6,0 n3:9,0 n4:9,3");
is("a small one on a wide one", go([R("A", 0, 0, 12, 4), R("Z", 3, 8, 4, 3)], "Z", { y: 1 }, { x: 4, y: 2 }), "Z3,0 A0,3");
is("a low one up between high ones", go([R("L", 0, 6, 12, 4), R("M", 0, 10, 12, 4), R("O", 0, 14, 12, 2)], "O", { y: 6 }, { x: 5, y: 7 }), "O0,6 L0,8 M0,12");
is("a free place", go([R("A", 0, 0, 6, 4), R("B", 0, 4, 6, 4)], "A", { x: 6, y: 9 }, { x: 8, y: 10 }), "B0,4 A6,9");
is("a little on a neighbour goes beside it", go([R("A", 0, 0, 12, 4), R("B", 0, 6, 12, 4)], "A", { y: 3 }, { x: 5, y: 4 }), "A0,2 B0,6");
is("nothing fits", push([R("A", 0, 0, 12, 16)], R("n", 0, 0, 4, 4), room), null);
/* any page, any move: nothing lies on another, nothing leaves the screen, nothing is lost, and it is quick */
let seed = 7; const rnd = (n) => (seed = (seed * 1103515245 + 12345) % 2147483648) % n; let slow = 0, none = 0;
for (let t = 0; t < 4000; t++) { const cards = []; for (let i = 0; i < 40; i++) { const w = 1 + rnd(12), h = 1 + rnd(5), r = R("c" + i, rnd(13 - w), rnd(17 - h), w, h); if (!cards.some((q) => hit(q, r))) cards.push(r); }
  const c = cards[rnd(cards.length)], from = performance.now(), over = { x: rnd(12), y: rnd(16) }, o = cards.filter((q) => q !== c), r = drop(o, rnd(4) ? c : null, { ...c, x: over.x, y: over.y }, over, room); slow = Math.max(slow, performance.now() - from); if (!r) { none++; continue; }
  const all = [r.to, ...o.map((q) => ({ ...q, ...r.moved[q.id] }))]; if (all.some((a, i) => a.x < 0 || a.y < 0 || a.x + a.w > 12 || a.y + a.h > 16 || all.some((b, j) => i < j && hit(a, b)))) { bad++; console.log("BAD ", JSON.stringify({ cards, c, over, r })); break; } }
console.log(`4000 moves by chance, ${none} without room, the slowest ${slow.toFixed(1)} ms`); process.exit(bad ? 1 : 0);
