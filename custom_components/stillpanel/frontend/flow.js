/* How cards make room for one that is moved: they go to the right; without room there, down. A card that moves on lets the ones it passes close up behind it. */
export const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
const reading = (a, b) => a.y - b.y || a.x - b.x;
const at = (r, x, y) => ({ ...r, x, y });
const TRIES = 4000;

/* places for a card that has to leave, the best one first */
function* places(c, fixed, rest, room, close) {
  const free = (p, more = []) => !fixed.some((q) => hit(p, q)) && !more.some((q) => hit(p, q)),
    X = room.x + room.w - c.w,
    Y = room.y + room.h - c.h;
  const first = function* (from, to, step, make, more) {
    for (let n = from; step > 0 ? n <= to : n >= to; n += step) if (free(make(n), more)) return yield make(n);
  };
  const row = (x) => at(c, x, c.y),
    column = (y) => at(c, c.x, y);
  if (close) {
    yield* first(c.x - 1, room.x, -1, row);
    yield* first(c.y - 1, room.y, -1, column);
  }
  yield* first(c.x + 1, X, 1, row);
  yield* first(c.y + 1, Y, 1, column);
  yield* first(c.y + 1, Y, 1, column, rest);
  for (let y = room.y; y <= Y; y++) for (let x = room.x; x <= X; x++) if (free(at(c, x, y), rest)) yield at(c, x, y);
}

/* others: the cards beside the moved one. to: its new place. close: it moves on, the others close up.
   Returns the new places by id, only of those that move, or null when there is no room. */
export function push(others, to, room, close = false) {
  if (to.x < room.x || to.y < room.y || to.x + to.w > room.x + room.w || to.y + to.h > room.y + room.h) return null;
  let left = TRIES;
  const order = (list) => [...list].sort((a, b) => (close ? reading(b, a) : reading(a, b))),
    settle = (fixed, waiting, rest) => {
      if (!waiting.length) return {};
      if (--left < 0) return null;
      const [c, ...more] = waiting;
      for (const p of places(c, fixed, [...rest, ...more], room, close)) {
        const next = rest.filter((q) => hit(p, q)),
          found = settle([...fixed, p], order([...more, ...next]), rest.filter((q) => !next.includes(q)));
        if (found) return { [c.id]: { x: p.x, y: p.y }, ...found };
        if (left < 0) return null;
      }
      return null;
    };
  const touched = others.filter((q) => hit(q, to));
  return settle([to], order(touched), others.filter((q) => !touched.includes(q))) || (close ? push(others, to, room) : null);
}

/* Where a dragged card goes and what makes room for it. from: its old place, null for a new card. want: the squares under the hand.
   over: the square of the pointer. Returns { to, moved }, or null when there is no room. */
export function drop(others, from, want, over, room) {
  const clamp = (n, a, b) => Math.max(a, Math.min(b, n)),
    inside = (r) => ({ ...r, x: clamp(r.x, room.x, room.x + room.w - r.w), y: clamp(r.y, room.y, room.y + room.h - r.h) }),
    free = (r) => !others.some((q) => hit(q, r));
  if (want.w > room.w || want.h > room.h) return null;
  const raw = inside(want),
    on = others.find((q) => hit(q, { ...over, w: 1, h: 1 }));
  if (!on) {
    if (free(raw)) return { to: raw, moved: {} };
    let best = null;
    for (let y = room.y; y <= room.y + room.h - raw.h; y++)
      for (let x = room.x; x <= room.x + room.w - raw.w; x++) {
        const far = Math.abs(x - raw.x) + Math.abs(y - raw.y);
        if (far <= 4 && (!best || far < best.far) && free(at(raw, x, y))) best = { far, r: at(raw, x, y) };
      }
    if (best) return { to: best.r, moved: {} };
    const moved = push(others, raw, room);
    return moved && { to: raw, moved };
  }
  const beside = from && on.y < from.y + from.h && from.y < on.y + on.h,
    on_ = from && (beside ? on.x > from.x : on.y > from.y),
    x = raw.w < on.w && !beside ? clamp(raw.x, on.x, on.x + on.w - raw.w) : on_ && beside ? on.x + on.w - raw.w : on.x,
    y = on_ && !beside ? on.y + on.h - raw.h : beside && raw.h > on.h ? from.y : on.y;
  for (const to of [inside(at(raw, x, y)), raw]) {
    const moved = push(others, to, room, !!on_);
    if (moved) return { to, moved };
  }
  return null;
}
