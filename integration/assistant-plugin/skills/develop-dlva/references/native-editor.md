# Personal native-file editor

Forge 0.6.0 provides originally authored browser-local Native and Region map editors. DLVA is its first project; another M2TW/M2EX target and comparison commit can be selected. The imported registry and board remain dated DLVA records. Open https://dlva-development-forge.ianbcam.chatgpt.site when the embedded App is unavailable.

Supported: existing EDU soldier count, health, morale and recruitment costs; descr_strat dates, years per turn and faction treasuries. Import a selected file, or explicitly paste a UTF-8 copy. Stage typed edits, inspect exact line diffs, Undo/Redo, and download original/edited files or dlva-editor-changeset/1 with hashes and reversible bytes. Payloads remain in browser memory and are not sent to the Forge API or D1.

File imports support UTF-8 with optional BOM and BOM-marked UTF-16LE, with consistent LF/CRLF. LFS pointers, malformed/oversized files, unsafe targets, unknown encodings and stale/tampered changesets are rejected. The comparison commit is user-supplied context, not verified provenance. Bounded checks do not prove all engine rules, compilation or playability.

The checkout's scripts/native-changeset.mjs supplies plan, apply-copy and rollback-copy with explicit changeset/input/baseline/output arguments. Only separately named new files are created; existing files are never overwritten. It checks hashes, allowed field edits and physical single-link inputs. No server, shell execution, credentials or native-editor process is involved.

Region map opens map_regions.tga, descr_regions.txt and descr_terrain.txt together. It supports bounded 24/32-bit raw/RLE TGA, dimension and RGB checks, top-left preview/inspection, individual ordinary-region pixel edits, exact diff, Undo/Redo and original/edited TGA or dlva-map-pixel-changeset/1 export. City, port, sea and cityless backdrop pixels are protected. Unknown colours or mismatched dimensions hold edited export. Limits are 36 MiB raster, 10 million pixels, 8,192 per side and 2 MiB per metadata file.

For map copy/rollback, use the map screen's Download map companion button and its commands, or copy this plugin's original scripts/Forge_Map_Companion.mjs into an explicit working folder. Read [map-companion.md](map-companion.md). It verifies the selected raster and both definitions, and writes only new staging copies beside itself. Do not execute it from the plugin cache or imply that hosted code reads Windows paths.

Pending: RTW, broad raster painting/generation, settlements/armies/ownership, buildings/factions, models/materials, imports/transfers and direct library saves. Installed editors are not embedded or replaced. Do not claim full parity.

The finalized physical source library is reported at C:/Modding/Medieval 2 Total War Modding. Before m2tw-shared-editor-assets/1 application, validate the owner's exact current adapter contract and final manifest fingerprint, retain source-scoped texture/skeleton/SPR bindings and preserve holds. A native-file changeset and a known root are not a library application grant. Coordinate DLVA native source changes with its existing owner; do not become a second writer.

Real DLVA .5 map import, preview, pixel staging, Undo/Redo and downloaded output hashes were qualified at e39441e0552e20cfdfa2eb29151af509b75e2e60; copy-only rollback restored original bytes exactly. This is historical editor-source evidence, not current native/game certification. Embedded rendering and native loading of edited exports remain separately unverified unless directly observed. Follow the final release report for live browser verification.
