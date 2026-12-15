// Assemble the chapter fragments into manual.html (cover, contents, chapters).
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const dir = import.meta.dirname
const repo = 'C:/Code/PropertyMgt'
const font = pathToFileURL(path.join(repo, 'frontend/node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2')).href
const logo = pathToFileURL(path.join(repo, 'frontend/src/assets/logo-light-bg.png')).href

const READERS = {
  1: 'Everyone', 2: 'Company admins', 3: 'Office staff', 4: 'Office staff', 5: 'Office staff',
  6: 'Office staff', 7: 'Office staff and admins', 8: 'Tenants', 9: 'Platform owner', 10: 'Everyone',
}

const chapters = []
const problems = []
for (let n = 1; n <= 10; n++) {
  const file = path.join(dir, `ch${String(n).padStart(2, '0')}.html`)
  if (!existsSync(file)) { problems.push(`missing ${path.basename(file)}`); continue }
  let html = readFileSync(file, 'utf8').replace(/^\uFEFF/, '').trim()
  for (const bad of ['<html', '<body', '<style', '<script', '<h4', '\u2014']) {
    if (html.includes(bad)) problems.push(`ch${n}: contains ${JSON.stringify(bad)}`)
  }
  for (const m of html.matchAll(/src="(shots\/[^"]+)"/g)) {
    if (!existsSync(path.join(dir, m[1]))) problems.push(`ch${n}: missing image ${m[1]}`)
  }
  const title = (html.match(/<h1>\s*<span class="num">[^<]*<\/span>\s*([^<]+)<\/h1>/) ?? [])[1]?.trim()
  if (!title) problems.push(`ch${n}: no <h1> title found`)
  const sections = []
  let i = 0
  html = html.replace(/<h2>([\s\S]*?)<\/h2>/g, (_, inner) => {
    const id = `ch-${n}-s${++i}`
    sections.push({ id, text: inner.replace(/<[^>]+>/g, '').trim() })
    return `<h2 id="${id}">${inner}</h2>`
  })
  chapters.push({ n, title, sections, html, words: html.replace(/<[^>]+>/g, ' ').split(/\s+/).length })
}

const toc = chapters.map((c) => `
  <div class="toc-ch">
    <a class="toc-title" href="#ch-${c.n}"><span class="toc-num">${c.n}</span>${c.title}</a>
    <span class="toc-for">${READERS[c.n]}</span>
    <div class="toc-secs">${c.sections.map((s) => `<a href="#${s.id}">${s.text}</a>`).join('')}</div>
  </div>`).join('')

const css = `
@font-face { font-family: Geist; src: url('${font}') format('woff2'); font-weight: 100 900; }
@page { size: A4; margin: 19mm 17mm 20mm;
  @bottom-left { content: "TenMS User Manual"; font: 8pt Geist, sans-serif; color: #64748B; }
  @bottom-right { content: counter(page); font: 8pt Geist, sans-serif; color: #64748B; } }
@page cover { margin: 0; @bottom-left { content: none } @bottom-right { content: none } }
* { box-sizing: border-box; }
html { font: 10pt/1.5 Geist, "Segoe UI", sans-serif; color: #0F172A; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; }
a { color: inherit; text-decoration: none; }

.cover { page: cover; height: 297mm; padding: 34mm 24mm 22mm; display: flex; flex-direction: column;
  background: linear-gradient(160deg, #EDFAF6 0%, #fff 58%); break-after: page; }
.cover img { width: 62mm; }
.cover h1 { font-size: 46pt; line-height: 1.05; letter-spacing: -0.03em; margin: 46mm 0 5mm; font-weight: 650; }
.cover .sub { font-size: 15pt; color: #334155; max-width: 120mm; line-height: 1.4; }
.cover .rule { width: 22mm; height: 3px; background: #0A6F5F; margin: 11mm 0; border-radius: 2px; }
.cover .meta { margin-top: auto; display: flex; justify-content: space-between; align-items: flex-end;
  font-size: 9.5pt; color: #475569; border-top: 1px solid #CBD5E1; padding-top: 6mm; }
.cover .meta strong { color: #0F172A; display: block; font-size: 10.5pt; }

.contents { break-after: page; }
.contents h1 { font-size: 24pt; letter-spacing: -0.02em; margin: 0 0 3mm; font-weight: 650; }
.contents .how { color: #475569; margin: 0 0 7mm; max-width: 150mm; }
.toc-ch { display: grid; grid-template-columns: 1fr auto; column-gap: 6mm; padding: 2.6mm 0; border-top: 1px solid #E2E8F0; break-inside: avoid; }
.toc-title { font-weight: 620; font-size: 11pt; }
.toc-num { display: inline-block; width: 8mm; color: #0A6F5F; font-variant-numeric: tabular-nums; }
.toc-for { font-size: 8pt; color: #0A6F5F; background: #EDFAF6; border-radius: 99px; padding: 0.4mm 2.6mm; align-self: start; white-space: nowrap; }
.toc-secs { grid-column: 1 / -1; padding-left: 8mm; color: #475569; font-size: 8.6pt; line-height: 1.55; }
.toc-secs a:not(:last-child)::after { content: "  ·  "; color: #94A3B8; }

.chapter { break-before: page; }
.chapter h1 { font-size: 23pt; line-height: 1.12; letter-spacing: -0.025em; font-weight: 650; margin: 0 0 3mm;
  padding-bottom: 5mm; border-bottom: 2px solid #0F172A; display: flex; align-items: baseline; gap: 5mm; }
.chapter h1 .num { color: #0A6F5F; font-size: 30pt; font-variant-numeric: tabular-nums; }
.lead { font-size: 11.5pt; line-height: 1.45; color: #334155; margin: 4mm 0 6mm; max-width: 155mm; }
h2 { font-size: 14.5pt; letter-spacing: -0.015em; font-weight: 640; margin: 8mm 0 2mm; break-after: avoid; }
h3 { font-size: 10.8pt; font-weight: 640; margin: 5mm 0 1.2mm; color: #0A6F5F; break-after: avoid; }
p { margin: 0 0 2.4mm; orphans: 3; widows: 3; }
ul, ol { margin: 0 0 2.6mm; padding-left: 5.5mm; }
li { margin-bottom: 0.9mm; }
.ui { font-weight: 620; background: #F1F5F9; border: 1px solid #E2E8F0; border-radius: 3px; padding: 0 0.7mm; white-space: nowrap; font-size: 0.94em; }
.perm { font-size: 8.6pt; color: #475569; border-left: 2px solid #0A6F5F; padding-left: 2.4mm; margin: 0 0 3mm; }
.perm .ui { background: #EDFAF6; border-color: #C5EDE2; }

ol.steps { list-style: none; counter-reset: step; padding-left: 0; }
ol.steps > li { counter-increment: step; position: relative; padding-left: 8.5mm; margin-bottom: 1.5mm; break-inside: avoid; }
ol.steps > li::before { content: counter(step); position: absolute; left: 0; top: 0.35mm; width: 5.4mm; height: 5.4mm;
  border-radius: 50%; background: #0A6F5F; color: #fff; font-size: 8pt; font-weight: 650; display: grid; place-items: center; }
ol.steps ul, ol.steps ol { margin-top: 1mm; }

figure { margin: 4mm 0 5mm; break-inside: avoid; }
figure img { display: block; width: 86%; border: 1px solid #CBD5E1; border-radius: 6px; }
figcaption { font-size: 8.4pt; color: #64748B; margin-top: 1.6mm; }

.note { background: #EDFAF6; border: 1px solid #C5EDE2; border-radius: 5px; padding: 2.6mm 3.4mm; margin: 3mm 0 4mm; font-size: 9.4pt; break-inside: avoid; }
.note.warn { background: #FFF7ED; border-color: #FED7AA; }
.note strong:first-child { color: #0A6F5F; }
.note.warn strong:first-child { color: #B45309; }

table.ref { width: 100%; border-collapse: collapse; margin: 2.5mm 0 4.5mm; font-size: 9pt; line-height: 1.4; }
table.ref th { text-align: left; font-weight: 640; font-size: 8.2pt; letter-spacing: 0.02em; color: #475569; background: #F8FAFC;
  border-bottom: 1.5px solid #0F172A; padding: 1.6mm 2.4mm; }
table.ref td { padding: 1.5mm 2.4mm; border-bottom: 1px solid #E2E8F0; vertical-align: top; }
table.ref tr { break-inside: avoid; }
table.ref thead { display: table-header-group; }
table.ref td:first-child { font-weight: 560; }
`

const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>TenMS User Manual</title><style>${css}</style></head>
<body>
<section class="cover">
  <img src="${logo}" alt="TenMS">
  <h1>User Manual</h1>
  <div class="sub">How to run your properties, tenants, monthly billing and payments in TenMS.</div>
  <div class="rule"></div>
  <div class="sub" style="font-size:11pt">For company admins and office staff, tenants, and the platform owner.</div>
  <div class="meta">
    <div><strong>TenMS</strong>A product of Double KG Technologies LTD<br>0725 025 983 · doublekgtech@gmail.com</div>
    <div style="text-align:right"><strong>December 2026</strong>https://tenms.vercel.app</div>
  </div>
</section>
<section class="contents">
  <h1>Contents</h1>
  <p class="how">Each chapter says who it is for. On-screen names of buttons, tabs and fields are shown like <span class="ui">Record payment</span>. Screenshots show a demonstration company, so the names and figures in them are examples.</p>
  ${toc}
</section>
${chapters.map((c) => c.html).join('\n')}
</body></html>`

writeFileSync(path.join(dir, 'manual.html'), html, 'utf8')
for (const c of chapters) console.log(`ch${c.n}: ${c.title} | ${c.sections.length} sections | ~${c.words} words`)
console.log(problems.length ? 'PROBLEMS:\n  ' + problems.join('\n  ') : 'no problems')
