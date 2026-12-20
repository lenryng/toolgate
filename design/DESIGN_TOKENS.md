# Toolgate — design tokens (extracted from pricing.html)

Frozen design tokens used by the ToolGate dashboard. Dark theme only for v0.

## Color

```css
--tg-bg: #070a09;          /* app background */
--tg-bg-2: #0b100e;        /* alternate section background */
--tg-panel: #0e1512;       /* cards, tables, sidebar */
--tg-panel-2: #121b17;     /* hover / raised */
--tg-line: #1d2924;        /* hairlines */
--tg-line-2: #27362f;      /* stronger borders, inputs */
--tg-text: #e9efe9;        /* primary text */
--tg-muted: #8fa096;       /* secondary text */
--tg-dim: #5f6f66;         /* tertiary text, timestamps, footnotes */
--tg-accent: #c9f26a;      /* lime — primary actions, active nav, focus */
--tg-accent-ink: #0c1206;  /* text on lime */
--tg-allow: #5fe0a2;       /* allow / online */
--tg-ask: #ffb454;         /* ask / pending approval */
--tg-deny: #ff6f61;        /* deny / blocked / paused */
--tg-code-bg: #0a110e;     /* code blocks, YAML editor, args preview */
```

Decision colors come as pairs: text = color above, background = `rgba(color, .10)`, border = `rgba(color, .28)`.

## Type

- UI: `"Inter", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`
- Mono (anything machine-written: tool names, commands, rule strings, ids, timestamps, hashes, YAML, badges? no): `ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace`
- Base size 16px, line-height 1.55. Data tables and feeds: 13.5px (mono rows 12.5–13px).
- Page title (h1 in app bar): 22px / 640 weight / -0.02em.
- Card title: 15–16px / 620 weight. Section labels ("kicker"): mono 11px, uppercase, letter-spacing .09em, color muted or accent.
- Stat numbers: 30–32px / 680 weight, tabular numerals (`font-variant-numeric: tabular-nums`).

## Shape & spacing

- Radius: cards 14px, inputs 9px, buttons 10px, badges 5px, pills 999px.
- Borders: 1px `--tg-line`; cards use `--tg-line`, inputs use `--tg-line-2`.
- Spacing scale: 4 / 8 / 12 / 16 / 20 / 24 / 32 / 40.
- App shell: sidebar 224px fixed (bg `--tg-panel`, right border `--tg-line`), top bar 56px, content padding 24–28px, max content width none (use full width).
- Density: table/feed rows ~44–48px tall, hairline separators in `rgba(255,255,255,.045)`.

## Components

- **Button primary**: bg `--tg-accent`, color `--tg-accent-ink`, weight 650, radius 10, padding 9–12px 16px; hover brightness 1.07.
- **Button ghost**: transparent bg, 1px `--tg-line-2`, color `--tg-text`; hover border `#3a4d44`.
- **Button danger**: ghost with `--tg-deny` text/border (rgba .3).
- **Badge**: mono 10.5px uppercase, letter-spacing .07em, padding 2px 7px, radius 5px; variants allow/ask/deny as above, and “neutral” = muted on `rgba(255,255,255,.05)`.
- **Card**: bg `--tg-panel`, border `--tg-line`, radius 14, padding 20–24.
- **Kill switch / toggle**: pill switch, on = accent or deny depending on state (paused = deny).
- **Code / args preview**: mono 12.5px, bg `--tg-code-bg`, border `--tg-line`, radius 10, padding 10–12px; allow/ask/deny keywords colored by decision.
- **Inputs / selects**: bg `--tg-code-bg`, border `--tg-line-2`, radius 9, padding 8px 10px, text 14px; focus ring 1px `--tg-accent`.
- **Sidebar nav item**: 36px tall, radius 9, icon 16px + label 14px; active = bg `rgba(201,242,106,.10)` + text `--tg-accent`; inactive = muted, hover text `--tg-text`.
- **Logo**: three vertical bars in lime (see pricing.html SVG), wordmark “Toolgate” weight 650.
- **Live pill**: mono 10.5px uppercase, accent text + dot, border `rgba(201,242,106,.28)`, bg `rgba(201,242,106,.06)`, radius 999.
- No external fonts, no images, no chart libraries. Icons: inline SVG (16px stroke 1.6) or text glyphs.

## Copy tone

Plain, concrete, lowercase machine words inside mono. No exclamation marks. Numbers are real from the data layer, never hard-coded in components.
