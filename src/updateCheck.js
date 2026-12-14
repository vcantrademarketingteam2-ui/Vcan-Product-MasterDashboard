// "Update dashboard" button logic (pure, tested in test/updateCheck.test.mjs).
// All data is bundled into the main script, and every publish gives that script a new
// name (/assets/index-<hash>.js), so a different name on the live site = a newer version.
const MAIN_SCRIPT = /\/assets\/index-[\w-]+\.js/

// html = the live index.html, ownUrl = the script this tab is running (import.meta.url)
export function compareLive(html, ownUrl) {
  const live = html.match(MAIN_SCRIPT)?.[0]
  if (!live) return 'unknown' // Wi-Fi login page, error page, dev server: never reload into it
  return ownUrl.includes(live) ? 'current' : 'new'
}

// Local ISO stamps sort as plain text; cut to minutes because Safari rejects 6-digit fractions.
export const newestStamp = (...stamps) => stamps.map(s => s.slice(0, 16)).sort().at(-1)
