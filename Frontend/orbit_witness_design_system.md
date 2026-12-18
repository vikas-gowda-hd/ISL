---
name: "Orbit Witness — Aerospace Telemetry Design System"
description: "Deep obsidian dark-mode telemetry system for interactive 3D orbital tracking, pass replay, and dual-mode spaceflight data."
---

## Overview

Orbit Witness is an interactive 3D space-tracking and orbital decision-replay application for ISS (NORAD 25544), designed for both everyday space enthusiasts and aerospace researchers. The visual language pairs a deep obsidian void with translucent telemetry glass surfaces, hairline borders, and crisp semantic signal colors so the 3D Earth and orbital mechanics remain the unmistakable focal point.

- **Design Style:** Glassmorphic aerospace mission-control UI over a full-bleed 3D canvas.
- **Audience:** Everyday space fans in Explorer Mode (guided plain-English insights) and aerospace engineers in Research Mode (raw orbital elements and telemetry).
- **Strict Constraints:** Never use purple, violet, or indigo gradients. Never add login walls, pricing tables, or dense academic walls of text. Keep generous breathing room around the 3D globe.

## Colors

The palette is strictly dark-mode only, anchored in deep obsidian space (`#070B12`) and translucent slate-navy glass (`#0E1624`) separated by `1px` hairline borders (`#1F2D40`). Every accent color carries strict semantic meaning:

- **Cyan (`#38BDF8`):** Live and updated orbital tracks, active spacecraft telemetry, and line-of-sight beams.
- **Warm Amber (`#F59E0B`):** Prior or outdated orbital tracks and TLE drift comparisons.
- **Refined Gold (`#D4AF37`):** Active mission highlights, NORAD badges, and guided tour actions.
- **Emerald (`#10B981`):** Live backend SGP4 API sync and real-time feed indicators.

```yaml
colors:
  background: "#070B12"
  on-background: "#E6EDF7"
  surface: "#070B12"
  on-surface: "#E6EDF7"
  surface-container-low: "#0B111C"
  surface-container: "#0E1624"
  surface-container-high: "#152033"
  surface-container-highest: "#1C2A42"
  on-surface-variant: "#94A3B8"
  primary: "#38BDF8"
  on-primary: "#041D2B"
  primary-container: "#0C364F"
  on-primary-container: "#BAE6FD"
  gold: "#D4AF37"
  on-gold: "#1C1600"
  gold-container: "#2F2608"
  on-gold-container: "#F5E193"
  amber: "#F59E0B"
  on-amber: "#241500"
  amber-container: "#3B2404"
  on-amber-container: "#FDE68A"
  emerald: "#10B981"
  on-emerald: "#022419"
  emerald-container: "#063626"
  on-emerald-container: "#A7F3D0"
  outline: "#64748B"
  outline-variant: "#1F2D40"
  error: "#F87171"
  on-error: "#3B0A0A"
```

## Typography

A three-family hierarchy balances geometric aerospace character with high-density numerical legibility: **Space Grotesk** for mission titles and section headers, **Inter** for UI controls and plain-English guidance, and **JetBrains Mono** with tabular numerals (`tabular-nums`) for coordinates, altitudes, velocities, and live UTC/IST clocks.

```yaml
typography:
  display-lg:
    fontFamily: "Space Grotesk"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 42px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Space Grotesk"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Space Grotesk"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.2px
  title-sm:
    fontFamily: "Space Grotesk"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.2px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.3px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.5px
  mono-lg:
    fontFamily: "JetBrains Mono"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.3px
  mono-md:
    fontFamily: "JetBrains Mono"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "JetBrains Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 15px
    letterSpacing: 0.2px
```

## Layout & Spacing

The primary workspace is a full-bleed `1440px` desktop viewport where the interactive 3D Earth occupies ~70% of the visual field, framed by a sticky `64px` top mission header and four lightweight floating glass HUD docks: a `72px` left navigation rail, a `340px` right telemetry card, a bottom-left station switcher, and a bottom-center time-warp dock. All spacing adheres to a `4px`/`8px` grid.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 24px
  panel-pad: 20px
  edge-inset: 20px
```

## Elevation & Depth

Depth is achieved through translucent obsidian-glass panels (`bg-surface-container/80` with `backdrop-blur-md`) over the deep space canvas, bounded by crisp `1px` hairline borders (`border-outline-variant`). Avoid heavy drop shadows or glowing neon blobs; let subtle luminance contrast between `#070B12`, `#0E1624`, and `#152033` separate HUD layers cleanly.

## Shapes

HUD panels use medium-to-large rounded corners (`12px`–`16px`) for telemetry cards and navigation rails, while mode switches, status pills, and the bottom-center time-warp dock use full pill radii (`9999px`) to feel aerodynamic and lightweight over the 3D globe.

```yaml
rounded:
  sm: 6px
  DEFAULT: 10px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp, instrument-grade, and restrained. Interactive controls respond in `120ms` (`ease-out`), collapsible panels and tooltips transition in `200ms`, and the only continuous animations are the live 3D ISS orbital motion and a subtle pulsing emerald status indicator.

```yaml
motion:
  control-snap:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  panel-transition:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Tone:** Clear, calm, and mission-accurate—accessible to curious skywatchers without sacrificing precision for aerospace researchers.
- **Capitalisation:** Title Case for mission header badges and navigation items; ALL-CAPS tracking for compact telemetry headers (`LIVE ISS TELEMETRY`); Sentence case for plain-English insight banners.
- **Numbers & Units:** Always use `tabular-nums` in `JetBrains Mono`. Format coordinates with degree symbols (`12.97°N, 77.59°E`), altitudes in `km` (`418.4 km`), velocities in `km/s` (`7.66 km/s`), and UTC timestamps as `18 Dec 2026 · 16:28:23 UTC`.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Tabs** → `@components/tabs.html` — `tabs-horizontal`, `tabs-with-icon`
