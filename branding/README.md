# TALA Health's logo

A white half-disc, as a breast shows on a mammogram, with an amber spot to look at, on the app's blue.

| File | For |
|---|---|
| `mark.svg` | The mark: app icon, TALA Central, documents |
| `mark-small.svg` | 32 pixels and below: without the ring, which would blur |
| `mark-dark.svg` | On a dark background |
| `mark-mono.svg` | One colour: stamps, faxes, black-and-white printing |

Colours: blue `#1B5FCF` (the app's accent), amber `#F5A524`, ink `#141C33`. In the app, `client/lib/core/logo.dart` draws the
same mark.

After a change, run `scripts/make_icons.sh` (needs `rsvg-convert`: `brew install librsvg`). It remakes the icons of the app
(macOS, Windows), of the hospital server's and the analysis engine's programs, and of TALA Central, and commit what it changed.
