# Project contract — imported 2026-10-30

Repository: https://github.com/KingSav3ge/Deus-Lo-Vult

Snapshot: authoritative `main`, commit `72bd500173a0ba7ca828a62d027c1e27ee9acbf6`, Source Edition `2026.10.30.2` (`source_editor_checkpoint`). The earlier `dlva/current` reference is obsolete; current README and coordination records resolve that discrepancy. Recheck the live commit and edition before editing or packaging.

The snapshot describes world-map V3 plus declared runtime corrections and a separately audited one-pixel river-source repair. It retains one active native `data/` tree, 391 files, a 4080 × 2040 canvas, 1874 region definitions, 1844 town markers, 625 ports, 93 faction entries including rebels, 547 assigned towns and 109 AI profiles. Registry 0.3.0 contains 366 research records, 42 context phases, 110 sources, 81 partially reviewed records and zero whole-entry certifications. These are repository-reported counts with import integrity checks, not fresh native game verification.

No native editor/game test has run on this successor. Predecessor `e47832befd58fa5f21b938829d6bb6ac248d935d` compiled a map cache and reached faction selection, then crashed on Castile campaign start in `WORLD::determine_faction_status`. Do not transfer those observations to the successor. Campaign start, battle, movement/end turn and save/reload gates remain open. No playable 1.0 release is certified.

The 1180 summer scenario remains an editing fixture; historical bookmarks are provisional. Major content support is described through 1780, minimal events through January 1, 1800, with intended continuation afterward. A distant technical calendar endpoint is not evidence of unlimited engine behavior.

| Source | Role |
| --- | --- |
| `CURRENT-BUILD.json`, `repository-manifest.json`, `config/dlva-coordination.json` | Edition identity, source hashes, counts and coordination |
| `data/` | Current native game source |
| `CURRENT-REGION-CROSSWALK.json`, physical/map contracts | Geography and region identity invariants |
| `validation/runtime-map-compatibility/`, successor map receipt | Chained map amendments and exact predecessor reconstruction |
| `historical-registry/`, `HISTORICAL-FACTION-REGISTRY.csv` | Research, review fields and source IDs |
| `Ascendance_AI/` | Personality profiles and mapping work |
| `runtime-overlay/` | Separate provisional runtime adapters and sandbox |
| `reference-only/`, `integration/`, `reports/`, `validation/` | Provenance, review and scoped evidence |

The Forge uses `/api/workspace` for signed-in browser requests and `/mcp` for connected tools. Its imported documents and hashes are pinned in `lib/dlva-data.mjs`; refresh reloads saved records without importing GitHub. Stored board and validation records can reference older commits. Preserve their evidence and revisions; reconcile each record individually.
