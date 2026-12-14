// Packshot export: one image (product popup) or a batch (Products page "Select").
// Browser-only except crc32/makeZip, which are pure and unit-tested (test/packshotExport.test.mjs).
import { knockOutWhite } from './cutout.js'

// iPad Safari caps a canvas at ~16.7M pixels and total canvas memory at a few hundred MB,
// and keeps canvas memory until GC. 8000px originals needed ~1 GB per PNG and crashed the tab
// on the third save. Everything is worked at <= MAX_EXPORT and each canvas is zeroed after use.
export const MAX_EXPORT = 3000
const MIME = { jpg: 'image/jpeg', png: 'image/png', webp: 'image/webp' }

const loadImg = src => new Promise((ok, bad) => {
  const i = new Image(); i.crossOrigin = 'anonymous'
  i.onload = () => ok(i); i.onerror = () => bad(new Error(`no image: ${src}`)); i.src = src
})
const canvasOf = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c }
const free = c => { if (c) { c.width = 0; c.height = 0 } }  // releases the backing store now (iOS)

// Render `src` as fmt ('png' transparent | 'jpg' | 'webp') fitted (contain, centred) into w x h.
// No w/h = original size (capped); one side only = square.
export async function exportPackshot(src, fmt, w = null, h = null) {
  const img = await loadImg(src)
  const k = Math.min(1, MAX_EXPORT / Math.max(img.width, img.height))
  const iw = Math.round(img.width * k), ih = Math.round(img.height * k)
  let boxW = w || h || iw, boxH = h || w || ih
  const kb = Math.min(1, MAX_EXPORT / Math.max(boxW, boxH))
  boxW = Math.round(boxW * kb); boxH = Math.round(boxH * kb)

  let nat = null, out = null
  try {
    nat = canvasOf(iw, ih)
    const nctx = nat.getContext('2d')
    nctx.drawImage(img, 0, 0, iw, ih)
    if (fmt === 'png') {
      // Cut-out at image size, never on the padded target, so padding stays transparent too.
      try {
        const id = nctx.getImageData(0, 0, iw, ih)
        if (knockOutWhite(id.data, iw, ih)) nctx.putImageData(id, 0, 0)
      } catch { /* getImageData failed: export without cut-out */ }
    }
    const scale = Math.min(boxW / iw, boxH / ih)
    const dw = iw * scale, dh = ih * scale
    out = canvasOf(boxW, boxH)
    const ctx = out.getContext('2d')
    if (fmt === 'jpg') { ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, boxW, boxH) }
    ctx.drawImage(nat, (boxW - dw) / 2, (boxH - dh) / 2, dw, dh)
    const blob = await new Promise(r => out.toBlob(r, MIME[fmt], fmt === 'jpg' ? 0.92 : undefined))
    if (!blob) throw new Error('encode failed')
    return blob
  } finally {
    free(nat); free(out); img.src = ''
  }
}

export function downloadBlob(blob, name) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a'); a.href = url; a.download = name
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 30000)  // revoking at once breaks the download on iOS
}

// Phones/tablets: the share sheet ("Save N Images" puts them in Photos). Needs a fresh tap.
export const canShareFiles = files => !!navigator.canShare && navigator.canShare({ files })

// ── Minimal ZIP (stored, no compression: PNG/JPG/WebP are already compressed) ──
const CRC = (() => {
  const t = new Uint32Array(256)
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0 }
  return t
})()
export function crc32(bytes) {
  let c = 0xFFFFFFFF
  for (let i = 0; i < bytes.length; i++) c = CRC[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8)
  return (c ^ 0xFFFFFFFF) >>> 0
}

// files: [{ name, data: Uint8Array }] -> Uint8Array of a .zip
export function makeZip(files) {
  const enc = new TextEncoder()
  const parts = [], central = []
  let offset = 0
  for (const f of files) {
    const name = enc.encode(f.name), crc = crc32(f.data), size = f.data.length
    const local = new DataView(new ArrayBuffer(30))
    local.setUint32(0, 0x04034b50, true); local.setUint16(4, 20, true); local.setUint16(12, 0x21, true) // date 1980-01-01
    local.setUint32(14, crc, true); local.setUint32(18, size, true); local.setUint32(22, size, true)
    local.setUint16(26, name.length, true)
    const cen = new DataView(new ArrayBuffer(46))
    cen.setUint32(0, 0x02014b50, true); cen.setUint16(4, 20, true); cen.setUint16(6, 20, true); cen.setUint16(14, 0x21, true)
    cen.setUint32(16, crc, true); cen.setUint32(20, size, true); cen.setUint32(24, size, true)
    cen.setUint16(28, name.length, true); cen.setUint32(42, offset, true)
    parts.push(new Uint8Array(local.buffer), name, f.data)
    central.push(new Uint8Array(cen.buffer), name)
    offset += 30 + name.length + size
  }
  const cenSize = central.reduce((s, p) => s + p.length, 0)
  const end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true)
  end.setUint32(12, cenSize, true); end.setUint32(16, offset, true)
  const all = [...parts, ...central, new Uint8Array(end.buffer)]
  const out = new Uint8Array(all.reduce((s, p) => s + p.length, 0))
  let o = 0
  for (const p of all) { out.set(p, o); o += p.length }
  return out
}
