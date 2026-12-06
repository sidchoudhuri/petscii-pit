# PETSCII PIT DEMO — Dev Log

A separate, standalone program (`petsciipitdemo`) built specifically for
unattended recording — the character explores, fights, and loots on its
own with no player input. Built on top of the same, unmodified game
engine as the real game; only the input source and a few pacing/flow
details differ.

## Initial Build
- Started from a full copy of the real game's engine (dungeon
  generation, combat, rendering, weapons, room names — all unchanged).
- Replaced the single point where the game reads a keypress with an AI
  decision routine. Everything downstream (movement, combat resolution,
  pickups, messages) is identical to the real game and doesn't know or
  care that the "keypress" came from logic instead of a person.
- AI priority order each turn: attack any adjacent monster; rest if hurt
  and safe; otherwise move toward the nearest room you haven't revealed
  yet, or the stairs once every room has been revealed.
- Death now auto-restarts (stats reset, fresh level generated) instead
  of showing the K/N/Q prompt and waiting for a keypress — the demo
  runs indefinitely.
- Pacing sped up across the board: the rest pause dropped from 4
  seconds to 1, the stairs-found pause from 2 seconds to 0.5, and the
  title-announcement pause similarly — short enough to still read on
  camera, not long enough to drag.
- Finding a second weapon no longer interrupts with a full-screen
  Y/N prompt — the AI automatically keeps whichever weapon has the
  higher attack bonus and shows a one-line message instead, so it never
  needs to clear or redraw the dungeon for this.

## Item-Seeking Fix
- The AI wasn't detouring for potions or treasure sitting elsewhere in
  a room it was already walking through — it only ever targeted room
  centers, with zero awareness of item locations.
- Fixed: before continuing toward its exploration target, the AI now
  checks whether the room it's currently standing in has a known,
  uncollected potion or treasure, and grabs it first if so.
- Later extended to also cover weapons, which weren't part of the
  original fix (see below).

## Anti-Oscillation Fix (first pass)
- Found and fixed a real bug where the AI would bounce back and forth
  between two tiles indefinitely, right from the start of a level. The
  greedy movement logic had no memory of which direction it had just
  moved, so if a room's actual exit wasn't in the straight-line
  direction toward the target, it would walk into a wall, take the only
  safe step backward, and then immediately try the same wall again the
  next turn — a stable infinite loop.
- Fixed by tracking the last move direction and excluding an immediate
  reversal of it, with a fallback that still allows reversing if truly
  boxed in on every other side (so it can back out of genuine dead
  ends rather than freezing).
- Verified with actual Python simulations of the exact decision logic
  before shipping, including a deliberately adversarial loop-shaped
  obstacle, not just reasoning about it.

## Real Crash Found and Fixed: Reserved-Word Variable Collision
- A variable named `IF9` caused a real syntax-error crash on real
  hardware. The C64 BASIC tokenizer only looks at the first two
  characters of a variable name — `IF9` and the reserved `IF` keyword
  are literally the same thing to it, so the line was being
  mis-tokenized as the `IF` keyword followed by a stray, meaningless
  character. Renamed to `FD`.
- This is the same underlying class of bug as an earlier one found in
  the main game (`FN$` colliding with the `FN` keyword).
- Importantly, the verification method used to check for this class of
  bug had a real gap: it only ever considered 1-2 character candidate
  names, so a 3-character variable like `IF9` was never even tested.
  The check has since been rebuilt to strip out string literals,
  comments, and label references, extract every real variable and
  array name regardless of length, and empirically confirm each one's
  actual tokenized bytes rather than just comparing names against each
  other. Both this program and the main game now pass that corrected,
  more thorough check with zero real collisions.

## Anti-Oscillation Fix (second pass) + Smarter Targeting
- The first anti-oscillation fix only prevented small, 2-cell bounces —
  larger loops (a wider cycle around an obstacle) could still trap it,
  and because the AI only ever re-evaluated its target once it exactly
  reached it, getting stuck on one hard-to-reach room meant it would
  never notice an easier, closer unexplored exit sitting right next to
  it along the way.
- Target selection is no longer arbitrary: the AI now picks the
  *nearest* unexplored room by simple distance, rather than whichever
  one happened to be found last in a loop.
- The stuck-timeout dropped from 40 turns to 15, and — the actual fix
  for ignoring nearby exits — hitting that timeout now blacklists the
  room it was struggling to reach and forces a genuine new target pick
  next turn, rather than just taking one random step and returning to
  the same difficult target. The blacklist isn't permanent — it only
  remembers the single most recent failure, so a room becomes
  available again as soon as something else fails instead, and it
  resets fresh every new level.
- The short-term movement-memory buffer grew from 4 recent positions to
  6, as a smaller, complementary defense against loops slightly larger
  than the original buffer could catch.
- Verified again with Python simulations, plus the corrected full
  variable-safety sweep, before shipping.

## Weapon-Seeking Added
- The item-seeking fix above only ever checked for potions and
  treasure, since that's what was originally reported — weapons use a
  different tile range and were never included. The AI would only pick
  one up by coincidence, if it happened to sit directly on the path
  toward wherever it was already headed; otherwise it walked past
  without detouring, which could look like active avoidance from the
  outside even though nothing was specifically steering away from it.
- Fixed by extending the same current-room item check to also include
  weapon tiles, with the same priority as potions and treasure.

## Engine Sync: Performance, Memory, and Art Carried Over From the Main Game
- Brought the demo up to date with a batch of under-the-hood work done on
  the real game, applied carefully rather than copy-pasted wholesale,
  since the demo's engine has diverged slightly from the main game in a
  couple of places (see below).
- The font now loads with a single fast block-copy instruction instead
  of a byte-by-byte loop, same as the main game.
- The dungeon-tracking arrays switched to a more memory-efficient number
  type, and the risky array-clearing trick the demo was also using
  between levels was replaced with a safer plain loop — both matching
  the main game's fix. Note: unlike the main game, the demo doesn't keep
  a third tracking array for fog-of-war; it already stores that
  information directly in memory instead of a BASIC array, so there was
  nothing to convert there.
- Fixed the same real bug the main game had: monsters (and in the
  demo's case, two separate reveal routines) could fail to actually
  draw on screen while still in the dark, before the AI "learns" Keen
  Eyes — fog-of-war itself was working, the monster just never got
  POKEd to the screen.
- Added the same hand-drawn custom glyphs as the main game for: potions,
  treasure/coins, the Golem (now on its own dedicated character slot
  instead of sharing one with a generic solid block), the Leech,
  Goblin, Guard, Imp, Cultist, and the stairs down.

## Instructions Screen Overflow Fix
- The instructions screen was scrolling one line too far and cutting
  off its first line. A stray blank-line `PRINT` ahead of the "find the
  stairs" line was pushing the whole screen past where it needed to be
  — removed.

## Music: "Dungeoneering"
- The demo now has the same background music as the main game:
  "Dungeoneering", an original 3-voice SID tune (drums, bouncing octave
  bass, lead melody and arpeggio). It loads from disk automatically at
  startup, so launching is still just LOAD"PETSCIIPITDEMO",8 and RUN.
- It starts once the first level has been built and runs on its own
  raster interrupt, so it keeps a steady tempo while the AI plays
  without changing any of the demo's pacing.
- Mixed quietly so sound effects stay easy to hear. Sound effects
  borrow the music's first voice and hand it back afterwards.
- M toggles the music and E toggles sound effects, same as the main
  game. The instructions screen lists both.

## Faster Level Generation
- Same speed-ups as the main game: clearing the dungeon arrays between
  levels is now done by a tiny machine-code helper bundled with the
  music instead of a BASIC loop. Unlike the main game, the demo also
  clears its fog-of-war memory this way, since it keeps fog-of-war in
  raw memory rather than a BASIC array.
- Corridor walls are placed while the corridors are dug, and treasure
  rooms/apothecaries are recorded as their contents are placed, instead
  of separate full-map scans afterwards.
- Same dungeons as before, just built faster: the shortcuts were
  checked against 5,000 sample dungeons and matched the old generator
  every time.

## Fight Music: "Assailing"
- Same as the main game: the music was reorganized into reusable
  patterns so two songs fit in less memory than one used to, and a
  short, scary fight theme, "Assailing", was added.
- It plays whenever a living monster is in the room with the character
  or the character is fighting one, kicking in as the room is entered
  or the first swing lands, before the monster acts.
- When the monster dies or the character leaves the room,
  "Dungeoneering" picks up exactly where it left off, and a new level
  always brings the dungeon music back.

## Engine Sync: Bug Fixes From the Main Game
- Fixed the character vanishing while fighting from a doorway: attacking
  into a room that hadn't been revealed yet redrew the whole room,
  including the doorway the character was standing in, and it stayed
  invisible until its next move.
- When the character's eyes adjust at Alley Rat, everything already
  revealed now lights up to its proper color (potions, treasure,
  stairs, weapons, monsters, and the character itself), not just the
  walls.
- The keyboard buffer is now cleared when a kill finishes, matching the
  main game.

## Redrawn Characters: Chest, Golem, Goblin, Imp
- Same new designs as the main game for the treasure chest, Golem,
  Goblin, and Imp, so both programs keep matching character sets.

## Engine Sync: PAL/NTSC, Music Timing, Loading Animation, HUD
- Same as the main game: PAL/NTSC detection picks the matching music,
  and the instructions screen shows the machine type.
- HP on the HUD shows current and max health.
- Music starts while the first level is built, waits silently once a
  level is ready, while resting, and after a fight, and comes back as
  the character moves on.
- The "PLEASE WAIT ..." dots animate through white and the greys, left
  to right, while each level is built, and the startup message appears
  while the music is still loading.

## Engine Sync: "Lamenting" and Music Moods
- Same as the main game: Lamenting plays while it's still dark (before
  Alley Rat) and when the character is near death (HP below a quarter of
  max), and Dungeoneering the rest of the time, each picking up where it
  left off.

## Engine Sync: Glyph Setup as DATA
- Same as the main game: the 11 custom glyphs are now one DATA line each
  (screen code, 8 bitmap bytes, name in a REM) written by a short READ
  loop instead of 88 POKEs. Same glyphs, smaller listing.

## Engine Sync: Integer Arrays
- Same as the main game: room and monster tables are integer arrays, and
  so is the AI's recent-steps trail. About 186 bytes more free memory.

## Engine Sync: Fewer IFs
- Same as the main game: faster square drawing, table-driven monster,
  weapon and title lookups, and a shorter Keen Eyes routine.
- The AI stops checking moves as soon as it has picked one.
- Program about 1.7KB smaller.

## Engine Sync: Instant HUD
- Same as the main game: the HUD and message line are each printed in one
  go, and only when they change.

## Engine Sync: Hot Routines First
- Same as the main game: most-used routines moved to the top and the
  program renumbered in steps of 10. The AI's move choice sits right
  after the main loop so it's found quickly every turn.

## Engine Sync: Wording
- The ambush message now reads "A MONSTER AMBUSHED YOU!"

## Engine Sync: Second SID Support
- Same as the main game: with a second SID at $D420 the music plays on
  it at full quality; with one SID, music and sound effects share it.
- Same "2SID" note on the instructions screen. Fixed volumes, no volume
  keys: two SIDs = music 3, sound effects 15; one SID = 9.

## AI Finds Doors
- The demo now reads the whole level layout. While the level is built it
  records every corridor, which rooms it joins and where its doors are.
- The AI picks the next room to go through, walks to that room's door
  and follows the corridor to the next room, instead of walking straight
  at the room it wants. It no longer gets stuck pacing in a room.
- Fixed the AI's step memory being overwritten by the corridor-wall
  reveal (`VY` is now `VQ` in the reveal).

## Engine Sync: Harder Monsters, Groups, Levels, Weapons and Pits
- Everything from the main game's update. The AI steps around a pit it
  has spotted and falls in when it hasn't, just like a player.
- Version number on the instructions screen's top line (V12), and the
  same "VOLUME" key-line prefix with two SIDs.

## Version 13: Animated Characters
- Same animated player and monsters as the game. The player stands
  still while the AI rests and at the start of each level.

## Version 14: Faster Demo
- The demo plays much faster: the AI remembers what it found in each
  room instead of searching the whole room every step, its "don't walk
  back" check is a few quick expressions instead of a 24-step loop, its
  route-following code sits right next to it, and the forced memory
  clean-up every 25 steps is gone. The AI makes exactly the same moves.
- The demo is renumbered in steps of 10 again (see roadmapdemo.md for
  where routines moved).

## Version 15: Loader
- The demo is started from the new title menu and goes straight to level
  1. Hold Q to return to the menu. About 2.3 KB of memory freed.
- V17: the demo starts the music itself on the way down to level 1 (the
  loader stops it before loading).
- Quitting the demo: press Q at any time (it now reads the key buffer as
  well as the held key, so a quick tap isn't missed); the music stops and
  it loads back to the title menu, like the glyph showcase.

## Version 19: Battle Screen
- The demo fights on the same big battle screen as the game, with
  lunges, damage numbers, HP bars and group counts.
- The AI never flees, and once a battle starts it keeps hitting the
  monster on screen until it's dead.
- The demo is now called DEMO on the disk, and quitting loads PETSCIIPIT.
- New title ladder from the game: Delver of the Depths at 300 XP, Skilled
  Skeeve at 500, Shadow Hand at 750. Delver brings Keen Eyes (3), room
  walls coloured by what the room holds; Skilled Skeeve brings Keen Eyes
  (4), seeing further down halls. The demo has no rune stones and no
  Glyph Lore, since it can't use them.
- Freed about 0.4 KB of memory (old unused notes removed, title check shared).
- Same battle-screen wipes as the game: a red flash and a wipe in the
  direction of the blow going in, and an eyelid shutter coming out.
- The demo's music starts straight on Lamenting.
- With two SIDs the music stays on the first chip and the effects use the second, like the game.
- Follows the SID configuration (music and effects on the chips chosen in the loader).
- Starts at the music and sound fx volumes set on the loader's SID screen.

## Version 21
- No changes to the demo itself; the disk is now licensed CC BY-NC-SA 4.0.

## Version 22
- Rooms light up at once (same level fill and room reveal as the game).
- I and C open on a separate screen, so coming back is instant.
- Red battle wipes, the same as the game.

## Version 23
- The demo keeps the plain attack (battle moves are for players).
- Fight wipes as in the game: the battle sweeps straight over the map, and
  leaving opens the map from the middle out. No red.

## Version 24
- No changes to the demo apart from the shared colour list moving by a few
  bytes (notes were added to it).

## Version 25
- The demo meets the new SERPENT from level 5 too.
- The demo program on the disk is crunched (about 2.4 KB smaller).

## V27: Denser Levels
- Same change as the game's endless pit: 6 to 8 rooms a level instead of
  5 to 7. The AI's room tables grew to fit the eighth room.
- Weapons roll their attack and special like the game's (the sword gets
  a crit chance); the AI still keeps whichever has the higher attack.

## V28: Charpentier the Mage
- Every 5th level has CHAR's shop, as in the game. The AI treats it like
  any unvisited room; when it walks in, CHAR's screen shows for about
  3 seconds with him pacing behind the counter.
- If the AI is below half health and has the coins, it buys a draught
  (DRINK UP, DELVER.) and one potion comes off his shelf.
- The shop's corridor never joins the stairs room in the demo, so the AI
  can't step on the stairs on its way there.
- The title has a new line, A - ENTER THE ARENA; nothing else changed
  for the demo.

## Version 30
- The thief now meets teleportation circles and hidden doors from level 10,
  and uses a circle when it's the only way to the stairs.
