# Forge snapshot bundled with this plugin

A copy of the read-only Forge export Codex published to the DLVA repository, bundled so Forge state is available wherever this plugin is installed, including sessions that cannot reach the repository. The exact file is [forge-snapshot.json](forge-snapshot.json); this page is a generated digest of it. The plugin's local `dlva-forge-snapshot` tools read the same file. Rules for using it are in [codex-cooperation.md](codex-cooperation.md).

## Provenance

- Repository: `KingSav3ge/Deus-Lo-Vult`, file `handoffs/forge/snapshot.json`
- Branch and commit read: `codex/forge-advisory-handoff` at `8aeca37a10a538ffb910c71b0c0c1a2e6c74e02b` (one commit ahead of `main`; the commit changes only this file)
- Exported from the Forge: `2026-11-14T22:52:48.521Z`
- Repository baseline at export (`main`): `f21dd08c6cd26425c4db1f2045b8294295611ea6`
- The Forge's own imported copy of the repository: `72bd500173a0ba7ca828a62d027c1e27ee9acbf6`, dated 2026-10-30. The Forge's stored project brief is that old; the board and registry rows are as of the export time.
- Bundled copy: 124399 bytes, SHA-256 `d1883b106e65b4dd813b48565fe847efe6d551e2af416b4b55ac344bece92849`, byte-identical to the repository file at that commit
- Checked by Claude on 2026-11-14: 391 unique board rows and 366 unique registry rows, matching the file's own coverage counts; no credential-like strings found; schema version 1

This copy is frozen at the export time above. The repository copy is the newer one whenever it can be read.

## Work board

391 rows. Each row has only `id`, `area`, `status`, `priority` and `revision`; titles and notes were withheld (titles, free-form notes, per-item baseline hashes, per-item timestamps, private paths and attachments, identity and credentials).

| Area | In progress | Blocked | Backlog | Done | Total |
|---|---:|---:|---:|---:|---:|
| AI personalities | 0 | 1 | 0 | 2 | 3 |
| Factions / history | 5 | 8 | 1 | 69 | 83 |
| Map / geography | 14 | 5 | 0 | 48 | 67 |
| Release | 1 | 5 | 0 | 36 | 42 |
| Runtime / QA | 0 | 4 | 1 | 9 | 14 |
| Systems / integration | 14 | 11 | 3 | 154 | 182 |
| **All** | **34** | **34** | **5** | **318** | **391** |

### Open rows by area

Every row that is not Done, as `id` (priority, revision). A status here is the Forge record at export time, not a claim and not verification.

**AI personalities**

- Blocked:
  - `ai-routing-calendar-v1` (High, r3)

**Factions / history**

- In progress:
  - `faction-internal-display-standardization-20261112` (High, r2)
  - `faction-registry-personality-matrix` (High, r21)
  - `factions-incumbent-proposals-f21-20261114` (High, r1)
  - `historical-research-desk-20261102` (High, r15)
  - `registry-review` (High, r2)
- Blocked:
  - `assets-campaign-trained-receivers-20261113` (High, r6)
  - `assets-ui-247-provider-dispositions-20261113` (High, r6)
  - `factions-garrison-policy-independent-review-20261114` (Normal, r2)
  - `factions-khwarezm-makuria-prerequisites-4b5-20261113` (High, r2)
  - `factions-source25-two-site-commander-20261113` (High, r2)
  - `factions-two-core-startup-leaders-4b5-20261114` (High, r2)
  - `integration-manuel-carrier-source38-20261113` (High, r1)
  - `playable-faction-descriptions-1180-20261112` (High, r2)
- Backlog:
  - `faction-naming-standardization-v2` (High, r2)

**Map / geography**

- In progress:
  - `editor-load-current-paths` (Critical, r4)
  - `map-1180-castle-classification` (High, r3)
  - `map-1180-first-regions-ownership` (Critical, r21)
  - `map-calabria-western-sicily-contract` (High, r1)
  - `map-environment-placement-pilot` (High, r22)
  - `map-na-shape-repair-1180` (High, r4)
  - `map-old-world-duchy-density-matrix` (High, r1)
  - `map-old-world-duchy-density-review` (High, r1)
  - `map-old-world-physical-sequence` (High, r13)
  - `map-principal-anchors-and-samarra` (High, r1)
  - `map-region-layout-rebalance` (High, r20)
  - `map-scaled-build-testing` (Critical, r1)
  - `map-serres-gallipoli-district-contract` (High, r2)
  - `minimap-fog-of-war-20261111` (High, r6)
- Blocked:
  - `map-cold-start-successor-20261113` (Critical, r3)
  - `map-expanded-minimap-ui-fit-20261114` (High, r4)
  - `map-installed-control-identity` (High, r1)
  - `map-preflight69-acceptance-contract-20261114` (High, r2)
  - `map-startup-readiness-and-harbors-20261113` (Critical, r2)

**Release**

- In progress:
  - `integration-startup-current-owner70-20261114` (Critical, r1)
- Blocked:
  - `forge-interactive-workspace` (High, r5)
  - `integration-release-cloud-intake-20261113` (High, r5)
  - `integration-repair68-reviewed-branch-push-20261114` (Critical, r1)
  - `integration-selected-eligibility-owner-rejoin-20261113` (High, r1)
  - `integration-startup-main5f-source67-20261114` (Critical, r3)

**Runtime / QA**

- Blocked:
  - `assets-strategic-model-compatibility-20261113` (High, r3)
  - `campaign-start` (Critical, r6)
  - `installed650-isolated-native-qualification-20261113` (High, r7)
  - `minimum00dc-isolated-first-native-cycle-20261113` (High, r8)
- Backlog:
  - `runtime-asset-resolution-compatibility-20261112` (High, r1)

**Systems / integration**

- In progress:
  - `1180-unit-building-culture-religion-assignments-20261109` (High, r1)
  - `beta-troops-aragon-sweden-20261109` (High, r2)
  - `beta-troops-leon-navarre-20261109` (High, r1)
  - `campaign-1180-african-regional-defence-20261110` (High, r3)
  - `campaign-1180-all-settlement-starts-20261110` (Critical, r4)
  - `campaign-1180-authority-register-01` (High, r1)
  - `campaign-1180-english-public-order-20261110` (Critical, r4)
  - `campaign-1180-first-delivery` (Critical, r2)
  - `campaign-1180-partial-military-garrisons-20261110` (Critical, r3)
  - `campaign-beta-startup-blockers-20261109` (Critical, r2)
  - `campaign-files-events` (High, r33)
  - `faction-asset-assignment-20261102` (High, r4)
  - `faction-content-1180-matrix` (High, r2)
  - `mod-features-overnight-20261030` (High, r40)
- Blocked:
  - `assets-priority-three-castles-1180-20261112` (High, r1)
  - `assets-selected-beta-provider-closure-4b5-20261113` (High, r2)
  - `campaign-1180-all-playable-descriptions-20261112` (High, r2)
  - `campaign-durres-source25-held-component-20261113` (Normal, r6)
  - `campaign-mechanical-capital-contract-20261113` (High, r2)
  - `campaign-selected-receiver-planning-20261113` (High, r7)
  - `campaign-six-site-tier-plan-20261113` (High, r2)
  - `hre-m2ex-peace-contract-20261112` (High, r1)
  - `systems-selected-beta-startup-support-4b5-20261113` (Critical, r2)
  - `systems-selected-engine-fog-evidence-20261113` (High, r6)
  - `systems-teutonic-founding-capability-audit-20261114` (Normal, r4)
- Backlog:
  - `campaign-garrison-recovery-compatibility-20261112` (High, r2)
  - `campaign-garrison-upkeep-compatibility-20261112` (High, r1)
  - `dependency-gates` (High, r1)

Done rows are listed only in the JSON file.

## Faction registry index

Registry version 0.3.0: 366 records, `DLVA-0001` to `DLVA-0366`. Review status: 81 partial_review, 285 unreviewed_inherited. No record is certified as fully reviewed.

Each record has `id`, `name`, `region`, `classification`, `start_year`, `end_year` and `review_status`. Research detail, cautions and sources were withheld; take those from the repository registry files.

| Region | Records | Partially reviewed |
|---|---:|---:|
| Americas | 49 | 17 |
| Asia outside core map | 28 | 1 |
| Middle East and Central Asia | 28 | 6 |
| Central and Eastern Europe | 25 | 4 |
| Byzantium and Crusaders | 23 | 2 |
| Italy | 23 | 3 |
| Sub-Saharan Africa | 23 | 0 |
| France and Low Countries | 21 | 4 |
| Rus and steppe | 21 | 3 |
| Iberia | 20 | 10 |
| British Isles | 18 | 3 |
| Holy Roman Empire | 15 | 2 |
| North Africa | 15 | 1 |
| Scandinavia and Baltic | 14 | 1 |
| Caucasus | 13 | 1 |
| Colonial Americas | 12 | 5 |
| Southeast Asia | 6 | 6 |
| Oceania | 4 | 4 |
| South Asia | 2 | 2 |
| Australia | 1 | 1 |
| Central Europe | 1 | 1 |
| Central and South Asia | 1 | 1 |
| Inner Asia | 1 | 1 |
| Middle East and Persia | 1 | 1 |
| West Africa | 1 | 1 |
| **All** | **366** | **81** |

To look a faction up, search `faction_registry.items` in the JSON file by name, region or year range. Year ranges are approximate.
