import test from 'node:test'
import assert from 'node:assert/strict'
import { compareLive, newestStamp } from '../src/updateCheck.js'

const page = (hash) => `<script type="module" crossorigin src="/assets/index-${hash}.js"></script><link rel="stylesheet" href="/assets/index-Cr4mhv5n.css">`
const own = 'https://example.test/assets/index-BKEC-g1_.js'

test('same script on the live site = current', () => assert.equal(compareLive(page('BKEC-g1_'), own), 'current'))
test('different script = new', () => assert.equal(compareLive(page('Zz9_new-'), own), 'new'))
test('a page that is not the dashboard never triggers a reload', () => {
  assert.equal(compareLive('<h1>Wi-Fi login</h1>', own), 'unknown')
  assert.equal(compareLive('', own), 'unknown')
  assert.equal(compareLive('<script type="module" src="/src/main.jsx"></script>', 'http://localhost:5173/src/App.jsx'), 'unknown')
})
test('newestStamp picks the later data file and drops seconds (Safari cannot parse 6-digit fractions)', () => {
  assert.equal(newestStamp('2026-12-04T16:57', '2026-12-11T13:05:01.189182'), '2026-12-11T13:05')
  assert.equal(newestStamp('2027-01-02T09:01', '2026-12-31T13:05:01.189182'), '2027-01-02T09:01')
})
