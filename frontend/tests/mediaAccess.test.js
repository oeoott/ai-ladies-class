import assert from 'node:assert/strict'
import test from 'node:test'
import { consentRows, mediaAccess, mediaSummary } from '../src/mediaAccess.js'

test('child screens keep camera and microphone unless consent is required and they are not allowed', () => {
  assert.deepEqual(mediaAccess(null, null), { camera: true, microphone: true }) // no account / not checked
  assert.deepEqual(mediaAccess({ required: false, accepted: false }, null), { camera: true, microphone: true }) // setting off
  assert.deepEqual(mediaAccess({ required: true, accepted: true }, null), { camera: false, microphone: false }) // not loaded yet
  assert.deepEqual(mediaAccess({ required: true, accepted: true }, { cameraEligible: true, microphoneEligible: false }),
    { camera: true, microphone: false })
})

test('settings tile line and consent records', () => {
  assert.equal(mediaSummary(null), null)
  assert.equal(mediaSummary({ cameraEligible: true, microphoneEligible: false }), '카메라 켜짐 · 마이크 꺼짐')
  const rows = consentRows(
    [{ accepted: true, acceptedAt: '2026-12-01T01:00:00Z' }, { accepted: false, withdrawnAt: '2026-12-03T01:00:00Z' }],
    [{ scope: 'microphone', accepted: true, recordedAt: '2026-12-02T01:00:00Z' }],
  )
  assert.deepEqual(rows.map((r) => [r.name, r.accepted]), [['개인정보 수집·이용', false], ['마이크', true], ['개인정보 수집·이용', true]])
})
