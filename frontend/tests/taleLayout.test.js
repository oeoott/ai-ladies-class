import assert from 'node:assert/strict'
import test from 'node:test'
import { FOOT_ROOM, GROUND, PICTURE, REGION, dodge, drawnBox, fitPosition, inPolygon, nearestPlace } from '../src/taleLayout.js'

// object-fit: cover of the 1536x1024 picture, mirrored as the tales show it (no zoom): where its top-left
// corner as shown is drawn for an object-position.
function cover(width, height) {
  const [nw, nh] = PICTURE
  const k = Math.max(width / nw, height / nh)
  return (px, py) => ({ k, x: width - (width - nw * k) * px - nw * k, y: (height - nh * k) * py })
}

test('the ground: the sand, not the water or the stepping stones (슬픔)', () => {
  assert.equal(inPolygon([300, 1000], GROUND.sad), true) // sand in front
  assert.equal(inPolygon([700, 700], GROUND.sad), false) // the stepping stones in the water
  assert.equal(inPolygon([1200, 600], GROUND.sad), false) // the far bank
  assert.equal(inPolygon([1000, 680], GROUND.anger), false) // the slide
  assert.equal(inPolygon([300, 900], GROUND.anger), true)
})

test('an iPad keeps the page\'s own object-position: its region is already on the screen', () => {
  for (const [orientation, [w, h]] of [['landscape', [1180, 820]], ['portrait', [820, 1180]]]) {
    for (const region of [REGION[orientation].sad, REGION[orientation].surprise]) { // the tales without a zoom
      const start = orientation === 'landscape' ? [0.5, 0.5] : [0.18, 0.5]
      assert.deepEqual(fitPosition(cover(w, h), start, region, w, h), start)
    }
  }
})

test('a wide, low screen moves the picture up just enough to show the ground (the bottom of the region)', () => {
  const [w, h] = [932, 430]
  const region = REGION.landscape.sad
  const [px, py] = fitPosition(cover(w, h), [0.5, 0.5], region, w, h)
  assert.equal(px, 0.5)
  const { k, y } = cover(w, h)(px, py)
  assert.ok(y + region[3] * k <= h + 1e-6, 'the ground is on the screen')
  assert.ok(y + region[1] * k >= -1e-6, 'and so is the top of the region')
  assert.ok(py > 0.5)
})

test('a region taller than the screen keeps its bottom (the ground) on the screen', () => {
  const [w, h] = [1600, 300]
  const region = [100, 200, 900, 1000]
  const [, py] = fitPosition(cover(w, h), [0.5, 0.5], region, w, h)
  const { k, y } = cover(w, h)(0.5, py)
  assert.ok(Math.abs(y + region[3] * k - h * (1 - FOOT_ROOM)) < 1 || py === 1)
})

test('nearestPlace: stays when it fits, otherwise the nearest place that does', () => {
  const box = { left: 0, right: 10, top: 0, bottom: 10, feet: 10 }
  assert.deepEqual(nearestPlace(box, () => true), [0, 0])
  const [dx, dy] = nearestPlace(box, (b) => b.left >= 30)
  assert.ok(dx >= 30 && dx < 40 && Math.abs(dy) < 20)
  assert.equal(nearestPlace(box, () => false, 6, 30), null)
})

test('dodge: sideways to the nearer free side of the card, 0 when it is not covered or no side fits', () => {
  const card = { left: 100, right: 200, top: 0, bottom: 100 }
  assert.equal(dodge({ left: 0, right: 50, top: 0, bottom: 50 }, card, () => true), 0)
  assert.equal(dodge({ left: 80, right: 120, top: 0, bottom: 50 }, card, () => true), -28)
  assert.equal(dodge({ left: 180, right: 220, top: 0, bottom: 50 }, card, () => true), 28)
  assert.equal(dodge({ left: 80, right: 120, top: 0, bottom: 50 }, card, () => false), 0)
})

test('drawnBox: the drawn part of a box, turned about its middle', () => {
  assert.deepEqual(drawnBox({ left: 0, top: 0, width: 100, height: 50 }, [0.1, 0.2, 0.9, 0.8]),
    { left: 10, right: 90, top: 10, bottom: 40 })
  const turned = drawnBox({ left: 0, top: 0, width: 100, height: 50 }, undefined, Math.cos(Math.PI / 2), Math.sin(Math.PI / 2))
  assert.ok(Math.abs(turned.left - 25) < 1e-6 && Math.abs(turned.right - 75) < 1e-6)
  assert.ok(Math.abs(turned.top + 25) < 1e-6 && Math.abs(turned.bottom - 75) < 1e-6)
})
