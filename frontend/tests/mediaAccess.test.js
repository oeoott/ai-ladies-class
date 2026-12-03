import assert from 'node:assert/strict'
import test from 'node:test'
import { consentRows, consentState, mediaAccess, mediaOffLine, mediaSummary } from '../src/mediaAccess.js'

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
  // 동의/철회 only for the guardian consent; camera, microphone and speech are 켬/끔.
  assert.deepEqual(rows.map(consentState), ['철회', '켬', '동의'])
  assert.equal(consentState({ scope: 'camera', accepted: false }), '끔')
  assert.equal(consentState({ scope: 'azure_speech', accepted: true }), '켬')
})

test('dashboard line names only what is off', () => {
  assert.equal(mediaOffLine(null), null)
  assert.equal(mediaOffLine({ cameraEligible: true, microphoneEligible: true }), null)
  assert.equal(mediaOffLine({ cameraEligible: true, microphoneEligible: false }), '마이크 동의가 꺼져 있어 일부 기록이 저장되지 않아요.')
  assert.equal(mediaOffLine({ cameraEligible: false, microphoneEligible: true }), '카메라 동의가 꺼져 있어 일부 기록이 저장되지 않아요.')
  assert.equal(mediaOffLine({ cameraEligible: false, microphoneEligible: false }), '카메라·마이크 동의가 꺼져 있어 일부 기록이 저장되지 않아요.')
})
