# Jankis brand colors and type (linocut "board" mark)

## Colors

| Name   | Hex       | Used for                                                    |
|--------|-----------|-------------------------------------------------------------|
| Cobalt | `#2B4BA8` | The board (stamp tile) of the mark                           |
| Red    | `#C8372D` | Threads and pins                                             |
| Cream  | `#F3EAD8` | Notes; wordmark on dark backgrounds                          |
| Ink    | `#1B1A17` | Wordmark on light backgrounds                                |
| Paper  | `#EFE6D2` | Light background (social preview, 180 px touch icon)        |
| Stone  | `#4A453C` | Secondary text on Paper (tagline)                            |

The mark brings its own blue tile, so the same file works on light and dark backgrounds.

Contrast (WCAG):

- Cream on Cobalt: 6.6 : 1
- Ink on Paper: 14.0 : 1; Stone on Paper: 7.7 : 1
- Red on Cobalt is low (about 1.5 : 1). That's why every thread has a thin cream outline;
  keep that outline if you redraw the mark, and never put red text on blue.

## Typeface

- **Bricolage Grotesque**: ExtraBold 800 for the wordmark, Medium 500 for the tagline
- Designer: Mathieu Triay / The Bricolage Grotesque Project Authors
- License: **SIL Open Font License 1.1**: free to use, including commercially
- Source: https://github.com/ateliertriay/bricolage
- All text is converted to paths and slightly roughened, so it looks printed. No font file is needed.

## Files

| File                      | What it is                                                         |
|---------------------------|--------------------------------------------------------------------|
| `jankis-mark.svg`         | The mark: square, no text (3.8 KB)                                  |
| `jankis-mark-16.svg`      | Simplified drawing (3 notes) for 16–32 px; used for the 16 and 32 px PNGs |
| `jankis-mark-mono.svg`    | Single color with `currentColor`; notes and threads are cut out    |
| `jankis-logo.svg`         | Mark + wordmark, horizontal. The wordmark switches to Cream in dark mode (`prefers-color-scheme`) |
| `jankis-logo-dark.svg`    | Same with a Cream wordmark, for places that are known to be dark   |
| `jankis-logo-mono.svg`    | Single color with `currentColor`                                    |
| `png/jankis-mark-{16,32,64,512}.png` | Transparent PNGs                                        |
| `png/jankis-mark-180.png` | Apple touch icon on Paper                                          |
| `social-preview.png`      | 1280 × 640 for GitHub (Settings → Social preview)                  |
| `social-preview@2x.png`   | Same at 2560 × 1280, sharper on high-resolution screens (GitHub accepts up to 1 MB) |
| `source/`                 | The Python scripts that generate everything                         |

## Usage notes

- Clear space: at least 1/8 of the mark's width on every side.
- Below 48 px, use the 16 px drawing (`jankis-mark-16.svg`).
- Don't straighten the edges, add gradients or shadows, or change the thread color.
