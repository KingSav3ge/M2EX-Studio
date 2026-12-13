# Local map copies

Download Forge_Map_Companion.mjs from the Region map screen or copy ../scripts/Forge_Map_Companion.mjs from this skill into a user-selected working folder. It is original code with no external packages. Node 22.13+ is required. The helper runs locally only when invoked, with explicit selected paths. No listener, persistent credential, shell dispatch, installation or native editor/game launch is involved.

Use the exact comparison commit from the exported map changeset. Replace all example paths and COMMIT before invoking:

~~~text
node Forge_Map_Companion.mjs plan --changeset "change.json" --input "map_regions.tga" --regions "descr_regions.txt" --terrain "descr_terrain.txt" --baseline COMMIT --output-name review.json
node Forge_Map_Companion.mjs apply-copy --changeset "change.json" --input "map_regions.tga" --regions "descr_regions.txt" --terrain "descr_terrain.txt" --baseline COMMIT --output-name edited.tga
node Forge_Map_Companion.mjs rollback-copy --changeset "change.json" --input "outputs/map-changesets/edited.tga" --regions "descr_regions.txt" --terrain "descr_terrain.txt" --baseline COMMIT --output-name restored.tga
~~~

All new outputs stay next to the copied companion under outputs/map-changesets. Output names are simple basenames, not paths. Existing files are never replaced; choose fresh names for another operation. Plan checks the original raster and writes an exact diff/hash receipt. Apply-copy creates edited TGA bytes. Rollback-copy requires the exact edited raster and recreates original encoded bytes. Both definitions must match the export for every operation; changed definitions, stale rasters, wrong baselines, malformed/tampered envelopes, links and unsafe output names are refused.

This workflow does not write to the source library, install a map, update a pooled-asset binding or certify native engine loading. Do not run from the plugin cache, apply a conventional native path directly to a shared pool, broaden filesystem access or bypass an approval/denial. A direct library adapter still requires its validated current contract and final fingerprint.
