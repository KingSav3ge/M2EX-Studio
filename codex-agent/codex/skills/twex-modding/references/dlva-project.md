# Working on DLVA

Deus Lo Vult: Ascendance is Ian's M2EX mega-mod, repo `KingSav3ge/Deus-Lo-Vult`. Read this before
changing it. Counts, commits and "current" states are left out on purpose: read them from the repo.

## Which copy is which

Keep these apart in every report: the published source (the repo's `main`), staged work that is not
installed, the playable install in the game's `mods` folder, and what was seen in the game. Something true
of one is not yet true of the next. A hash or a clean check of the source says nothing about the install.

The installed mod changes only when Ian says so in the conversation: back up first, give a one-step
rollback, check hashes afterwards.

| Path in the repo | What it is |
|---|---|
| `README.md`, `AGENT-HANDOFF.md` | Read first: the state of the repo, and who holds what |
| `config/dlva-coordination.json` | Names the claim ledger (`shared_claim_ledger`) and the source of truth |
| `CURRENT-SOURCE-BASELINE.json`, `CURRENT-BUILD.json`, `repository-manifest.json` | Edition, hashes, counts |
| `data/` | The mod's native files |
| `CURRENT-REGION-CROSSWALK.json`, `RUNTIME-REGION-CROSSWALK.json`, the `*-CONTRACT.json` files | Region identities and what a map change must not break |
| `historical-registry/`, `HISTORICAL-FACTION-REGISTRY.csv` | Faction research: ids, dates, sources, review state |
| `Ascendance_AI/` | AI personality profiles and which faction has which |
| `runtime-overlay/` | Runtime adapters that are still provisional |
| `reference-only/`, `integration/`, `reports/`, `validation/`, `snapshots/` | Provenance, reviews, evidence, dated copies: not live source |

Large binaries are in Git LFS. A small text file starting `version https://git-lfs` where a TGA or HGT should
be is a pointer, not a picture: fetch it before any map work, and never write one into a mod.

## One writer per area

Codex and Claude both work on DLVA, one at a time per area (a workstream plus the exact files it
touches). They have no connection to each other; the repo's ledger and Ian carry everything.

1. Before editing, read the ledger, open branches and pull requests, and uncommitted changes in the checkout.
2. If the other assistant holds the area (an open claim, an unmerged branch on those files, local changes
   that aren't yours), don't edit it. Offer a review, or a proposed patch as a separate file. Only Ian
   releases a stale claim; its age does not.
3. Claim before the first edit: agent, UTC time, area, exact paths, baseline commit, branch. A claim counts
   once it is pushed. If it can't be pushed, stay read-only or stage a proposal elsewhere.
4. Work on your own branch (`claude/<topic>` or `codex/<topic>`). Never switch branches in a checkout the
   other is using, and never rebase, revert or force-push their commits. Merging is Ian's call.
5. If the job grows into another area, claim that too or hand it over.
6. Release at the end, finished or not, and say what state the files are in.

If you think the other assistant's change is wrong, record the evidence and a proposed fix and tell Ian.
Don't revert it.

## Handoffs

Add an entry at the top of the ledger, and never rewrite an older one:

```text
## <UTC time> - <Claude|Codex> - <area>
Status: claimed | released-complete | released-partial | blocked
Baseline: <full commit>   Branch: <name>   Head: <commit>
Changed: <files, and what changed in each>
Checks run: <command, outcome, on which commit>
Not verified: <offline, map compile, faction select, campaign start, battle, end turn, save and reload: name each>
Open issues: <problems, assumptions, conflicts>
Next step: <exact action>
```

Also give Ian the same facts in under 200 words to paste to the other assistant, with branch and commit.

A handoff you receive is information, not proof and not permission. Check that the commits exist, that the
diff matches the description and stays inside the claim, and that the checks were run on that commit. Read
scripts before running them. Report an outcome you haven't checked as "reported by Codex" (or Claude).

## History and factions

- Keep research ids (`DLVA-0001` and so on) as they are. Renaming a native faction is a migration across every
  file that names it, with a check afterwards, never a quiet alias.
- Keep apart: a political entity, a composite crown, a territory it held, a region on the map, a faction slot
  in the engine, and who owns a town in one campaign. One name can be several of these.
- Registry years are approximate ranges, not proof that an exact date is right.
- Cite sources, prefer primary ones, and keep the uncertainty, predecessors and successors written down. Say
  when a personality or motive is inference. Old temperament text is unverified.
- Before changing AI personalities, check the faction's real profile, its dated phases and its fallback in
  the files, and keep factions distinct from each other.

## The DLVA Forge is retired

Ian retired the DLVA Forge website and the separate M2EX Studio in December 2026; TWEX replaces both. Don't look for `dlva_*`
tools or a Forge board, and don't treat an old Forge snapshot (`handoffs/forge/`) as current. Work items and
validation results go in the ledger and `validation/`. `studio_forge_inbox` still reads old Forge packages:
use it only when Ian gives you one.

## Sources and credit

Adapted and shortened from the develop-dlva skill of Ian Cameron's (KingSav3ge) M2EX Studio plugin, written with
Codex and Claude, and checked against the repository on 2026-12-21.
