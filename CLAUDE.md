# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Git and the actual source files are the truth for current state. If a note disagrees with them, trust them.

## Working rules (IMPORTANT)

These apply to **every** change, not just large ones:

1. **Bump the version on every change.** Update the version string in both [src/App.jsx](src/App.jsx) (the header badge, search `v2.`) and [package.json](package.json) so they always match. Patch bump for fixes/tweaks, minor bump for new features. Never ship a change without moving the version.
2. **Back up before editing, every time.** Copy the files you are about to change into `backups/<YYYYMMDD_HHmmss>/` first, so any change can be reverted if it breaks. `backups/` is git-ignored and stays local. Do this even for small edits.
3. **Ask before acting when in doubt.** If a request is ambiguous — unclear formula, layout choice, which data source, or any decision that would be costly to redo — ask the user a focused question *before* writing code, rather than guessing. Investigating the actual files/data first (to ask a well-informed question) is fine; guessing the intent is not.
4. **Regenerate data after parser/source changes.** When you change [convert_promo.py](convert_promo.py) or [convert_to_data.py](convert_to_data.py), or the user says the source xlsx changed, re-run the relevant script so the generated [src/promo_data.js](src/promo_data.js) / [src/data.js](src/data.js) reflect it, then commit the regenerated files together with the code change. Don't ship a parser change without regenerating.

Documentation-only changes (this file, `docs/`) need no version bump, source backup or build.

## Git, deploy and safety

- Claude works directly in this repo. The old Hermes / Crew / GPT workflow is retired (2026-10-07); no authorization record or brief is needed.
- **Ask the user before every commit, merge or push.** Pushing to `main` deploys the live site, so say so when asking. The one exception is the scheduled `update_dashboard.bat`, which commits and pushes data files by itself.
- Ask before changing Cloudflare config, KV, secrets, or deleting the user's files.
- **The GitHub repo is public.** Before each commit, check the staged diff for tokens, PINs, `.env` values and other secrets.
- Never leave half-finished app work committed on local `main`: the scheduled update would push it live.

## Commands

```bash
npm run dev       # start dev server (Vite HMR)
npm run build     # production build → dist/
npm run preview   # preview production build locally
npm run lint      # ESLint
```

Deploy: push to `main` **auto-builds on Cloudflare Pages/Workers** (`wrangler.jsonc` serves `dist/` as a single-page app) — this is the only deploy target now, Netlify is no longer used. `update_dashboard.bat` runs the full pipeline (xlsx → data → packshots → webp → commit/push).

Tests: `node --test test/*.mjs` (Node built-in runner; covers the pure modules `promoPlan`, `promoAlerts`, `cutout`, `packshotExport`, `updateCheck` and the cron worker). There is no UI/browser test suite.

## Architecture

This is a **mostly single-file React app** — shell, state, memos and the Analytics tab live in [src/App.jsx](src/App.jsx); the Products page is [src/ProductsPage.jsx](src/ProductsPage.jsx) + [src/ProductsPage.css](src/ProductsPage.css) and the Promotion Plan is [src/PromoSection.jsx](src/PromoSection.jsx). Filter state and memos stay in `App` and are passed down as props (shared components such as `RetailerLogo`/`RetailerDot`/`BrandPlaque`/`PackshotImg` go down as props too, so there is no circular import). `RETAILERS` and the cover-fit logo set live in [src/storeConstants.js](src/storeConstants.js). There is no router and no external state library.

### Data flow

Product data is generated from the highest-year `Product Master <year>.xlsx` on the Y: drive (`latest_master()`; a copied 2027 file takes over by itself) by [convert_to_data.py](convert_to_data.py), which writes [src/data.js](src/data.js) (products + `GENERATED_AT` build timestamp) and [src/retailer_data.js](src/retailer_data.js) (per-retailer cost/GP). The app imports these directly — there is no live Google Sheets fetch. There is no manual import (Import CSV was removed in v4.5.0). Windows Task Scheduler runs `update_dashboard.bat` on the user's PC every 2 hours, 9:00-17:00; the header's **Update dashboard** button only reloads the page when the live site has a newer version ([src/updateCheck.js](src/updateCheck.js)), it never reads Excel.

`parse_master` in the Python script is the only parser. A vendor name (`Vcan`/`Moola`) can share a row with that section's first product — do **not** skip such rows or the product is dropped and following rows inherit the wrong brand. It handles three row layout variants from the spreadsheet format:
- **Layout A** — normal row: `col0=vendor`, `col1=brand`, `col2=barcode`
- **Layout B** — shifted row (e.g. Dove Men): `col0=brand-part`, `col1=barcode`
- **Layout C** — continuation row: `col0` and `col1` empty, brand inherited from previous row

Parsed products have this shape: `{ company, brand, barcode, product, packSize, rsp, status, retailers }` where `retailers` is a map of retailer name → status string.

### Key constants

- `RETAILERS` — ordered list of 14 retailers (Tops, Villa, The Mall, Lotus, …). Retailer columns in the table follow this exact order.
- Vendors: `'Vcan'` (yellow `#f0c040`) and `'Moola'` (red `#f25757`)
- Product status strings are Thai: `'ขาย'` = active, `'รอขาย'` = pending, `'ยกเลิกขาย'` = discontinued
- Retailer dot value `'A'` = active (green); `'รอขาย'` or `'On Process'` = pending (yellow); `'ยกเลิกขาย'` = discontinued (red); empty = not listed

### Theme system

The `t` object (computed from `dark` state) provides all colors used in inline styles throughout the component. All styling uses inline styles — there are no CSS class utilities in use (Tailwind config files exist in the repo but Tailwind is not installed).

Since v2.19.0 light mode is a **warm porcelain** palette (bg `#f4efe9`, bronze accent `#a5784a`) with soft green/coral aurora radial-gradients on the app root; dark mode palette is unchanged. A shared `glassPanel` style object (defined next to `t` in App.jsx) provides the frosted-glass card treatment — spread it into card containers instead of hand-rolling `backdrop-filter` styles. `t` values stay **solid hexes** on purpose: sticky headers/rails need opaque backgrounds to mask scrolling content; translucency is applied per-component only where safe.

### What's new popup

Announced releases get a short visual popup ([WhatsNew.jsx](src/WhatsNew.jsx), notes in [releaseNotes.js](src/releaseNotes.js)). To announce a release, add a new entry **first** in `RELEASES`: one slide per change (3–5), each a real desktop screenshot cropped to 1128x705 WebP in `public/whatsnew/<v>/` (no mouse cursor in the shot), a `ring` `[left, top, width, height]` in % of the image around the changed spot, and `th`/`en` `[title, one line]` in team-facing words, no code names; Claude drafts, the user approves the wording. Small fixes and daily data updates get no entry, so the popup does not reappear. Keep the `v` key short (`4.1`), it is what each browser remembers.

### Tabs

- **Products** (v4.0.0 one-stop page, Packshot merged in) — [ProductsPage.jsx](src/ProductsPage.jsx). Desktop: a height-bounded two-column shell (`boundedShell` in App: root `height: calc(100vh / 1.05)`, `<main>` padding cancelled, window does not scroll) with a **456px filter panel** on the left (Status 2x2 card using `stats`/`toggleStatus`/`effStatusFor`; Customer tiles three across with one fixed 124x50 logo box, Central/Boots cover-fit via `COVER_FIT_RETAILERS`; Brand card with the All/Vcan/Moola switch and one bordered box per category with fixed-size white plates via `BrandPlaque fixed`) and the **results column** (search + always-present Clear all, summary row with removable chips + native Sort select + Cards/Table switch). Cards = packshot, brand, name, RSP + status pill, "Sold at" store logos + plain words ("1 pending · 3 discontinued"); Table = Product/Pack/RSP/Status + one dot column per *picked* customer + Sold at. Tile counts come from two App memos: `retailerTileCounts` (status judged at that store) and `brandTileCounts` (honours status + customer, ignores the brand filter). Sort state is still `sortCol`/`sortDir` (Sort select + table-header click); Clear all does NOT reset it. Styling is the exception to "all inline": `ProductsPage.css` uses CSS variables set from `t` (`tokens()`), because tile hover/picked states need classes. Picked = soft accent tint + outline (`.pp-on`), never a solid fill; tiles never resize. No coloured multi-bar coverage strip, no "Missing photo" filter, no emoji.
- **Analytics** — portfolio KPIs, brand distribution dot-matrix, distribution gaps, retailer scorecard (driven by the `intel` memo; factual, no auto-recommendations)
- **Packshot** — no longer a tab (merged into Products in v4.0.0; its `ps*` state is gone). Cards open `ProductPopup`, always with `variant="packshot"` (photo-forward on desktop with Info / Promos tabs; phone keeps the bottom-sheet layout). Transparent PNG export is in `downloadAs` + [src/cutout.js](src/cutout.js). Images live in `public/packshots/<barcode>_<front|back>.webp`; `.jpg/.png` originals are git-ignored, only `.webp` is committed/deployed
- **Promotion Plan** — live as of v2.13.0; implemented in [src/PromoSection.jsx](src/PromoSection.jsx) (extracted component, not inlined in App.jsx). Reads from [src/promo_data.js](src/promo_data.js). See PromoSection section below.

### PromoSection (Promotion Plan tab)

Implemented in [src/PromoSection.jsx](src/PromoSection.jsx) + [src/PromoSection.css](src/PromoSection.css). App.jsx renders it as:
```jsx
<PromoSection rawData={rawData} retailerData={retailerData} t={t} dark={dark}
              isMobile={isMobile} onSelect={setSelectedProduct} RetailerLogo={RetailerLogo} />
```

**Data source:** `promo_data.js` exports `default` (promo items array), `PROMO_META` (per-retailer period list), `PROMO_ACTIVITY` (activity type definitions), `PROMO_RETAILERS` (ordered retailer list).

**Activity color overrides (in PromoSection, NOT in promo_data.js) — v2.19.0 neon palette:**
- `field` → `#f97316` (orange)
- `media` → `#22d3ee` (neon cyan)
- `looks` → `#f061ff` (neon fuchsia)
- `clearance` → `#f43f5e` (neon coral, `CLEAR_COLOR` constant) — moved off cyan so media owns it
- **No-activity promos** used an ice-silver pill via `getBarStyle()`; that helper went with Spotlight in v4.0.8. The old gold-gradient price pill must NOT come back
- `GOLD_A`/`GOLD_B` are now **bronze** (`#d4a86a`/`#9c6b35`) and are chrome-accent only (selection states, NOW markers, Calc button) — never price pills
- **Light-mode contrast:** the `neon(c)` helper (uses module map `NEON_DEEP`) maps each neon hue to a deeper variant in light mode — route ALL activity-color rendering through it, never use `ACT[a].color` raw
- **Hover/active glow:** `.ps-glow` / `.ps-glow-on` CSS classes + inline `'--g'` custom property = the neon hover/selected system for buttons & filter pills; use these instead of hand-rolled hover handlers
- Icons are inline SVG components (`IcoCalc`, module scope; `IcoTimeline`/`IcoGrid` were removed with the Plan/Spotlight switch in v4.0.8) — don't reintroduce emoji glyphs

**RetailerLogo:** passed as a prop from App.jsx (`RetailerLogo` component). Customer selector pills use logo images, not plain text. Do not replace with text.

**Plan view (v3.15.0, replaces Grid + Calendar Pulse):** store table with a **Year · Quarter · Month · Period** selector. Period columns come from `buildPlan()` in [src/promoPlan.js](src/promoPlan.js) (pure, unit-tested); the selected scope drives a **Period dropdown** (native select under a fixed-width label, v3.16.0 — never reflow the selector, never rely on sideways scrolling in it) and the table below it. Rows are brand-grouped (collapsible; SKUs with no promo in view are always hidden); a cell click opens the detail panel (desktop aside, mobile portalled bottom sheet). NOW is shown in bronze only. There is NO pixel measurement and no proportional time axis any more — the v3.11.0 Calendar Pulse (`PulseTrackBg`/`pulseRange`/`pulseWeeks`/`pulseBarPos`, the 3m/6m/Full window selector, `barTip` overlay, `Calendar()`) and every `.ps-cal-*`/`.ps-sched-*`/`.ps-pulse-*`/`.ps-chip`/`.ps-bar`/`.ps-tl-*`/`.ps-tip` CSS rule were deleted in v3.15.0 — do not reintroduce them.

**Product view (v3.15.0):** reached by a search suggestion (Enter picks the first), the product name in a Plan row, or the detail panel's "See across all stores" button (barcode identity; `productIndex` memo spans every retailer) — one product across every store, with a per-store row; a row click returns to that store's Plan view with the cell selected (`openStorePlan`).

**Spotlight was removed in v4.0.8** (unused: the Plan view's NOW column already answers "what's live now", and it picked only one current period, so overlapping periods like TWD Bro + month or The Mall M Price + month were miscounted). No Plan/Spotlight switch, no `mode` state; Product view returns via its own "Back to <store>" button. Do not bring it back.

**`src/promoPlan.js`:** `parseDR`/`inferPeriodDate` date parsing (end-date year, spaced dash, 62-day guard), `buildPlan`, quarter/month pick helpers (`colsForPick`, `defaultPick` — opens on the current quarter) and `productRows` (Product view); tested in `test/promoPlan.test.mjs` (run `node --test test/*.mjs`).

**PIN gate:** `DEPT_PINS` maps env var pins → department name. Unlocked state shows GP% in cells and compensate values. `VITE_PIN_SALES` / `VITE_PIN_DATA` env vars (defaults hardcoded as fallback).


### Mobile UI rules (IMPORTANT)

The app supports mobile (`isMobile` = `window.innerWidth < 768`). **Every UI change must be checked against both desktop and mobile.** Key differences:

- **Products page (phone)** — no filter panel and no table: under the search box a row of four equal status buttons with counts, then **Brand** / **Customer** buttons (each shows its picked count) that open portalled bottom sheets (`Sheet` in ProductsPage.jsx, `createPortal` to `document.body` — a `backdrop-filter` ancestor captures `position: fixed`; the portal loses inherited colour/font/zoom so they are set explicitly and the CSS variables are re-applied) with the same tiles as the desktop cards plus a Done button, then Clear all, the Sort select and two-column cards (`repeat(2, minmax(0, 1fr))`). Normal window scrolling, no `dvh`/zoom maths for the page.
- **Navigation** — desktop: fixed 104px icon rail (78px before v4.1.1) (logo, Products / Analytics / Promo, credit). Phone: fixed 56px bottom tab bar (`left:0; right:0; bottom:0`, never `100vw` — the root `zoom: 1.05` would overflow; z-index 100, between the header's 50 and ProductPopup's 2000); `<main>` gets bottom padding 76 on phone. No hamburger, no drawer, no `sidebarOpen`/`mobileNavOpen`. PromoSection's Calc modal is portalled to `document.body` (the `.vc-fade` page wrapper keeps a stacking context, so un-portalled it painted under the tab bar).
- **Popup** — mobile variant slides up from bottom (`alignItems: flex-end`, `borderRadius: 16px 16px 0 0`, `maxHeight: 95dvh`). Packshot hero layout (`isPackshotView`) is desktop-only (`variant === 'packshot' && !isMobile`).
- **Scrollable tables** (Analytics matrix, Retailer Scorecard, Popup pricing) — always wrapped in `overflowX: 'auto'` with `WebkitOverflowScrolling: 'touch'` and a `minWidth` so they scroll horizontally on small screens.
- **Touch targets** — interactive elements on mobile should be at least 40px tall. Use `isMobile ? '...mobile...' : '...desktop...'` inline for padding/size adjustments.

## Version history (recent)

| Version | What changed |
|---------|-------------|
| v4.5.2 | Lotus promo columns are found by header title (`titles` in `CONFIG['Lotus']`, `cols_from_titles`), not position: the 2027 file added a column and renamed `Barcode` to `UPC`, so the whole 2027 plan was rejected. A missing title still rejects the sheet. Other stores keep fixed `cols`. |
| v4.5.1 | Alert dates for periods that cross New Year: `parse_start_date` reads `23/12-5/01/27` as starting 23 Dec **2026** (the single written year belongs to the end date). Tops 2701/02 had been scheduled for Dec 2027, so its LINE reminders were missed. |
| v4.5.0 | **Update dashboard button** replaces Import CSV (`parseCSV`, `parseCSVToRows`, `handleImportCSV`, `dataSource` deleted). Click: fetch `/` uncached, compare its `/assets/index-<hash>.js` with the running script (`compareLive` in [updateCheck.js](src/updateCheck.js), tested in `test/updateCheck.test.mjs`); newer = `location.reload()`, same = "Already up to date", anything else (offline, Wi-Fi login page, dev server) = "Couldn't check", never a reload. Messages show in a bubble below; the button never resizes; phone = 40px icon button. The header date is now the **data** date (newer of the two `GENERATED_AT`, cut to minutes because Safari rejects 6-digit fractions), not the build time. Keep `__BUILD_TIME__` in its tooltip: it makes every publish change the script name, photo-only ones included. Below 1200px (`narrow`) version + date sit on a second line under the title. Pipeline: the one scheduled task repeats every 2 hours 9:00-17:00; the bat keeps `logs/line_state.txt` so LINE gets "no changes" once a day, then only updates, the **first** failure (log kept as `logs/last_failed.log`) and the first good run after it; the state is written only when LINE accepted the message, so a message lost to a dead connection is sent by the next run. Also fixed before release: v4.4 batch save named every file `_front.<ext>`, now `<barcode>_front.<ext>`. |
| v4.4.0 | **iPad + batch packshot save.** Crash on iPad after ~3 PNG saves = Safari canvas memory: 8000² originals needed ~1 GB per transparent PNG. Fix: export moved to [src/packshotExport.js](src/packshotExport.js) (`exportPackshot` caps work at `MAX_EXPORT` 3000px and zeroes canvases after use, `downloadBlob` revokes late, stored-ZIP `makeZip`/`crc32`, tested in `test/packshotExport.test.mjs`); [convert_to_webp.py](convert_to_webp.py) `MAX_SIDE = 3000` (79 oversized webps rebuilt). `knockOutWhite` threshold 250 → 236 (compression specks/halos; 228 ate white caps) + soft alpha on the product edge. **Select mode** on Products (Select button in summary row → tick cards / "Select all shown" → portalled save bar, PNG/JPG/WebP, front only): touch devices get a second "Save N images" tap that opens the share sheet (`navigator.share` needs fresh user activation), mouse devices get one ZIP. PIN boxes auto-focus only on `(pointer: fine)` (`FINE_POINTER`), so iPad/phone no longer pop the keyboard. Tablet (768–1199px, App `narrow` state, `isTablet` prop): Products uses the phone layout (status row, Brand/Customer sheets, max 760px sheet) with an auto-fill 180px card grid; no bounded shell. |
| v4.3.0 | Products summary row: picked filters are **logo chips** with × (store logo via `RetailerLogo`, brand via `BrandPlaque fixed 52x22`, status = dot + word; full name in the tooltip/aria-label). A sub-brand that shares its parent's logo adds the differing words (`Vnew` + "Pouch 700ML"); a brand split across categories adds the category (`L'Arbre Vert` + "Homecare"). More than 5 chips collapse into "+N more" / "Show less" (`CHIP_CAP`) so Sort and Cards/Table stay on one row. Phone chips are 40px tall. Answers "which filters are on" without freezing the left panel. |
| v4.2.2 | What's new entry `4.2` (one slide, `public/whatsnew/4.2/konvy.webp`, ring on the Konvy customer tile) announcing Konvy; TH wording by the user. Shipped ahead of the held v4.3/v4.4 work. |
| v4.2.1 | **Konvy** retailer added (15th store, after Golden Place): `RETAILERS` in [storeConstants.js](src/storeConstants.js) and [convert_to_data.py](convert_to_data.py), `SHEET_MAP['Konvy']`, logo `public/retailers/Konvy.png` (trimmed, solid white tile, no plate), glow `#ff2267`. MASTER store columns are now read **by header name** (`col_of` in `parse_master`) instead of position, so a store with a sheet but no MASTER column stays blank instead of reading Remark; verified identical output for the other 14 stores. Product master file picked by year: `latest_master()` reads the highest `Product Master <year>.xlsx` (skips `~$` lock files, self-check `_selftest_latest_master`); bat preflight checks `Product Master 20??.xlsx`. Released ahead of the held v4.3/v4.4 work (built in a separate worktree from origin/main). No What's new entry. |
| v4.2.0 | **Promo plans read every year folder** ([convert_promo.py](convert_promo.py)): `BASE_DIR` (2026 only) replaced by `PROMO_ROOT` + `FIRST_YEAR` + `year_files()` — each store reads `FIRST_YEAR` and every later folder up to next year that holds its file (year swapped in the name, double spaces collapsed for Boots). A missing later-year file is normal; one that fails to parse prints FAIL and goes to `logs/promo_warnings.txt`. Merge rules: `pin_year()` gives every period an explicit year (Homepro bare months get `1/MM-dd/MM/YY`, The Mall `7 Jan - 4 Feb` gets the end year, Tops `03/02-16-02/27` dash typo, Foodland `1-31/10/202` truncated year, The Mall 2027 `25 Nov - 5 Jan27` end year one short); in a later-year file, columns whose END year is before that year are dropped (planners copy last year's sheet: Tops 2027 pet sheet, TWD Apr–Dec); a name reused by another year with a different end date gets the year appended (`Jan 2027`, `Bro.1 2027`); same name + same end = same period. 2027 added for Tops, Boots, Foodland, Homepro, Lotus, TWD, The Mall; every 2026 period range unchanged (diffed). Self-check `_selftest_pin_year` runs with `_selftest_parse_start_date`. |
| v4.1.2 | Sundae Mini Very Vanilla (9358131001832) packshot front/back were swapped in `public/packshots/` (front showed the back label); file contents swapped, names kept (`.jpg` + `.webp`). Y: holds only a group shot (`9358131001832 front.jpg`, May 2026, big + mini can) that is older than the local file, so the daily copy leaves it alone; if it is re-saved there, the pipeline will copy the group shot over the mini front. No What's new entry. |
| v4.1.1 | Desktop nav rail widened 78 → 104px: nav buttons 66 → 88px, icons 20 → 24px, labels 10.5 → 12.5px, logo 58 → 64px, credit 9.5 → 10.5px. `NAV_ITEMS` now holds the icon component (`Icon`) so the rail (24px) and the phone tab bar (20px, unchanged) size it separately. No What's new entry (small tweak). |
| v4.1.0 | **What's new popup** ([WhatsNew.jsx](src/WhatsNew.jsx) + content/seen-tracking in [releaseNotes.js](src/releaseNotes.js)): a **slide viewer** (one slide per change: real screenshot in `public/whatsnew/<v>/` + bronze ring on the changed spot + one-line TH/EN caption; dots, Back/Next, arrow keys), shown once per announced release (localStorage `vc-whatsnew-seen` = `RELEASES[0].v`), TH/EN toggle (remembered in `vc-whatsnew-lang`, default TH), centred card on desktop, bottom sheet on phone (z-index 2500, above ProductPopup), Esc/backdrop/button close. Reopen it from the **bell menu** (top entry "มีอะไรใหม่ · What's new", above the promo alerts) or the header version badge. First notes (v4.1): Products one-stop page, transparent PNG export, The Mall, Spotlight removed. |
| v4.0.8 | **Spotlight removed** from the Promotion Plan ([PromoSection.jsx](src/PromoSection.jsx)/[.css](src/PromoSection.css)): `Spotlight()`, `FeedCard`, `BrandGroupHdr`, the `spot*`/`nextIdx`/`currentIdx`/`periodProgress`/grouped memos, `getBarStyle`, `periodIsCurrent`, `mode`/`spotTab` state, the Plan/Spotlight switch with `IcoTimeline`/`IcoGrid`, and the `.ps-seg`/`ps-pulse` CSS are deleted (−343 lines). The card header now shows the store (or "Product across stores") plus the planning date. |
| v4.0.7 | **The Mall** added to the Promotion Plan: new `CONFIG['The Mall']` in [convert_promo.py](convert_promo.py) (header row 4, dates row 5; each month = monthly column + two 2-week "M Price" columns, all kept). `parseDR` gains a day-month-name branch ("8 Jan - 4 Feb", "23 Jul - 26-Aug", "3 Dec -6 Jan27") + test. promo_data.js regenerated (56 SKUs, 37 periods). Mall-only `mprice_names` config tidies the repeated "MPrice (Jan)" headers into "M Price Jan 1/2" (Oct has 3) so the columns read like TWD's Bro.N; on the old code the 24 M Price columns were undated and hidden. |
| v4.0.6 | Product popup Promos tab lists only promos running today (`periodStatus(periodRange(...)) === "now"`; ended, upcoming and undated periods are hidden, the tab count is the live count) and shows the store logo (`RetailerLogo`) instead of the store name. Supersedes the v4.0.5 Status column, which is removed. |
| v4.0.4 | Brand logo files in `public/brands/` trimmed of empty white/transparent margins (19 files; logos now fill their plate). L'Arbre Vert Rinse Aid (3450601031656) front packshot replaced with the new bottle design, back kept. The Y: drive still holds the old front — if that file is re-saved there, the daily pipeline will copy it back over. |
| v4.0.3 | Brand tiles in the Products filter panel: logo plate 76x34 → 104x46 (`maxWidth: 100%` so it never overflows a phone-sheet tile), brand name 11.5 → 13px. |
| v4.0.2 | Products filter panel widened 384 → 456px and the customer logo box enlarged to 124x50 (logos were cramped); card grid capped at five columns (`minmax(max(196px, (100% - 56px) / 5), 1fr)` — still drops to fewer on narrow windows). v4.0.1: rail logo 38 → 58px. |
| v4.0.0 | **Products one-stop page + transparent PNG export.** Products and Packshot are one page and the Packshot tab is gone: navigation is now three entries (Products, Analytics, Promotion Plan) in a fixed 78px icon rail on desktop and a fixed bottom tab bar on phone (the sidebar, its hamburgers, `sidebarOpen`, `mobileNavOpen` and the Vendor/Status sidebar filters are deleted). New [ProductsPage.jsx](src/ProductsPage.jsx) + [.css](src/ProductsPage.css): left filter panel (Status, Customer tiles, Brand tiles grouped per category with the All/Vcan/Moola switch) beside a results column (search, Clear all, chips, Sort select, Cards/Table switch); cards show the packshot, brand, name, RSP + status and a "Sold at" logo row with plain words for pending/discontinued; phone gets a status row, Brand/Customer bottom sheets and two-column cards. App gained `retailerTileCounts` / `brandTileCounts` memos, `storeReach` ("Most stores first" sort), `matchesSearch`, module-scope `RetailerDot`, [storeConstants.js](src/storeConstants.js); `BrandPlaque` got a fixed-size mode, `RetailerLogo` got `cover`/`noGlow`, `PackshotImg` got `loading="lazy"`, `decoding="async"` and a text `placeholder`. Deleted `StatCard`, `scopeLabel`, `TABLE_COLS`, `SortIcon`, `visibleRetailers`, `psFiltered` + `ps*` state, App's old `brandCounts`, `IconImage` and the dead `.bpill`/`.rp-*` CSS; `BrandCategoryFilter` stays (PromoSection prop). Part 1 of the same release: PNG packshot downloads are transparent ([src/cutout.js](src/cutout.js) `knockOutWhite`, flood-fill from the edges at threshold 250, applied at native size before the size picker's padding; `test/cutout.test.mjs`), and `ProductPopup` is always `variant="packshot"` with an Info / Promos tab row on desktop. Spec: docs/superpowers/specs/2026-11-13-products-onestop-design.md. |

Older versions (v2.12 to v3.16.1): `git log -p -- CLAUDE.md`. Facts from them that still matter:

- **Status is per store:** with a customer picked, counts and filters use the product's status at that store (`effStatusFor`), not the global status.
- **Promo Excel colours have no legend and differ per store.** Confirmed only for Tops (yellow = media), Villa (yellow = field, green = K.Village branch only) and TWD (orange = media). Homepro yellow is unconfirmed: ask before changing it. Red = discontinued.
- **Foodland, Boots and Big C had few or no promo alerts** because the source Excel lacks activities/dates, not because of a parser bug.
- Keep `--autostash` on the bat's `git pull --rebase`; without it a dirty working tree stops the push.
- `copy_packshots.ps1` prints every skipped file name; สคบ/ฉลาก label scans and `_dup` copies are skipped on purpose.
- Light and dark palettes are settled. "More glassy" means better blur and depth, not new colours.
