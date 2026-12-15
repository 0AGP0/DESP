---
name: "DESP — Warm Nocturnal Hardware"
description: "Tactile, quiet dark-mode design system for DESP, a personal life companion device, pairing near-black surfaces and warm amber accents with geometric Syne display type and DM Sans body copy."
---

## Overview

DESP is a personal life companion hardware device. Its interface feels like a precision physical instrument at rest on a bedside table: calm, tactile, and unhurried. Surfaces stay in deep warm charcoal rather than stark digital black, lit only by a subtle warm ambient glow at the top-left and a single decisive amber accent (`#e8b84a`).

The visual style is **Minimalist Nocturnal Hardware** — crisp 1px structural borders, generous breathing room, and zero decorative clutter. Every element serves one immediate task with quiet confidence.

### Do's and Don'ts
- **Do** keep content top-aligned on mobile sign-in and input-heavy views so the on-screen keyboard never obscures fields or the primary action.
- **Do** use Turkish UI copy exclusively across all labels, placeholders, errors, and hints.
- **Don't** use purple gradients, neon glows, or glassmorphism (`backdrop-blur`).
- **Don't** add unrequested secondary flows (no QR codes, email sign-in, account creation, social login, or marketing stats).

## Colors

The palette is strictly dark-mode, anchored by a near-black canvas (`#0c0c0e`) with a subtle warm top-left radial glow (`#1a1814` fading into `#0c0c0e`). Elevated cards sit on `#1a1a1f` with a crisp 1px `#2a2a31` border. Warm amber (`#e8b84a`) is reserved for the brand mark, focus rings, and the primary action button. Bone white (`#f3efe8`) carries primary text, muted cool gray (`#a0a0aa`) carries secondary copy, and coral (`#ef7a6b`) signals validation errors.

```yaml
colors:
  primary: "#e8b84a"
  on-primary: "#0c0c0e"
  primary-pressed: "#d2a438"
  surface: "#0c0c0e"
  surface-base: "#141417"
  on-surface: "#f3efe8"
  surface-warm-glow: "#1a1814"
  surface-container-low: "#121216"
  surface-container: "#1a1a1f"
  surface-panel: "#1a1a1f"
  surface-container-high: "#222228"
  surface-lift: "#222228"
  on-surface-variant: "#a0a0aa"
  text-tertiary: "#7a7a86"
  outline: "#2c2c34"
  line: "#2c2c34"
  outline-focus: "#e8b84a"
  good: "#3ecf8e"
  on-good: "#0c0c0e"
  bad: "#ff5a5f"
  on-bad: "#0c0c0e"
  warn: "#f0a35a"
  on-warn: "#0c0c0e"
  link: "#4d9fff"
  error: "#ef7a6b"
  on-error: "#0c0c0e"
```

## Typography

**Syne** provides a bold, geometric display voice for the `DESP` brand mark and screen titles. **DM Sans** handles all functional UI copy—field labels, input values, helper hints, and buttons—at comfortable sizes for one-handed mobile reading.

```yaml
typography:
  brand-mark:
    fontFamily: "Syne"
    fontSize: 13px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 2.6px
  headline-lg:
    fontFamily: "Syne"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.5px
  headline-md:
    fontFamily: "Syne"
    fontSize: 22px
    fontWeight: 700
    lineHeight: 28px
    letterSpacing: -0.25px
  body-md:
    fontFamily: "DM Sans"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 22px
  body-sm:
    fontFamily: "DM Sans"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 19px
  label-lg:
    fontFamily: "DM Sans"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 20px
  label-md:
    fontFamily: "DM Sans"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
  label-sm:
    fontFamily: "DM Sans"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
```

## Layout & Spacing

Mobile-first (`390×844` baseline) with full viewport height (`min-h-[100dvh]`) and safe-area inset awareness (`env(safe-area-inset-top)`, `env(safe-area-inset-bottom)`). Content is **top-aligned** rather than vertically centered so the virtual keyboard never covers inputs or the submit button. The main column is capped at `22rem` (`352px`) with `1.25rem` (`20px`) horizontal padding. On desktop (`≥768px`), the same focused single-column composition is preserved with increased top padding—never stretched into a wide dashboard.

```yaml
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  page-margin: 20px
  xl: 24px
  2xl: 32px
  desktop-top: 72px
```

## Elevation & Depth

Depth relies on **tonal surface steps and crisp 1px borders** (`#2a2a31`) rather than drop shadows or blur. The background carries a subtle radial warmth (`#1a1814` at top-left fading into `#0c0c0e`) to give the dark surface physical presence without ambient glow blobs or glassmorphism.

## Shapes

Cards use a precise `14px` corner radius (`rounded-card`), while nested inputs and primary buttons step down to `10px` (`rounded-control`) so nested corners stay visually concentric inside padded containers.

```yaml
rounded:
  sm: 6px
  control: 10px
  card: 14px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are crisp, tactile, and restrained—120ms ease-out for focus rings, border shifts, and button press states. No looping animations or decorative motion.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Language:** Turkish UI copy exclusively. No English words or mixed-language labels.
- **Tone:** Direct, calm, and hardware-grounded—instructions sound like a thoughtful quick-start card (`Kartındaki kullanıcı adı ve PIN ile Desp’ini aç.`).
- **Capitalisation:** Sentence case for titles, labels, hints, and buttons (`Giriş`, `Giriş yap`, `Kullanıcı adı`); uppercase tracking only for the `DESP` brand mark.
- **Errors:** Concise, actionable, and placed in a dedicated inline error slot (`Kullanıcı veya PIN hatalı.`).

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
