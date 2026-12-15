# Writing brief: TenMS User Manual (one chapter per writer)

You are writing one chapter of the end-user manual for TenMS, a property management web app
used by Kenyan property-management companies (rent, water billed by meter reading, M-Pesa).
The manual is printed as an A4 PDF. Readers are office staff, company admins, tenants and the
platform owner. They are not technical.

## Your source of truth

`C:\Users\Administrator\AppData\Local\Temp\claude\s\721234893114\scratchpad\manual-inventory.md`
is an inventory of every screen, compiled from the code, with exact on-screen wording. It is
about 2,600 lines; use Grep to find your section headings, then Read the line ranges you were
assigned (and section 0 for shared conventions, section 5.2 for things that do NOT exist).

Rules of accuracy, in order of importance:
1. Every button, tab, field, column and message you name must appear in the inventory, spelled
   exactly as there. Never invent a label, a screen, a step or a feature.
2. Anything the inventory marks "UNSURE" or lists under "does not exist": leave it out, or
   describe only the part that is certain. Do not guess.
3. If the inventory and this brief disagree about wording, the inventory wins.
4. You may open a source file under `C:\Code\PropertyMgt\frontend\src\pages` to settle a doubt.
   Do not modify anything in `C:\Code\PropertyMgt`.

## Voice

- Plain English, second person ("you"), present tense, short sentences. British spelling
  (the app says "enrol", "colour").
- Task-first: each section answers "how do I ...?" with numbered steps, then the rules and
  limits a user will run into, then what the statuses mean.
- Say what happens after each action (the message shown, where the record appears).
- Explain a term the first time it appears (e.g. Balance B/F, Suspense, draft, billing run).
- No internal names: no routes, API paths, error codes, permission keys (use the permission's
  on-screen label), table or field names, file paths, or words like "endpoint", "modal",
  "toast", "backend". Say "window" or "dialog", "message", "page".
- No marketing language, no filler, no "simply/just/easily". No em dashes; use commas,
  colons or full stops. Do not address the reader as "the user".
- Money is written as on screen: `KSh 19,000.00`. Dates like `25 Dec 2026`.
- Do not mention Vercel, Neon, hosting, databases or anything about how the system is built.
- Background work (late penalties, TenMS invoices to companies, email retries) happens
  "automatically"; do not state how often.
- Tenancy agreement upload: say "PDF, PNG or JPEG, up to 10 MB; on the hosted service a file
  larger than about 4 MB may be refused, so keep scans small".
- Where an action needs a particular role or permission, say so in a `perm` line (see below)
  using the on-screen permission label, or "Company admin only".

## Output: an HTML fragment

Write ONE file, the path given in your task. It is a fragment, not a full page: no `<html>`,
`<head>`, `<body>`, `<style>` or `<script>`. UTF-8, no BOM. Use only these elements:

```html
<section class="chapter" id="ch-N">
  <h1><span class="num">N</span>Chapter title</h1>
  <p class="lead">One or two sentences: what this chapter lets the reader do.</p>

  <h2>Section title</h2>
  <p>Paragraph. On-screen labels go in <span class="ui">Record payment</span>.</p>
  <p class="perm">Needs: <span class="ui">Record payments</span> permission.</p>

  <h3>Task title, e.g. Enrol a tenant</h3>
  <ol class="steps">
    <li>Open <span class="ui">Tenants</span> and click <span class="ui">Enrol tenant</span>.</li>
    <li>...</li>
  </ol>

  <figure>
    <img src="shots/13-tenants.png" alt="The Tenants list">
    <figcaption>The Tenants list.</figcaption>
  </figure>

  <div class="note"><strong>Note.</strong> Something worth knowing.</div>
  <div class="note warn"><strong>Careful.</strong> Something that cannot be undone or costs money.</div>

  <table class="ref">
    <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
    <tbody><tr><td>Draft</td><td>...</td></tr></tbody>
  </table>

  <ul><li>Plain bullet lists are fine for rules and limits.</li></ul>
</section>
```

- `<h2>` = a screen or topic; `<h3>` = a task or sub-topic. Do not use `<h4>` or deeper.
- Tables (`class="ref"`) are for field lists, statuses and "what you see" columns: at most 3
  columns, short cells.
- One idea per note box; at most about one box per page.
- Use only the screenshots listed in your task, each at most once, placed right after the
  first paragraph of the section it illustrates, with a one-sentence caption. The screenshots
  show the demo company "Kilima Homes"; do not describe specific names or figures seen in
  them as facts about the reader's own data.
- Escape `&`, `<`, `>` in text.

## Length

Aim for the page count in your task (an A4 page holds roughly 450 words, or 250 words plus a
screenshot). Cover every screen and action in your assigned sections; prefer complete and
compact over long. Do not pad.

## When you finish

Reply with: the file you wrote, its word count, and a short list of anything in your sections
you left out because the inventory was unsure or contradictory. Nothing else.
