// Lesson 3 layout on the tale picture: the numbers and the geometry behind TaleScene (ForestTale.jsx), in the
// picture's own pixels as shown on screen (1536x1024, mirrored: U from the left edge as seen, V from the top).
// Pure functions, so e2e tale-look and the unit tests check the same places.

// Every tale picture is 1536x1024 (taleBackgrounds.js).
export const PICTURE = [1536, 1024]

// The friend's height as a share of the screen height on the iPad (80% of its first size), and half its width as
// a share of its height (the friend picture's view box, 252 / 317).
export const FRIEND_SHARE = { landscape: 0.4134, portrait: 0.2398 }
export const FRIEND_HALF_WIDTH = 252 / 317 / 2
// The friend is never more than this many times its iPad share of the screen height (a phone held sideways shows
// a thin band of the picture very large): then the friend and the props are drawn smaller around its feet.
export const MOST_FRIEND = 1.2
// Room under every foot: the friend and every prop end at least this share of the screen height above its bottom
// (never stuck to the bottom edge). The picture is placed for it first (fitPosition); what still is too low moves
// up on its ground (TaleScene).
export const FOOT_ROOM = 0.08

// What must be on the screen, per tale and orientation: every place the friend and the props take in any scene
// (the ground they stand on, the post office's postbox place, the slide, the creek bank), [U0, V0, U1, V1].
export const REGION = {
  landscape: {
    joy: [365, 441, 849, 950],
    sad: [76, 584, 1175, 934],
    surprise: [87, 497, 797, 920],
    anger: [441, 528, 995, 955],
  },
  portrait: {
    joy: [920, 433, 1289, 780],
    sad: [806, 713, 1349, 902],
    surprise: [770, 599, 1334, 941],
    anger: [911, 557, 1443, 782],
  },
}

// The ground in each picture, where the friend and the standing props may put their feet: the sand or earth in
// front, not the water, the stepping stones, the far bank, the post office's stone base, the wall or the slide.
export const GROUND = {
  // 슬픔: the sand bank below the waterline.
  sad: [[0, 880], [300, 845], [650, 795], [1000, 780], [1536, 755], [1536, 1024], [0, 1024]],
  // 기쁨: the grass and the yard below the hills, but the post office's stone base and steps.
  joy: [[0, 625], [925, 605], [925, 665], [1490, 665], [1536, 655], [1536, 1024], [0, 1024]],
  // 놀람: the path in front of the curb stones under the wall.
  surprise: [[0, 715], [800, 725], [1536, 760], [1536, 1024], [0, 1024]],
  // 화남: the playground's earth below the hills, but the slide and its steps.
  anger: [[0, 630], [865, 640], [870, 695], [1010, 695], [1110, 665], [1460, 665], [1536, 705], [1536, 1024], [0, 1024]],
}

// Props that stand on the ground (their feet are checked); the others fly (letter, butterfly), sit on something
// (the lamp and the upper blocks on the tower, 구름이 on the slide) or are scenery.
export const STANDING = ['tale-postbox', 'tale-mat', 'block-base', 'tale-rocks', 'tale-flower', 'tale-leaf', 'tale-turn']

export function inPolygon([x, y], polygon) {
  let inside = false
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [xi, yi] = polygon[i], [xj, yj] = polygon[j]
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

// The object-position (0..1 each way) closest to the page's own (from the CSS) that keeps the region on the
// screen. frameAt(px, py) → { k, x, y }: where the picture is drawn for that object-position (screen X = x + U·k).
// A region taller or wider than the screen keeps its bottom (the ground) or its middle.
export function fitPosition(frameAt, [px, py], region, width, height) {
  const [u0, v0, u1, v1] = region
  // The picture's offset is linear in the object-position: the positions that put it in [low, high], and of
  // those the one nearest to start (the nearest end when none does).
  const solve = (along, low, high, start) => {
    const f0 = along(0), f1 = along(1)
    if (Math.abs(f1 - f0) < 1e-6) return start
    const a = (low - f0) / (f1 - f0), b = (high - f0) / (f1 - f0)
    const lo = Math.max(0, Math.min(a, b)), hi = Math.min(1, Math.max(a, b))
    if (lo <= hi) return Math.min(Math.max(start, lo), hi)
    return Math.max(a, b) < 0 ? 0 : 1
  }
  const { k } = frameAt(px, py)
  const x = (p) => frameAt(p, py).x, y = (p) => frameAt(px, p).y
  // On screen: x in [-u0·k, width - u1·k], y in [-v0·k, height - v1·k]. Too wide: its middle in the middle.
  // Too tall: its bottom (the ground) at the lowest place it may be (FOOT_ROOM above the screen's bottom).
  const middle = (width - (u0 + u1) * k) / 2, bottom = height * (1 - FOOT_ROOM) - v1 * k
  const nx = width >= (u1 - u0) * k ? solve(x, -u0 * k, width - u1 * k, px) : solve(x, middle, middle, px)
  const ny = height >= (v1 - v0) * k ? solve(y, -v0 * k, bottom, py) : solve(y, bottom, bottom, py)
  return [nx, ny]
}

// The nearest place for a box (screen px; feet: where it stands, carried along) where ok(box) holds: tried
// on rings of growing distance, sideways and up or down. Returns [dx, dy] or null.
export function nearestPlace(box, ok, step = 6, most = 600) {
  if (ok(box)) return [0, 0]
  const moved = (dx, dy) => ({ ...box, left: box.left + dx, right: box.right + dx, top: box.top + dy, bottom: box.bottom + dy, feet: box.feet + dy })
  for (let r = step; r <= most; r += step) {
    let best = null
    for (let a = 0; a < 360; a += 10) {
      const dx = Math.round(r * Math.cos((a * Math.PI) / 180)), dy = Math.round(r * Math.sin((a * Math.PI) / 180))
      if (ok(moved(dx, dy)) && (!best || Math.abs(dy) < Math.abs(best[1]))) best = [dx, dy]
    }
    if (best) return best
  }
  return null
}

// A prop the card would cover moves sideways, on its own ground line, to the nearest side of the card where
// ok(moved box) holds (on the screen, on the ground, not on the friend). The shift in px, 0 when no side fits.
export function dodge(prop, card, ok) {
  const covers = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom
  if (!covers(prop, card)) return 0
  const gap = 8
  const options = [card.left - gap - prop.right, card.right + gap - prop.left].sort((a, b) => Math.abs(a) - Math.abs(b))
  for (const dx of options) {
    if (ok({ ...prop, left: prop.left + dx, right: prop.right + dx })) return dx
  }
  return 0
}

// The drawn (non-transparent) part of each picture, as fractions of its box [x0, y0, x1, y1] (measured from the
// files; the friends from their pictures in the friend's box). Overlaps and the screen edge are judged on these.
export const VISIBLE = {
  'tale-postbox': [0.019, 0.022, 0.966, 0.978],
  'tale-plane': [0.029, 0.035, 0.976, 0.957],
  'block-base': [0.024, 0.065, 0.976, 0.935],
  'block-middle': [0.043, 0.089, 0.962, 0.911],
  'block-cap': [0.038, 0.109, 0.957, 0.907],
  'tale-beacon': [0.038, 0.024, 0.933, 0.964],
  'tale-mat': [0.024, 0.046, 1, 0.962],
  'tale-leaf': [0.029, 0.035, 0.962, 0.965],
  'tale-butterfly': [0.024, 0.043, 0.966, 0.932],
  'tale-flower': [0.043, 0.031, 0.952, 0.979],
  'tale-rocks': [0.034, 0.043, 0.957, 0.95],
  'tale-cloud-friend': [0, 0.046, 0.988, 0.974],
  'tale-turn': [0.024, 0.024, 0.971, 0.99],
  lion: [0.003, 0.02, 0.985, 0.973],
  rabbit: [0.114, 0, 0.88, 0.974],
  bear: [0.018, 0.016, 0.974, 0.977],
}

// The screen box of a picture's drawn part: its element box (left, top, width, height), the drawn fractions and
// its turn (cos, sin of a rotation about the box's middle, as CSS turns props).
export function drawnBox({ left, top, width, height }, [x0, y0, x1, y1] = [0, 0, 1, 1], cos = 1, sin = 0) {
  const cx = left + width / 2, cy = top + height / 2
  const corners = [[x0, y0], [x1, y0], [x0, y1], [x1, y1]].map(([fx, fy]) => {
    const dx = left + fx * width - cx, dy = top + fy * height - cy
    return [cx + dx * cos - dy * sin, cy + dx * sin + dy * cos]
  })
  const xs = corners.map((c) => c[0]), ys = corners.map((c) => c[1])
  return { left: Math.min(...xs), right: Math.max(...xs), top: Math.min(...ys), bottom: Math.max(...ys) }
}
