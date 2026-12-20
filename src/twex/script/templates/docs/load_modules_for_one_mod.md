# Load your modules only under your own mod

`script/modules` sits in the game folder, so every mod on the computer shares it. The stock `script/main.nut`
loads every file there, whatever mod is running. A module without a check of its own therefore also acts in other
people's mods. I've seen mine change unit ownership while another mod was running.

The safest fix is one check in `script/main.nut`. I haven't tested it in game yet.

Put this above `loadMods`:

```
local MY_MOD = "YOUR_MOD_FOLDER"
local function belongsHere(name) {
    if (name.indexof("modules.myprefix_") != 0) return true
    try { return ::game.modName() == MY_MOD } catch (e) { return true }
}
```

Then make this the first line inside the `foreach` in `loadMods`:

```
if (!belongsHere(name)) continue
```

- Give all your modules one prefix. Files without the prefix still load under every mod.
- An M2EX update can replace `script/main.nut`, so check for the change after each update.
- If you ship a module on its own, also keep a check inside it: `if (::game.modName() != MOD) return` at the start of each event handler.
