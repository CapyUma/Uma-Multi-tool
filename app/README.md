# Uma Multi-tool

Turns trained umas into the horse JSON of the umalator (https://alpha123.github.io/uma-tools/umalator-global/),
so builds don't have to be typed in by hand.

## Requirements

On this computer:

| | needed for |
|---|---|
| **Hachimi Edge** with the **horseACT** plugin (both in the game folder) | horseACT writes `veterans.json`, the saved list of your veterans, and the race replays. Without it there are no saved veterans |
| **UmaLadder Companion** (app, running while you play) | the career in progress, its skill hints and skill points, finished-career logs, what inspiration really gave. Without it there are no careers in progress and no career records |
| **Python 3** with the **websocket-client** package (`pip install websocket-client`) | running the app; the package is for the simulations |
| **Microsoft Edge** | runs the umalator websites in a hidden private window for the simulations, without your account; its temporary data is deleted afterwards |
| the game's own `master.mdb` (optional) | newest spark and affinity tables, characters and support cards; without it the copy in `data` is used |

Websites (internet connection):

| | needed for |
|---|---|
| **alpha123's umalator** (https://alpha123.github.io/uma-tools/umalator-global/) | Compare, Stamina, Stat Marginal Gains, L/SP, auto build, umalator links |
| **Kachi Dev's umalator** (https://kachi-dev.github.io/uma-tools/umalator-global/) | survival rates and cross-checks |
| **Hakuraku** (https://hakuraku.moe) | CM Skill Analyzer, CM Build Analyzer, activation and win rates; friend codes when uma.moe can't be used or lists nothing |
| **uma.moe** (https://uma.moe/database) | Parent search tab and friend code search; needs your own free API key |
| **Umamusume DB** (https://uma.pure-db.com) and **ChronoGenesis** (https://chronogenesis.net) | optional: opened in your browser for friend codes not found above |
| **GameTora** (https://gametora.com) | new umas, skills, CMs, racetracks and evolutions, when you press the update button (see *New umas and skills*) or run `tools\update_cm_data.py`; only the lists of CMs and Leagues of Heroes with **Check dates**, and now and then by itself (see *CM and LOH times*) |
| **GitHub** (https://github.com, files of both umalators) | same button: what the umalators can simulate |

Umas are named as on https://gametora.com/umamusume/characters: *Tokai Teio*, *Tokai Teio (Anime Collab)* (`data\outfit_names.json`).

### CM and LOH times

Next to the race conditions the app shows when the selected CM is on the global server, in your computer's time zone:

* **before it**: a countdown to round 1, with its date and time,
* **while it runs**: the date of round 1 and a countdown to the final, then how long the final is still open,
* **after it**: the date of round 1 and the date the final was released (not the day it ends),
* *Round 1 not announced yet* if no global date is known.

The start GameTora lists is the start of **round 1**, not of the registration (checked against the times of saved races of CM11 to CM23: every race of the first day was run within 24
hours after it). A CM lasts six days, and its final is released five days after the start of round 1.

**Check dates** (right end of the Conditions row, always there) reads the dates of all Champions Meetings and Leagues of Heroes of the global server at once and lists the ones to come. It reads two sources:

* **GameTora**: all CMs and LOHs so far;
* the **official news** of the game (the feed behind https://umamusume.com/news/, its last 100 posts): announces a CM about two weeks ahead, usually before GameTora has it. The app reads the date and race conditions out of the text of the post. Where both know something, the news
  counts. The feed is made for the website and can change; if one source can't be read, the other one is used and a message says so.

The app also does this by itself, after it is opened and while it stays open: once an hour while no CM is ahead, else once a day (every 10 minutes if there was no connection). New times, racecourses and conditions replace the ones of the Japanese server in `data\cm_list.json` and
`data\loh_list.json` and are used at once, unless you changed the conditions by hand; a running simulation is waited for.

### CM or LOH

**CM** / **LOH** next to the number switches between Champions Meetings and **Leagues of Heroes**: in the Race row, the CM Skill Analyzer, the CM Build Analyzer and Parent search. It is one setting, like the number: changing it in one place changes it everywhere. CM is the default; the app
remembers the last number of each, and what was chosen when it was closed. LOH 1 to 17 are those of the Japanese server from GameTora (`(JP)`) until global announces its own.

* Weather, ground and mood are random in every LOH race. The preset enters Sunny and Firm; changing them doesn't count as changed.
* An LOH has no rounds: the app shows when it starts and ends. For one announced without an end, the length it had in Japan is used.
* Hakuraku has no LOH data yet, so win rates, samples and Parent search don't work for LOH; the app says so. If Hakuraku adds LOHs the way it lists CMs (`loh1`), they are found without a change. Simulations work as for CMs.
* No LOH had been announced in the official news when this was made (2026-12-26). The app expects such a post to be written like those about CMs (`read_post` in `data_update.py`).
* In the code an LOH is event number 1000 + its number (`vc.LOH`, `event_tag`, `App.cm_id`).

### New umas and skills

When an uma in the list (or a parent or grandparent of it) has an outfit, skill or skill hint the app's lists don't have, an orange bar appears at the very top with the button
**Update skill, uma and CM lists from GameTora**. It downloads the lists again (`data_update.py`, a few seconds) and uses them without a restart. A message says what was
updated and what is still unknown. Each source is replaced only if all of its files arrived, can be read and still have at least 97% of the known entries; otherwise its old lists stay.

* **Global server first.** Umas and skills only the Japanese server has are kept apart in `data\gametora_extra.json` (names are fan translations). They are listed nowhere, except on
  a loaded uma that has them.
* **Not in the umalator yet.** New umas are often on GameTora before the umalator has them. One unknown skill makes the umalator ignore the whole link and an unknown outfit makes it hang, so
  the app leaves them out of simulations and links and says so in a hint. The planner shows *not in umalator* for such a skill. The bar stays until the umalator has them and you update again.

## Setting up on a new computer

The same steps, easier to read: **Set Up Instructions.pdf**, next to the `app` folder. What the app can do, with pictures: **User Guide.pdf**, in the same place.

The program's folder has only a few things in it: **Start Uma Multi-tool.pyw**, **Set Up Instructions.pdf**, **User Guide.pdf** and **`app`** (the program, this README, `data`, `tools`, and
`output` with everything the app saves). `output`, `data` and `tools` in this README are the ones inside `app`. Keep the start file next to `app`; for an icon elsewhere, make a shortcut to it.
The app's picture is `data\icon.ico`. Windows can't show it on the start file itself (all `.pyw` files share Python's), but on a shortcut: Properties, Change Icon.

For a Windows 10 / 11 computer with only the game (Steam, Global) installed and an internet connection. Steps 1 to 3 are enough to open the app and use the
analyzers and the inheritance calculator; step 4 adds your saved veterans, step 5 your careers in progress.

**1. Copy the folder.** Put the whole `Uma Multi-tool` folder anywhere you can write to, e.g. `Documents` (not `Program Files`). If it came as a zip, extract it
first: it doesn't work from inside the zip. `app\output` isn't needed, the app makes a new one.

**2. Install Python 3.14.**
1. Get the *Python install manager* from https://www.python.org/downloads/ (or the Microsoft Store) and install it.
2. Open **PowerShell** from the Start menu and run these two lines, one after the other (if it asks something, the suggested answer is fine):

   ```
   py install 3.14
   py -3.14 -m pip install websocket-client
   ```

   Nothing else has to be installed for Python. Without the second line the app opens, but simulations fail.

**3. Start it.** Double-click **Start Uma Multi-tool.pyw** (Python icon). If Windows warns about an unknown publisher, choose *More info*, then *Run anyway*.
The list is empty and says in red that `veterans.json` wasn't found: that is normal until step 4. Simulations run in Microsoft Edge, which is part of Windows
(if it was removed: https://www.microsoft.com/edge).

**4. Saved veterans: Hachimi Edge and horseACT.** These change files in the game folder. **Hachimi's own site says it is against the game's terms of service: using it is
at your own risk.** Only use the official downloads, since plugins run with full access to the computer.
1. Close the game. Open its folder: Steam > right-click the game > *Manage* > *Browse local files*.
2. Download `hachimi_installer.exe` from https://github.com/kairusds/Hachimi-Edge/releases and run it from outside the game folder. Choose the **Global** Steam
   version, check that the folder is the one from 1, and press **Install**. If it asks to turn on *DotLocal DLL redirection*, press OK and **restart** the computer.
   (Guide: https://hachimi.noccu.art/docs/hachimi/installing-windows)
3. Start the game once, finish Hachimi's first-time setup, and close the game. The game folder now has a `hachimi` folder.
4. Download `horseACT.dll` from https://github.com/ayaliz/horseACT/releases/latest and put it in the game folder, next to `UmamusumePrettyDerby.exe`.
5. Open `hachimi\config.json` with Notepad, find `load_libraries` and change it to `"load_libraries": ["horseACT.dll"],` (keep other plugins that are listed,
   separated by commas). Save it.
6. Start the game and log in. horseACT then saves `Documents\Saved races\veterans.json` by itself. In the Multi-tool press **Refresh list**; if the file is
   somewhere else (e.g. Documents is in OneDrive), press **Select veterans...** and choose it.

A game update can undo step 2: if the game doesn't start or `veterans.json` isn't updated any more, run the installer again.

**5. Careers in progress: UmaLadder Companion.** Download the `..._x64-setup.exe` of the newest version from https://github.com/Acrith/umaladder-companion-releases/releases and run it
(*More info* > *Run anyway* if Windows warns). On its first start it asks for an upload token: sign in with Discord on https://training.umaladder.moe, open **API tokens**, create one and paste it.
Note that it uploads your training runs to that site. Keep it running while you play; the dot at the top of the Multi-tool turns green. (Guide: https://training.umaladder.moe/guide)

**6. Optional: uma.moe key** (free) for the Parent search tab and friend code searches: sign in on https://uma.moe with Google or Discord, open https://uma.moe/settings, section **API Keys**, create a key and copy it. In the app: Parent search or Inheritance tab > **uma.moe key...**, paste it and press **Save**. A saved key only works for the Windows account it was saved with, so enter it again on a new computer.

**If something doesn't work**

| | |
|---|---|
| Nothing happens, or Windows can't find `pyw` | Python isn't installed: step 2. Then start it again. If the .pyw file opens in another program, right-click it > *Open with* > Python |
| `py` isn't recognized or opens the Store | Close and open PowerShell again; else Windows Settings > *Manage app execution aliases* > turn on the Python ones |
| "No module named 'websocket'" | the second line of step 2 |
| "Microsoft Edge not found" | install Edge at its normal place |
| A "Could not start" message | the details are in it, or in `error_log.txt` in the `app` folder |

## Sources (only read, never changed)

| source | where |
|---|---|
| Saved veterans | `Documents\Saved races\veterans.json` by default; **Select veterans...** in the window (or `--veterans`) to use another |
| UmaLadder Companion, finished careers | `%APPDATA%\moe.umaladder.companion\careers\*.veteran.json` |
| UmaLadder Companion, career logs (also the run **in progress**) | `...\careers\*.jsonl` (live) / `*.jsonl.gz` (finished) |

## Window

Double-click **Start Uma Multi-tool.pyw**. All umas are listed with in-game rank (e.g. SS, UG5, UF3),
score, stats, **Skill SP** (total base SP cost of all bought skills before hint / Fast Learner discounts; a gold or ◎ skill includes its white or ○ skill, an evolved skill counts as its gold skill, and the own unique skill is not counted), style, aptitudes (for the selected course's distance and surface, and for the style in the Style column; they update when the course changes), skill count and date. Careers in progress
have no rank yet. The **Label** column shows the build label (e.g. C23A1.0, C23FrPa). The game's veteran memos and favorite
icons aren't in veterans.json or the UmaLadder data (the server sends them separately), so labels are typed in: select an
uma and press **Edit label...** or double-click its Label cell (empty = remove). Labels are kept in `output\labels.json`
by veteran id, so they survive restarts, and a veteran listed from both veterans.json and UmaLadder shares one label. If
veterans.json ever has a `name`, it is shown when there's no typed label. The app reads only veterans.json and the
UmaLadder companion's data, never CM screenshots or race files.

**Guides:** **User guide** and **Set up guide** (Race row, right) open the two PDFs. They are looked for next to the `app` folder. In a fresh copy of the program a **welcome window** offers both at the first start:
it appears if there is a file `data\first_start`, which is deleted then (so it comes once).

**Top bar:**
* The top bar shows how many veterans `veterans.json` has and when it was last **updated** (saved). If it is saved again
  while the window is open, the text turns orange and asks you to press **Refresh list**.
  A veteran that can't be read is left out and counted there (*1 unreadable*, orange); the others are still listed.
* **Select veterans...** picks the `veterans.json` the horseACT plugin saves, if it isn't in `Documents\Saved races`
  (e.g. on another PC or for a new user). The choice is kept in `output\gui_settings.json`. Next to the button it
  says which file is read and how many veterans it has, or in red that it wasn't found. The file is only read.
* **UmaLadder Companion indicator** (checked every 10 s): green **working** = the app is running, so live runs
  are read; orange **offline** = installed but not running (start it to see the career in progress); red **not
  installed** = needed for careers in progress and career logs. "Installed" means the program is found in Program
  Files / AppData or listed in Windows' installed apps (read only).

The list shows:
* careers not yet finished are listed first (yellow); "IN PROGRESS" means updated in the last 3 hours. They refresh every few seconds while you play;
* **saved parents** (pink) of other trainers, see [Saved parents](#saved-parents);
* veterans follow, newest first. The list has always-visible scroll bars (vertical and horizontal) to drag through it.
* veterans with the **Independent Learner** epithet (careers finished with Independent Training, title id 394) have the status
  "Independent Trainer" and otherwise look and work like the others, e.g. as parents. Tick **Hide Independent
  Trainers** (top right) to leave them out of the list; the choice is remembered. Test builds made from them stay listed.

The window has the uma list at the top, the skill planner below it, and the buttons along the bottom. Select an uma
and press **Copy JSON** (or double-click the row), then paste it into the umalator. Use Search to filter
by name, rank or score. Mood (default 2 = Great, in the Conditions row next to Time) goes into the JSON.

### Running style menus

Each tab (Skill planner, Compare, Stamina, Stat Marginal Gains) has a **Style** menu: Runaway, Front, Pace, Late, End.
It switches to the uma's own style whenever another uma is selected (Runaway if it has the Runaway skill), and can be
changed by hand to simulate the uma in another style. The style aptitude used is the uma's aptitude for that style
(Runaway uses Front's). The Skill planner's style is also used by Copy JSON / Open in umalator / Copy link and L/SP.

Wherever Uma 1 or Uma 2 is shown (Compare, Inheritance, next to Auto build, the Stamina tab's debuffer), its status in the uma list comes first, e.g. `veteran: Tokai Teio`,
`test build 2: Oguri Cap`, `CM24 Pc Narita Brian (BLAZE) Sample 1.1` or `Replay Fr Kitasan Black (New Year) (Trainer Name)`, then its label.

In the **Compare** tab, Uma 1 and Uma 2 each have their own Style menu and **Dist / Surf / Style apt** aptitude menus. They
are filled from the uma (for the selected race) when it is set as Uma 1 / Uma 2, and can then be edited. Changing the
style sets the style aptitude to the uma's own for that style. **Reset** puts them back to the uma's values.

### Editable stats

The **Compare** (for Uma 1 and Uma 2), **Stamina** and **Stat Marginal Gains** tabs have **Stats** boxes (Spd, Sta, Pow,
Gut, Wit). They are filled with the uma's stats when another uma is selected (in Compare: when it is set as Uma 1 / Uma 2)
and can be typed over (1-2000) to try other values. **Reset** puts back the uma's stats. In Stat Marginal Gains,
the stat gain (+N or +N real) is added on top of the typed stats.

### Auto build

**Auto build (best vs Uma 2)** (skill planner, needs a career in progress or a test build, and Uma 2 set in the Compare
tab) makes a new test build with skills chosen for the most length against Uma 2. Ticked skills are always kept.
The menu next to it chooses the activation rate method (see *Activation rate methods* below; default **Hakuraku activation rate / Umalator
activation rate**), or **Don't use activation rates**. The choice is kept in `output\gui_settings.json`. This menu is separate from the planner's
Coefficients menu.

How it works (alpha123 umalator): one Skill table run with the skills chosen so far counted as bought gives every
learnable skill's gain; the 3 best by L/SP (one per skill group, at most 40 % of the SP left per round) are added and the
table is run again, since skills overlap. Below 400 SP left it spends the rest for the most total length (a small
knapsack) instead of L/SP, so SP is not left unspent. At the end it compares the build (and the ticked skills alone)
with Uma 2. × debuff removals are not chosen. It takes about a minute.

A round ends early and the table is run again:
* when a skill with **1.5 % or more recovery** was bought: recovery is worth a lot until the stamina suffices, then little;
* when a gold, ◎ or evolved skill was wanted but a skill it needs (not bought yet) has a **higher L/SP**: only that one is bought. The higher
  one then has to be worth its extra SP in the next table, so a gold skill isn't bought when only its white skill is worth it.

These rules are for the auto build (and the L/SP estimate); ticking by hand is not restricted.

### Activation rate methods

A skill's simulated gain is multiplied by a coefficient. Both menus (auto build, and the planner's Coefficients) offer:

| method | coefficient |
|---|---|
| **Hakuraku activation rate / Umalator activation rate** (default) | the two divided, at most 1: the average gain when the skill does activate in the umalator x how often it activates in real races |
| **Hakuraku / Umalator activation rate + win rate when not picked** | the same, and L/SP is added for the win rate without the skill (below) |
| **Umalator activation rates**, **Hakuraku activation rates**, **Square root of Hakuraku activation rates** | that rate |

A skill without a Hakuraku rate (too few entries) counts as 1. The umalator's rate is the share of simulated races in which the skill activated. The website
doesn't show it: the app counts it inside the site's own simulation, whose results stay the same. The umalator's Skill table never
lets skills fail their wit check (whatever *Wit checks for skills* says), so most skills show 100% there; Compare and a veteran's skill values do include it.

**Win rate when not picked**: L/SP added = 1 x -((win rate without the skill - average win rate) / average win rate) x estimated L/SP of the current
build. A skill whose absence goes with a low win rate gets more, one that is no loss gets less. Shown as `*0.92 (+0.0014 L/SP)`. The win rates are those of the
CM Build Analyzer for this uma, style and CM (having the gold skill counts as having its white one; empty with fewer than 5 players without it).
Choosing the method reads them if there are none yet (or if the saved copy is from before skills were kept) and never updates them by itself (*Import Hakuraku* in the
CM Build Analyzer does). It also estimates the build's L/SP if that wasn't done for it yet. For CMs without a UmaLog it is unavailable. Another uma, style or CM: choose it again, or
press Calculate L/SP or Auto build.

### Special rules for some skills

**Risky Business, Nothing Ventured, It's All or Nothing (its evolved version), only on Kachi Dev.** They cost a little HP, but Kachi Dev's umalator drains all of it when
they activate, so survival there drops to about zero. Whenever something goes to Kachi Dev (Compare, Stamina, the L/SP estimate's survival check, *Open in Kachi Dev*) they are left out and the real stamina is lowered by 2% instead:
1000 becomes 980. Past 1200 only half of a stat is real, so 3000 (2100 real) becomes 2916 (2058 real). A hint next to the pointer says so.
The alpha123 umalator simulates them as they are, and Copy JSON is unchanged.

**Front and Runaway: Dodging Danger combo.** *Dodging Danger + Prudent Positioning*, or *Dodging Danger + Ignited Spirit WIT*, can give a front runner a big early
lead: these skills change lanes early in the race and moving lanes there adds speed. The umalator has no lanes and gives all three no length; as far as we
know only Hakuraku simulates them. What is known about them:
* one without the combo isn't worth buying, and neither are Prudent Positioning and Ignited Spirit WIT together;
* their gold versions usually aren't worth it, unless an evolved version has other effects;
* it works poorly on a few tracks where the first corner comes soon after the start. The win rates below show that by themselves.

Rule: if at least **25%** of the CM's umas of this character and style have the white Dodging Danger, those **without** it win at least **5% less** than the average
(relative), and a combo can be learned, auto build buys the **cheapest** combo first (a part already owned or ticked is free). Their coefficient shows **recommended combo**.
Otherwise auto build buys none of the three or their gold versions for these styles. Evolved versions are valued like any skill.

**Front and Runaway: Concentration.** The umalator underestimates its length for front runners. Rule: if more than **40%** have it (an evolved version counts, since it needs
Concentration) and those without it win at least **1% less** than the average (relative), auto build buys it first, with Focus. Its coefficient shows **recommended**. In CM23 (Front) it holds for
Silence Suzuka, Mihono Bourbon (Valentine) and Ines Fujin (Valentine), whose own evolved versions 81 to 88% of them have.

For both: the numbers are those of the CM Build Analyzer for this character, style and CM; auto build, Calculate L/SP and the L/SP estimate read them if there are none yet (up to
1.5 minutes, once) and never update them. For a CM without a UmaLog the rules are off. A recommended skill counts with coefficient 1 in L/SP. What doesn't fit in the SP is skipped.
Ticking by hand is not restricted.

Where these numbers come from: they were set with the player's own CM16 to CM23 aces (built nearest to the CM, all aptitudes A or S) and the UmaLogs of their character, style
and CM. The front runner combinations with a Dodging Danger combo or Concentration pass, for example Copano Rickey in CM22 (33% have Dodging Danger, 9.5% fewer wins
without; 49% have Concentration, 4.8% fewer wins without). A difference of a few percent is within chance, so for Concentration the usage decides more than the win rate.
Pace umas are not covered: hardly any have these skills in the UmaLogs (El Condor Pasa in CM21: 12% Concentration; Taiki Shuttle in CM16: 0.5% Dodging Danger).

**These rules are conservative** in the usage rates and win rate differences they ask for, so auto build may pick these skills less often than a player would. Where a
rule doesn't hold you can still tick the skills yourself: ticked skills are kept.

**If Kachi Dev fails** (site down, its simulator crashes, or no progress for a minute; longer with many races), it is skipped and the umalator's results are shown as usual, with the reason. The L/SP estimate
then goes on without the survival rate. Kachi Dev is older than the game: outfits and skills it doesn't have, or that crash it (`KACHI_CRASH` in `uma_multitool.py`), are left out of its run.

Why Kachi Dev is still used: the alpha123 umalator's own races also show whether an uma runs out of HP, but that rate isn't consistent with Kachi Dev's. For Pace it is within
a few points; for front runners with Spot Struggle on it was 7 to 29 points lower (without Spot Struggle: the same), as the two simulate its HP cost differently.

### Sample veterans (builds of other players)

The row above the uma list draws random umas that other players used in the CM of the Race row, from hakuraku.moe UmaLogs, and puts them at the top of the
veteran list (blue), with the status `CM24 Pc Narita Brian (BLAZE) Sample 1.2` (Rw Runaway, Fr Front, Pc Pace, Ls Late, Ec End). They have their stats, skills and aptitudes, so they work
like veterans: Copy JSON, Compare (e.g. as Uma 2), Stamina, Create test build.
* The number at the end is the build code: 1.2 is the second uma of the first draw. It stays with the saved sample. A new draw gets the highest number so far + 1.
* **Draw samples (CM..)** is grey until every ticked filter is filled in. **Number**: 10 by default, at most 200.
* **Filter by character** (type part of the name, one entry per outfit), **Filter by style** and **Filter by individual win rate** (10% or more) are on by default; unticked ones are grey and not used.
  Clicking an uma in the list (or moving to it with the arrow keys) fills in its character and style, each only if its filter is ticked.
* Individual win rate = team win rate x the uma's share of its team's wins. The filter uses it with the debuffer penalty of the CM Build Analyzer (/ 1.5 with one debuffer or sacrificial runaway in the team, / 3 with two; x 8/9 with one inactive teammate, x 7/9 with two).
* The default **label** has the individual win rate without that penalty and the team win rate, of the team the uma was drawn with. **Edit label...** changes it, empty = default again.
* **Clear samples** empties the list of samples; they also go when the app closes. Drawing again adds others to them.
* **Saved samples...**: every draw is kept as a set in `output\saved_samples.json`. There you can label or delete samples, and add single ones or whole sets to the veteran list again.
  The four **CM24 guide** sets (the best four builds of each style, 16 in all) come with the app (`data\guide_samples.json`) and are added there once, at the first start; deleted ones don't come back. If a new version of the app has newer sets, they take the place
  of the old ones, except where you changed an uma's label. The builds are the ones in the CM24 guide: teammates can be strong too, so their individual win rates vary.
  In a fresh copy of the program they are also in the veteran list at the very first start, with CM24 as the race. After that they are only in Saved samples.

How they are drawn: 12 pages of 100 teams, spread from the best to the worst team (all if there are fewer; up to 40 if too few umas pass the filters), so the first draw for a choice can take
up to half a minute. Every player gives one uma before anyone gives a second one. With the style filter off and the win rate filter off, debuffers can be drawn too (their label says so).
Only the aptitudes for the CM's distance, surface and the uma's style are published; the others are the outfit's own. The sparks aren't shown, so samples can't be used as parents.

**Import from replay: Choose replays...** reads one or more race replays saved by Horse ACT (e.g. in `Documents\Saved races`; the files are only read) and adds the runners of each race as
samples, with the status `Replay Pc Narita Brian (BLAZE) (Trainer Name)` and the label `<trainer> (1st)` (finishing place). Each race is a set in Saved samples too; a race that is already saved isn't
saved twice. Stats are without the race's mood bonus, all ten aptitudes are the uma's real ones, and there are no win rates. All runners with an outfit are imported, also NPC bosses of Legend races;
generic NPCs (most opponents in careers) have no outfit the umalator knows and are left out, which the text at the bottom says.

**Import umalator JSON...** adds an uma copied with the export / copy button of an umalator (alpha123's or Kachi Dev's): paste the JSON or open a file with it; several umas in one text work too. If such a JSON is in the clipboard, it is filled in.
Status `JSON Pc Narita Brian (BLAZE)`, label *from JSON*, also a set in Saved samples (the same uma isn't saved twice). The JSON has the aptitudes for one race only: they are taken for the distance and surface of the Race row, the others are the outfit's own.
It has no sparks, score or win rates. Skills the app doesn't know are left out, with a message. The app's own **Copy JSON** gives the same format.

### Default test umas

Three Nice Natures come with the app (`data\test_umas.json`), at the very bottom of the list with the status *Default test uma*. **No Debuff** is Uma 2 in the Compare tab when the app starts;
**Stamina Debuffer** and **Velocity Debuffer** bring a full set of debuffs of their kind. They aren't counted among your umas. Their labels can be changed; an empty label brings the default one back.

* All: Late Surger, S on every distance and A on every other aptitude, about 1500 speed and 1200 in the other stats, all ending in 3, score exactly 33333 (`score.py`, see *Rank score*). The debuffers have 1533 speed and 1233 in the rest.
* No Debuff has no skill that affects opponents, so it doesn't distort a comparison.
* Skills of No Debuff: three gold recoveries that work on every track (Swinging Maestro, Breath of Fresh Air, Relax), so that they have stamina to spare even on 3200 m and stamina debuffs don't look far too good against them; Fast & Furious, her evolved skills, then the highest L/SP over eight very different CMs (1200 to 3200 m,
  turf and dirt, both directions). Apart from her evolved skills and the debuffs, nothing depends on one distance, direction, ground or season, so she does decently on all tracks. Uniques and evolved skills that aren't hers were not allowed.
* Debuffs: Stamina Debuffer has Subdued and Flustered for all four styles, All-Seeing Eyes, Mystifying Murmur and the inherited Adventure of 564. Velocity Debuffer has Hesitant for all four styles, Keen Eye,
  Dominator and the inherited Adventure of 564. These two golds are the only gold or evolved skills each of them has: Adventure of 564 should set off nothing but debuffs.
* Other skills of the debuffers: only white ones that work on any course. Seven recoveries (enough for 3200 m), then the best L/SP over eight very different CMs (CM17, 26, 29, 37, 40, 41, 42, 46) that add up to the score. Right-Handed ○ is the exception: most CMs are right-handed.

### Rank score

`score.py` works out the rank score of an uma as the game does: `score(rec)`, with the points of every stat and the rules for skills at the top of the file. Run it to check it against your own veterans (2026-12-26: exact for 252 of 259). Nothing in the app
needs it at the moment; use it when an uma with a certain score has to be made, like the default test umas.

### Test builds

Things that need a career in progress (ticking skills, Fast Learner, Add other skill, Clear ticks, Recalculate with
ticked skills bought, Auto build, the Stat Marginal Gains L/SP estimate) say so when a veteran is selected, and point to
**Create test build**, which turns the veteran into a test build that can do all of them.

Select a career in progress and press **Create test build** to make a copy of it, with the skills ticked so far. It
appears under the career as **test build 1**, **test build 2**, ... (green) and works like the career: tick other skills,
calculate L/SP, compare, stamina. Its ticks are kept separately, so the career's own ticks don't change. A test build is a
snapshot: it doesn't follow new turns. Test builds exist only in the app: nothing about them (ticks, L/SP, labels) is
written to any file, and they are gone when the app closes. **Delete test build** removes the selected one.

**Veterans** can be copied too: the test build pretends the career is still in progress, before its skills were bought,
with its bought skills ticked (so it starts as the real build; untick to try others).
* With its career log (UmaLadder Companion): every skill it could learn on the last turn with hints, at the hint levels
  it had; SP = what it spent (at least what its build costs in the app's cost model, which can be ~1 % off the game's).
* Without a log (veterans.json only): only its bought skills are learnable, at base cost (hint levels unknown); SP =
  their total base cost.

### Skill planner (skills to buy)

The second tab (the window opens on **Compare**, the first).

For the career in progress, the right-hand panel lists every skill the uma can learn now (its skill hints and its own
skills, with hint level, in the same order as the game's Learn Skills list). Tick skills to plan a build: ticked skills
are added to the JSON, so you can try them in the umalator before spending skill points. **Add other skill** searches
all skills by name. Ticks are kept per career in `output\planned_skills.json`, and a ticked skill drops off the list
by itself once it has been bought.

**Skill points:** each skill shows its SP cost now, and the top line shows *Skill points - selected = left*,
which turns red when you are over. The costs follow the game:
* hint Lv1-5 gives 10/20/30/35/40 % off, and the **Fast Learner** box adds another 10 % (tick it if the uma has the status);
* a ◎ or gold skill also pays for the ○ or white skill before it, unless that is already owned.
* As in the game, ticking a gold or ◎ skill ticks its white or ○ skill too, and unticking the white or ○ skill unticks the gold or ◎.
* The SP column shows the total cost, and for a skill that needs another first, the extra for this step,
  e.g. `360  (+180)` for a gold skill whose white skill costs 180.
  Finished umas (veterans) show it the same way, with the hint levels at purchase (from the career log if there is one).
* **× debuffs** (e.g. Corner Acceleration ×) are only listed when the uma has one. They're shown in red as
  "(debuff - remove)" with their removal cost. The ○ / ◎ / gold skill of the same group then includes the removal
  cost too, and ticking it ticks the removal. A removed × is left out of the JSON; one that isn't removed stays in.

A resumed career is updated each time the Training Log is opened in the game, when the companion saves a snapshot. A career started while the
companion is running is updated every turn.

#### L/SP from the umalator

**Calculate L/SP on the umalator** opens the umalator's Skill table in a hidden Edge window. It loads the uma as it
is now (bought skills), the selected race, mood and simulation settings, and only the skills it can learn, presses
RUN, and reads the results the site calculates. This takes a few seconds.

* **Recalculate with ticked skills bought**: the same run, but with the ticked skills counted as already bought,
  testing only the rest. Their L/SP then uses the cost on top of the ticked skills (e.g. ◎ after a ticked ○).
  Ticked skills show "ticked".
* **Mean gain (L)**: the umalator's mean length gained by the skill.
* **L / SP (x coef, rate)**: mean gain divided by the SP cost (hint discounts included), times the skill's coefficient.
* **Coef (click)**: click a skill's coefficient to enter your own weight, e.g. 2 or 0.5 (0.5 halves its L/SP). The ranking
  uses the adjusted value. Coefficients are kept per skill for all umas in `output\skill_coefficients.json`.
  **Reset coefficients** sets them all back to 1.
* **Coefficients** menu: **Manual** (the coefficients you typed) or one of the *Activation rate methods* above. Those are worked out as shown and don't change
  the typed ones; `-` = known after Calculate L/SP. Typing a coefficient sets the menu to Manual and keeps the coefficients shown for the other listed skills;
  Reset coefficients sets it to Manual with all at 1.
* **Import Hakuraku (activation + win rates)**: downloads https://hakuraku.moe/umalogs?tab=skills (simulated CM races) for
  the selected CM and the skill planner's style and keeps a copy (see *Saved Hakuraku data* below). Whenever there is a
  copy for the CM and style, these columns are filled for any uma (empty otherwise):
  * **Act. rate (Hakuraku)**: activated / owned, for that exact skill (gold, ◎, ○ / white each have their own). Next to it **Act. rate (umalator)**, from the last run;
  * **Usage**: share of that style's race entries that own the skill (activations / activation rate = entries owning
    it, / all entries; hakuraku leaves debuffers out);
  * **Adjusted win rate**: win if activated x activation rate + win if not activated x (1 - activation rate), for that
    exact skill: the same number as in the CM Skill Analyzer. Empty for versions with fewer than 1000 entries;
  * **Win gold / Win ◎ / Win ○ / white / Win not act. / Win not bought**: the uma's own win rate when the gold (or
    unique / evolved), ◎ or ○ / white version activated, when it was learned but didn't activate, and when it wasn't
    learned. One line per skill group, on its highest listed skill; only the versions that exist are filled. An
    inherited unique skill is a group of its own (not mixed with the uma's own unique skill).
  If there is saved data already, the button asks whether to use it or download it again; otherwise it reads only what is missing or over 24 hours old (once the CM is over: only what is missing).
* The line under the button shows whether there is saved data (green, orange when it is over 48 hours old) for the selected CM and style, or not (grey), and the same for the uma's character with its number of players.
* **Average win rate** (bold, next to Reset coefficients): of the umas the win rate columns are from: the character in that style, or the whole style of that CM (filter off, or too few players;
  the character's own average is then in the line below). Only from saved data, nothing is downloaded for it. Win rates show their difference from it: `32.2% (+1.8)` = 1.8% above an average of 30.4%.
* **Filter by character** (on by default): Usage, Adjusted win rate and the win rate columns count only the selected uma's character (outfit) in that style, from the CM Build Analyzer's data,
  which Import Hakuraku then reads too. They are win rates of *having* the skill, and *Win not act.* is empty, since activation isn't published per character; activation rates and
  coefficients stay those of all characters. With fewer than **200 players** all characters are shown instead: a check with CM24 data found a character's own win rates clearly better than the
  all-character ones from about 200 players on, but too noisy with fewer (about 3 points of standard error with 92 players). A win rate also needs 20 players with (or without) the skill (then about 4 points of standard error).
* A grey note (orange if the coefficients need data that isn't there yet) shows which data is used and when it was downloaded. If the CM has no UmaLog (UmaLogs has CM16 onwards), it says so.
* **Warning: hakuraku's rates can be inaccurate** for your uma: they come from many other builds (and a rare version,
  e.g. a gold skill few umas of that style have, has few samples), and the umalator already simulates when a skill can
  trigger.
* The picture left of each skill is GameTora's icon for it (`data\skill_icons.json`: 18 pixel copies, one per kind of icon). The update button for new umas and skills also reads which icon each skill has and
  downloads the icons the app doesn't have yet; one GameTora has no picture for stays empty and is tried again at the next update.
* "no gain" = the umalator found the skill can't trigger in this race.
* **Sort by L/SP** puts the highest first (switched on after a run).
* Results are kept per career in `output\lsp_results.json`. Changing the race, settings, ticks (for a
  recalculation) or the uma marks them out of date.

#### Finished veterans: what each skill was worth

Selecting a finished veteran doesn't run anything. **Calculate skill values (L lost without each)** runs one umalator
compare per bought skill: the veteran against itself without that skill, with the same seed and settings.
The compares run several at a time (on all but two processor cores, at most 8). The results are the same, race for race, as with one
compare link per skill (checked on 22 skills of 2 umas, 200 and 500 races).

The umalator's Skill table isn't used for this: a skill the uma owns shows 0.00 there, and the negative numbers of a lower version (○ under
◎, white under gold) are only the loss from downgrading. Checked on Tokai Teio: *Divine Speed* is worth 0.88 L, its white skill *High Speed*
shows -0.58; *Right-Handed ◎* is worth 0.57 L, *Right-Handed ○* shows -0.19.

**Recalculate with ticked skills bought** is greyed out for veterans: ticks are only for careers in progress and test builds.
* **Mean gain (L)** = lengths lost without the skill; **L / SP** = that divided by what the skill cost, times its coefficient.
* **SP** = what the skill cost, its white / ○ skill included. The top line shows *Skill SP: X SP spent / Y SP value*: SP spent = the total after hint discounts (only when there is a career log), SP value = the total before discounts. Hint levels at purchase are read from the companion's
  career log for that veteran, if there is one. Otherwise, the base cost (no hint discount) is used.
* The uma's own unique skill (no cost) is always listed first.
* It usually takes 5 to 15 seconds (it was about 90 s for 22 skills at 200 races before). Results are kept in `output\lsp_results.json`.

#### The uma's own skills (no hint needed)

Besides its hints, each outfit can learn its own skills, shown with hint 0:
* innate skills, from the start of the career;
* awakening skills, one per awakening level from 2 to 5.

The awakening level comes from the companion. A gold awakening skill also lists the white skill under it.
Data: `data/card_skills.json` (GameTora).

#### Evolved skills

Each outfit has its own 2-3 evolved skills, and only the selected uma's are listed. They appear in purple right
after the gold skill they evolve from, once that gold skill can be learnt (it's in the hints) or is owned:

* **Cost**: same as the gold skill (nothing extra). Ticking one also ticks its gold skill and that skill's white skill;
  unticking the gold or white skill unticks the evolved skill.
* **Conditions**: "conditions met", or e.g. "conditions 1/2 met", from the evolution progress the UmaLadder Companion
  records. Conditions come in groups: any one condition in a group is enough, and every group must be met.
  Pale purple = not met yet.
* **JSON**: only the top skill of each chain goes in, like the game's own skill list. An evolved skill replaces its gold
  skill, a gold skill replaces its white skill, and ◎ replaces ○.

Evolution data: `data/evolutions.json` (GameTora, global server only; refresh with `tools\update_cm_data.py`).

### Simulation settings

The **Simulation** row matches the umalator's settings: **Simulate pos keep**, **Enable Spot Struggle**, **Wit checks
for skills**, the number of **Races** (samples, 100 by default) and the **Seed** (with **Randomize seed**). They go into every
umalator link and run, and into Kachi Dev's, which calls them pos keep mode Approximate / None, "Spot Struggle" and
"Skill Wit Check" (on by default). Kachi Dev's own "Dueling" stays on, its default.

**⏹ Cancel running simulations** (right end of the Simulation row) is active, in red, while a simulation is running
or waiting for its turn: L/SP, skill values, auto build, Compare, Stamina, Stat Marginal Gains (stats, sets, L/SP). It stops
all of them within a few seconds and closes the hidden Edge. The run shows "Cancelled." and nothing is saved from it.
Runs started afterwards work normally. The progress text of running simulations is shown in blue.

### Compare tab

Select an uma in the list and press **Set selected as Uma 1**, then select another and press **Set selected as Uma 2**. Each uma's rank and score are shown under its name, followed by its editable stats (see Editable stats). **Compare** runs the alpha123
umalator's compare with the race and settings and shows the same results it does:
* distance difference min / max / mean / median (negative = Uma 1 faster) and its histogram;
* for the minimum / maximum / mean / median race: time to finish, full spurt rate, start delay, top speed, time in
  downhill speedup mode and where each skill activated.

By default only the alpha123 umalator is used. Tick **Also run on Kachi Dev** to also run the same comparison on **Kachi Dev's umalator** (kachi-dev.github.io) as a cross-check, showing
**Survival rate (Kachi Dev)** for both umas and **Distance diff (Kachi Dev)**. Kachi Dev estimates some skills wrongly,
and its data is older: skills or outfits it doesn't have are left out of its run and listed (its numbers for that uma
are then lower). **Open in umalator / Open in Kachi Dev** open the comparison on the sites.
(L/SP and veteran skill values always use the alpha123 umalator only.)

### Stamina tab

Runs the umalator's stamina calculator for the selected uma (optional: **Force full spurt**, **Use Uma 2 as debuffer**).
The selected uma's rank, score, stats, Skill SP, style, aptitudes and skill count are shown under its name. The
**Results** box at the top shows the two key numbers in large print:
* **Full spurt rate** (umalator): the chance that the uma has enough HP left at the start of the late race to start accelerating immediately;
* **Survival rate**: the chance that the uma still has HP left at the finish line (Kachi Dev; Kachi Dev always runs here, since only it gives survival rates). If Kachi Dev fails, it says *skipped* and why.

Under them: the stamina required for a chosen full spurt rate. Remaining HP (min / max / mean / median, histogram) and
the HP saved on downhills are below that, as details.

### Stat Marginal Gains tab

Doesn't run by itself (it does 8 umalator compares, up to 13 with both +N and +N real). **Calculate marginal gains** uses the alpha123 umalator, the
selected uma (ticked skills included, unless **Include ticked skills** is unticked) and the race, mood and simulation
settings. All rows (5 stats, SP, 3 aptitudes) are always listed and stay empty until they are calculated; the aptitude table is to the
right of the stat table:
* **Stats**: each of the 5 stats gets N more (**Stat added (N)**, default 100), one at a time, and is compared with the uma as it is.
  Tick either or both kinds; each has its own columns with the real stat after the gain (**Real after**), the mean / median length gained and the L per 100 points:
  * **+N** (on by default): added to the stat as shown, 1400 -> 1500; **L per 100** stat points as shown.
  * **+N real** (off by default): the game halves stats past 1200 (1400 shown = 1300 real), so the value entered is
    1200 + (real + N - 1200) x 2 when over 1200: with +100, 1150 -> 1300, 1400 -> 1600; **L per 100 real** stat points.

  Values are capped at 2000. Where both give the same value (up to 1200) one compare is used for both. Kinds not
  simulated yet stay empty until the next Calculate.
* **SP** (last row): N more skill points at the estimated L/SP. Empty until **Calculate L/SP** (bottom right) has run for this uma. SP isn't
  halved, so it is the same under +N and +N real; there is no median.
* **Aptitudes**: distance, surface and style, each at **A vs S** (the others as the uma has them for this race),
  showing the length S gains over A.

Tokai Teio [C23A3.3] at 200 races took about 30 s.

**Compare two sets of stat gains** (bottom left): enter two sets of gains, e.g. Set A +30 Spd +10 Pow and Set B +5 Spd
+30 Wit. They are added **as entered** (not real stat) to the uma's stats (the Stats boxes), and each set is compared with
the uma as it is (2 compares). It lists each set's length gain from stats, and which set is better without SP. Once L/SP
has been estimated, the **SP** boxes unlock: SP x the estimated L/SP is added, and it also says which set is better with SP.

**SP: Calculate L/SP** (bottom right, doesn't run by itself; needs a career in progress or test build): starts from the skills the
uma already has and the skills ticked in the planner (always, also with *Include ticked skills* off), which are not simulated again
from scratch. While the full spurt rate (umalator) or the survival rate (Kachi Dev) is under 70%, auto build goes on round by round: without the stamina, speed and
acceleration skills look poor. Then one Skill table is enough: the SP left are spent on the skills with the best L/SP in it, and the next ones, over about 200 SP, are the estimate.
L/SP = those extra skills' gain / their SP, i.e. what more skill points are worth for this uma. It shows the estimate
in L per 100 SP (also in the SP row of the table), and which skills it used. Checked on 19 cases (8 careers, whole and half built, CM23) against building everything round by round (5 to 12 runs):
with enough stamina 1 run, 5% off on average (one case 35%); with the stamina cut to 420, 8 to 11 runs, 2% off (without the 70% rule 44% off). A table
already simulated since the app was opened (same uma, skills, race, settings and seed) is reused, also between auto build and L/SP. Selecting another uma clears it.

### CM Skill Analyzer tab

Two modes, chosen at the top left: **All characters** (default) and **One character** (below).

**All characters** doesn't run by itself. Enter a **CM** number and a **Style** and press **Run**: it shows that CM's hakuraku.moe UmaLogs
for that style from the saved copy (downloaded first if there is none, about 20-30 s) and lists every skill. Each
version is its own line (gold, ◎, ○ / white, unique, evolved, inherited unique), not grouped like the skill planner.
An inherited unique skill is separate from the uma's own unique skill. × skills are left out. Columns:
* **Group usage**: the usage of all versions of the skill's group added up (white, ○, ◎, gold and the evolved skills
  of that gold skill; × left out);
* **Usage**: entries that learned this version / all entries of the style;
* **Act. rate**: activation rate (activated / learned);
* **Win if activated** / **Win if not activated**: win rate when it activated / when it was learned but didn't activate;
* **Adjusted win rate**: win if activated x activation rate + win if not activated x (1 - activation rate), the
  expected win rate of learning it;
* **Win if not bought**: win rate of entries that learned no version of the group;
* **Entries**: number of entries that learned it.

**Minimum usage %** (default 5) hides rarer versions, with no new download. Rows are sorted by **adjusted win rate** by
default, or by **group usage rate** or **usage rate** (radio buttons). Clicking a column heading sorts by that column, and clicking it again reverses the order.
Gold and unique skills are shown in dark gold text, evolved skills in purple. These are plain win rates from the logs: strong umas learn
good skills, so they show correlation, not cause. The same warning as for imported activation rates applies.
**Import Hakuraku** downloads the CM and style again; if the saved copy is less than 24 hours old, it asks first.
The line above the text shows whether there is saved data for the chosen CM and style (green, orange when it is over 48 hours old, with its time) or not (grey), as in the skill planner.

**The CM is shared with the main window:** the analyzer's CM and the Race row's CM are the same setting. Changing
either one changes the other and sets that CM's track, course and race conditions (season, ground, weather, time).

**Shared with the skill planner:** both use the same saved copy. Data downloaded in the analyzer fills the planner's
Hakuraku columns when the main window's CM and the planner's style are the same, and **Import Hakuraku** in the planner
re-runs the analyzer if it is set to that CM and style.

**One character** lists the skills of one character (each outfit by itself) with the chosen CM and style. UmaLogs has no activation rates per
character, so this mode uses the CM Build Analyzer's data (the same saved copy: read in one, it is there in the other) and shows win rates
of *having* a skill. Character, **Run**, **Import Hakuraku**, **Debuffer builds**, **Weight usage by win rate** and the counting (players count
once, differences from the average) work as in the CM Build Analyzer. Columns:
* **Group usage** / **Usage**: umas with any version of the skill / with exactly this one;
* **Win with it**: umas with exactly this version;
* **Win with any version** / **Win if not bought**: umas with / without any version (white, ○, ◎, gold, evolved). These two are opposites, so one is
  above the average and the other below. *Win with it* and *Win if not bought* are not: both can be above it if umas with another version do badly.
* **Players**, **Teams** with this version. Win rates from fewer than 5 players are empty and sorted last.

### CM Build Analyzer tab

The decks, parent sparks and races of one character in a Champions Meeting, from hakuraku.moe UmaLogs (every evaluated team). Choose the
**CM** (the main window's), the **Style** (shared with the Skill planner and the CM Skill Analyzer) and the **Character**: type part of the
name; every character in the game is listed, each outfit by itself. Selecting an uma in the list chooses its character here. **Run** reads the data once (up to about a minute) and keeps a copy in
`output\hakuraku`; a saved copy is shown by itself. The green / orange / grey line for saved data, the question before downloading a recent copy again and the orange **Update Hakuraku** button work as in the CM Skill Analyzer. **Debuffer
builds** shows the teams where the character was a debuffer; they are not part of the normal data.

* **Usage**: each player counts once, shared over the teams they tried. Decks with the same six cards are one deck, whatever the limit breaks.
* **Win rate** = team win rate x the uma's share of its team's wins = its own wins / races.
* The **average win rate** of the CM, style and character (and of its teams) is at the top, next to the buttons: all decks, each player counting
  once, never weighted or adjusted. An even race would be 11.1% (33.3% for a team).
* Every win rate is followed by its difference from that average: `28.3% (+3.9)` = 3.9% above an average of 24.4%. Team win rates are compared with the
  average team win rate, adjusted ones with the average adjusted win rate. Support cards and sparks are compared with the average of the teams they are
  counted over: all decks, or only the selected deck (its win rate is then shown above the tables). So a spark can't be above average both with and without it.
* **Weight usage by win rate** (on by default): each vote counts in proportion to the win rate.
* **Adjusted win rate (debuffer penalty)** (off by default): adds a column with the win rate divided by 1.5 with one helper in the team
  and by 3 with two (three helpers: no penalty). Weighted usage then uses it instead of the plain win rate; everything else stays plain.
  Then x 8/9 with one inactive teammate and x 7/9 with two. Each uma has one role only, the first that fits (`roles` in `cm_builds.py`):
  * **Debuffer** (helper): Hakuraku lists it as one, or it has at least 4 debuff skills and wins at most 1% of its team's races (Hakuraku lists some debuffers as front runners). Debuff
    skills are those that only weaken others, e.g. Hesitant, Subdued, Flustered, Dominator, and Keen Eye. Skills that also do something for the uma itself (Stamina Siphon, Speed Eater) don't count.
    With 564 Escapades, Dominator and Keen Eye count as two debuff skills each.
  * **Sacrificial runaway** (helper): has the Runaway skill and wins at most 1%. It runs ahead of the front runners to raise the pace and pull the front pack away from the other
    styles, then runs out of stamina and leaves the good positions to its teammate. (CM24: 184 of 273 runaways in front runner teams were at or below 1%.)
  * **Inactive**: wins less than 0.2% and is neither of the two. Winning is easier when only 8 or 7 umas compete instead of 9.
  Copies saved by older versions count only Hakuraku's own debuffers until **Import Hakuraku** is pressed; a line above the tables says so.
* **Minimum usage %** (default 0.5) hides rarer decks and support cards; sparks have no minimum. It applies to the usage shown (weighted or not).
* **Group decks by 5 shared cards** (on by default): the five cards with the most usage together become one line (open it for the sixth cards), then the
  same with the decks that are left. Each deck is in one group only. A group needs the minimum usage; its versions need only the minimum
  divided by the square root of the group's number of versions (e.g. 0.5% / 5 = 0.1% with 25 versions). Hidden versions still count in the group.
* **Sort by** (next to *Show*; each of the three tables keeps its own choice): **usage** (default; **average stars** for sparks), **win rate** with it (highest first) or, for support cards and
  sparks, **win rate without it** (lowest first: what the others do worst without). Win rates from fewer than 5 players come after the others: a few lucky teams would lead otherwise.
  Sparks without win rates (blue, pink, race) come last, most stars first. With *Group by color* the order is within each color.
* **Support cards**: usage, players and teams using the card, share at max limit break, win rate with it and win rate of the teams not using it.
  The toggles (all on by default) choose the card types listed: Speed, Stamina, Power, Guts, Wit, Group, Pal.
* **Sparks**: average stars and number of each spark over both parents and all four grandparents, and how many setups have it. Tick the
  colours to show (green and white by default); **Race** (off by default) is for race sparks, which *White* leaves out here. They are listed together; **Group by color** (off by default) lists
  blue, pink, green, white and race one after the other. **Find sparks** searches every colour, ticked or not; for an added spark, *Setups with it* and the win rates are for setups with
  at least that many stars, and the note says how many setups have all of them. Its *parent only* needs data imported since 2026-12-23 (**Import Hakuraku**). Green and white ones also have the win rate of setups with and without the spark.
* A spark's win rate from fewer than 5 players is followed by their number (`41.2% (+6.3), 3 players`) and its row is grey: don't rely on it. It is empty if there are none
  (e.g. *Win without* for a spark every setup has). Support cards' "not used" win rates are empty below 5 players. They compare different players and teams,
  so a difference isn't necessarily caused by the card or spark.
* **Show** switches the table between **Decks** (default), **Support cards** and **Sparks**.
* Support cards, sparks and races are those of all decks. To see only one deck's, click it (it stays selected when you switch tables and is named above them) and tick
  **Show only sparks for selected deck** (*support cards* in that table; one setting for both, off by default, greyed out until a deck is selected). Click the deck again to unselect it.
* **Optional races**: UmaLogs has only the number of races won, not which. Wins beyond the career's required races (goals that are races + 3
  finals) must be optional ones, so "at least 1 / 2 / 3 / 5" are minimums. Some careers' fan goals need an optional race anyway.

A warning is shown when data from fewer than 100 teams or 100 different umas is read: its rates can be far off by chance.

Very popular characters are in up to 50,000 teams. At most about 4,000 are read, evenly spread from the best to the worst win rate. Checked on
the most used one (CM23 Front Kitasan Black (New Year)): two separate samples gave its top decks' usage within about 1 percentage point.

### Inheritance tab

What an uma's two parents and four grandparents give it. **Parents of** chooses whose: the **selected uma** (default), **Uma 1** or
**Uma 2**, **Uma 1 + Uma 2 as the parents** of a planned career, or the opened **saved setup**. Uma 1 and Uma 2 are the same as in the
Compare tab: setting one here or there sets both. For a planned career, type part of the name of the uma to train and pick it
(Enter = first match, arrow keys, or click).

**Friend code for parent 2**: finds the parent a trainer lends to friends and uses it as parent 2 instead of Uma 2 (the Compare tab's
Uma 2 stays as it is). *Use Uma 2 instead*, or setting a new Uma 2, takes it out again. **Save to veteran list** keeps the parent, also after the app closes ([Saved parents](#saved-parents)). The search uses the uma.moe database, whose API
needs a personal key: **uma.moe key...** explains how to get one and stores it encrypted for your Windows account
(`output\uma_moe_key.bin`). Without a key, or if uma.moe doesn't answer or lists nothing, hakuraku.moe is searched; the result says which site it
is from. Only the friend code (and, to uma.moe, your key) is sent. If neither has it, buttons copy the code and open the search of
https://uma.pure-db.com/en-us/search or https://chronogenesis.net/friend_search: both block searches by apps, so their results can't be
used as parent 2.

**Blue sparks** (always Speed, Stamina, Power, Guts, Wit; only those there are), taken to activate in both events:

| column | meaning |
|---|---|
| Base / Cap increase | the fixed boost at the start of the career |
| Projected total / cap | the start + the average of the two inspiration events |
| Total / Cap gained | what inspiration really gave, if the career is recorded; empty otherwise |

`20(+10)` = 20 from blue sparks and 10 from other sparks (projected: by their chance). The game only reports the total of a stat,
so the split is worked out from the sparks that activated; `~` marks a split that is only the most likely one (the total is exact).

**Pink, green and white sparks** (always in that order; within a colour by chance per event (the default), in-game order or total stars): total
stars, chance per event / whole career / twice or more / still to come (careers in progress), and what the career really gave.
In-game order = blue, pink, green, white, each in the order of the game's spark ids, which is how the game saves them.
**Find sparks** works the same wherever sparks are listed (this tab, Spark viewer, setup comparison, Saved setups, CM Build Analyzer):
typing filters the list at once, in every colour whatever *Show* says (Esc clears it); picking a name (click, or Enter for the first) adds that spark, and any number can be added.
Each has its own **at least ... ★** (total stars). The same spark can be added several times: *Groundwork, at least 2★, parent only* and
*Groundwork, at least 5★* asks for 2 stars on the parent and 5 with its grandparents. **✕** takes one out again. **parent only** (off by default, for each spark by itself) counts it without the grandparents: stars, chances and
projected gains are then those of the two parents' own sparks, *Total gained* is empty (records don't say whose spark it was). The added sparks are listed,
and those that aren't there are named next to the search. In *Saved setups* a setup must have all of them (there *parent only* adds up both parents).

**Race sparks** that give a skill hint are counted in that skill's line: *Oi Racecourse ○ (from J.D. Derby)*, or with a white spark of the
skill too *Oi Racecourse ○ (+J.D. Derby)*, `2★ (+4★)`, `6.0% (+3.8%)` = the white spark (+ what the race sparks add; 9.8% together). 8 of the 34 race
sparks (e.g. NHK Mile C.) give two stats and no hint. **Show race sparks** (off by default) also lists every race spark by itself with
the stats it gave; the skill lines stay the same. Without it, a search says if it matches a hidden one. The Spark viewer and the setup
comparison follow it. Scenario sparks (e.g. Grandmasters) aren't race sparks: they are always listed, and *Total gained* shows their stats.
Logs only have each event's total per stat, so a spark's own stats are its most likely share (`~` = less than 90% sure). Without a
career record, *(average ...)* is what it gives per career on average.

**Affinity** of a parent, e.g. `239(+110)`: 239 in all, 110 of it from the parent itself, the rest from its two grandparents.
P1 = parent 1, GP1-2 = second parent of parent 1, and so on.

* **Spark viewer...**: a window with only total stars: each parent's side (default), each parent's side excluding grandparents, both parents, both parents and all
  grandparents, or each grandparent. It follows the same choice of uma.
* **Save these parents** keeps the parents shown as a setup, also after the app closes (`output\parent_setups.json`). It asks for a name;
  left empty, the setup gets a default name (*Agnes Digital from Seiun Sky + Kitasan Black*).
* **Saved setups...**: open a setup in the tab or the Spark viewer, rename it, delete it, or compare two of them.
* **Compare parent setups...**: two setups side by side: stat and cap gains, then each spark's chance over the whole career and per event, and
  its stars, each as **B-A**, A and B (B-A as in the umalator, negative = A has more; chances in %, race sparks included).

#### Common G1 Schedule

**Common G1 Schedule...** (Inheritance tab, each setup of the comparison, Saved setups) shows the G1s the two parents won as a race calendar (Junior,
Classic and Senior year, laid out like the Agenda Planner of uma.guide), to plan the races of a new parent trained from them. When that new
parent is used later, each G1 it shares with one of the two (then grandparents) gives it +3 affinity, so a race both won (green) gives +6.
Show those won by either or only by both. Races open in the Classic and the Senior year are in both (\*) but count once. A race moved to
another racecourse (e.g. the JBC races) is a title of its own and only matches the same one.

#### Compare parent setups

The window asks for the four parents one after the other (setup A parent 1 and 2, setup B parent 1 and 2). Nothing has to be saved first.
**Choose...** changes one of them later, **✕** empties it. Both setups train the same uma unless *Train the same uma with both setups* is off.
**Save setup...** and **Import setup** work on each setup; importing also offers the parents shown in the Inheritance tab. The setups
stay in the window until the app closes, also if the window is closed.

The parents come from the veteran list. Filters (all of them must fit):

* **Uma or label**, and up to two umas among **its own parents**
* **Blue** and **pink stars**: at least so many in total and / or of single sparks
* **White stars**: in total (race sparks not counted), and with **Find sparks** any number of single sparks of any colour, each with its own minimum and **parent only** (without its two parents). Race sparks count for the skill they give a hint for, or by themselves as *... (race)*
* Stars are those of the parent and its two parents together. **Count only the parent itself** (off by default) leaves the grandparents out,
  in the filters and in the list. The comparison itself always counts everyone.

**Use only Independent Trainers** (on every time the app starts) lists only those. Off, all veterans are listed and a ✓ in the **IT** column marks
the Independent Trainers. The main list's *Hide Independent Trainers* has no effect here. The uma to train and the other parent's character are left out.

* **Affinity**: what the uma would have as a parent of the uma to train (empty until one is chosen), its own two parents included, and the
  other parent of the setup too once there is one
* **G1 wins**: different G1s the uma itself won; winning one twice counts once
* **Pink stars**: distance, then surface, then style; the most stars first within each
* **White (+race)**: `45★ (+12★)` = 45 from white sparks, 12 from race sparks

**Friend code** can be searched here too. Once a friend's parent is loaded, **Paste friend** puts it into any of the four places; several
friends can be loaded, *Loaded* chooses which one is pasted. Friends' parents are only kept until the app closes, because trainers
can change them any time, unless you press **Save to veteran list**. This also applies to saved setups: after a restart, a setup with a friend's parent that isn't saved has an empty place there. If
the database ever lists several parents for one trainer, all of them are loaded.

Records come from the UmaLadder Companion's career logs and Training Log snapshots, matched by outfit and final stats.

#### Chances

Chance of one spark per event (early April of the Classic and Senior years) = base x (1 + affinity / 100), at most 100%:

| spark | 1 star | 2 stars | 3 stars |
|---|---|---|---|
| stat | 70% | 80% | 90% |
| aptitude | 1% | 3% | 5% |
| unique | 5% | 10% | 15% |
| skill, scenario | 3% | 6% | 9% |
| race | 1% | 2% | 3% |

Formula and base chances are those of https://hakuraku.moe/veterans; each ancestor has its own affinity (details at the top
of `inherit.py`). Checked on 2026-12-23 against 191 logged inspiration events: 1,732 activations of non-stat sparks, 1,738
expected.

#### Stat gains of a blue spark

| | 1 star | 2 stars | 3 stars | source |
|---|---|---|---|---|
| start: stat / cap | 5 / 4 | 12 / 9 | 21 / 16 | game tables |
| each event, average stat / cap | 3.8 / 1.1 | 11.2 / 1.8 | 18.4 / 2.7 | estimated from own careers |

In an event a spark gets a level from 1 to 10: +1, 4, 7, 10, 13, 16, 19, 22, 25 or 28 stat with cap +1, 1, 1, 2, 2, 2, 3, 3, 3 or 4
(game tables). How likely each level is isn't in the game's files; it was estimated from 19 logged events and 86 whole careers
(about 50 / 640 / 460 activations of 1 / 2 / 3 star sparks, so 1 star is the least certain). The often quoted limit of +16 for
2 stars doesn't hold: 17 of 426 recorded gains are only possible with more. +28 was never needed to explain a gain.

Relation groups, G1 titles, spark names and effects are read from the installed game (`master.mdb`, never changed), so new umas
work after a game update; without the game, `data/succession.json` is used (renew it with `python inherit.py`).

### Parent search tab

Finds trainers on uma.moe who lend a good parent for the **character**, **style** and **CM** you choose (the CM is the same setting as in the Race row and the analyzers: changing one changes all) (`parent_search.py`, `parent_tab.py`). Needs the uma.moe key. Shows 10 parents
(**Parents to show**: 1 to 50). **Search for a** Parent, Grandparent or Great-grandparent: see below. The style is shared with the Skill planner and the analyzers; selecting an uma in the list fills in its character.

**1. What to look for.** Worked out once per CM and style (about 5 minutes, saved as `output\hakuraku\parents_cm<N>_<style>.json`, same rules for its age as the other Hakuraku data; **Import Hakuraku** works it out again; builds and activation rates that any tab saved in the last 24 hours are used again, unless it asks and you choose to download everything):

* the five most used of the eight characters with the highest individual win rate in that style (at least 30 players, above 1/9), with the CM Build Analyzer's data of each. Every uma is compared with the average of its own character and
  players count once, so a strong character or an eager player doesn't make a skill look good;
* **main parents**: the unique skills these umas inherited. *Usage* = share among the umas that can inherit it (a character can't be its own parent), *+% winrate* = win rate with it minus the average of the same characters
  (25% instead of 20% = +5%). The more umas use a skill, the more it raises that average itself, so the list is in the order of usage. Ticked: clearly above average (95% sure), activates in at least 40% of the races and gains distance in the
  umalator, or restores stamina; at most eight;
* **white sparks**: white skills that most of these characters don't have themselves, bought by at least 10%, with clearly more wins than umas of the same character without it. Ticked: up to 4 that most umas buy, 5 with the highest L/SP
  (umalator, 200 races on two strong builds with recovery skills added, so that stamina doesn't decide; Groundwork with three green skills, so that it always activates) and 4 with the highest win rate. Left out at first: recoveries and others mostly bought as gold, High Speed (the scenario gives it),
  Standard Distance ○, Corner Adept ○, Early Start. If the umalator can't be used, the choice is made without L/SP;
* **blue**: the stat these umas' parents had the most stars of. **Pink**: distance and surface of the course, and the style.

Click a main parent or white spark to tick or untick it. An unticked one stays off for every CM and style, a ticked one is only added for this CM and style (`output\gui_settings.json`).

**Add spark** (above the lists) finds any green or white spark by its name (green ones also by the uma's name) and ticks it: a green one in the main parents, a white one (skills, races, scenarios) in the white sparks. One that isn't in the list yet gets a
line of its own (light blue) for this CM and style; untick it to remove it. An added main parent counts like an average ticked one, an added white spark like the most valuable ticked one, and uma.moe is asked for it first.

**Filter...** works like uma.moe's own filter (`parent_filter.py`): only parents that meet all of it are shown. Everything is kept until it is changed, and shown above the lists (**Clear filter**).

* Stars of every blue and pink spark, all blue / pink / green / white stars, number of white sparks: of the parent and its two parents together, or of the parent alone. Its G1 wins and score, and the affinity with the character to train.
* **Any sparks**: any spark by name, with at least so many stars, *parent only* = without its own parents. As in the Inheritance tab, a race spark also counts for the skill it gives a hint for.
* Its parents (two that must be there, two that must not), G1 races it won, the trainer's support card with its limit break, only trainers with a free place in their friend list.
* A blue spark in the filter replaces the stat of the advice. White sparks that are only nice to have belong in the white sparks list, not in the filter.

**2. The search.** For each ticked main parent uma.moe is asked for parents with 3★ or more of the blue stat, 6★ blue in all, stars for the distance and 17 or more G1 wins, the most white sparks first, and again for each of the three most
valuable white sparks; with fewer conditions if there are hardly any. Trainers with a full friend list (1000 followers) are included and shown in brown. uma.moe allows 60 questions per minute, so this takes about a minute. The answers are used again
for 30 minutes, e.g. for another number of parents.

**3. The ranking.** Stars of blue (up to 9), pink (distance most, up to 7; surface and style more if the character's own aptitude is below A), the wanted white sparks by their value and stars, all white sparks, green stars, and whether its own parents
are wanted main parents too; all of it times the affinity with the character to train. Parents with at least the median affinity of the same main parent, at least 15 G1 wins on both of its parents, 14 of them shared, and four wanted white sparks come first. Every main parent gets
places by its usage.

**Search for a...** (above the results and in the filter window) changes what counts:

* **Parent**: the ranking above, for a parent borrowed for the character itself.
* **Grandparent**: for training the next parent of the character. The uma's own blue, pink and green sparks make up most of the points; those of its two parents don't count. Their wanted white sparks, dirt pinks and G1 wins count a little
  (G1 wins for looping parents). Umas with 3★ of the wanted blue, 2★ of a wanted pink and 2★ green of their own come first. Six questions per main parent.
* **Great-grandparent**: for looping white sparks. Blue and green sparks count nowhere and any character can come up, so the main parents aren't used. The uma's own wanted white sparks count most, those of its two parents moderately,
  dirt pinks of all three slightly. 20 questions.

In both the affinity with the character to train raises the points a little. The filter works the same in all three.

**Columns**: affinity, the blue, pink and green sparks with their stars (each in its colour; blue and green in the game's order, pink by distance, surface, style), the stars of all wanted white sparks together, the stars of all white sparks together without race sparks, G1 wins of the parent itself, trainer, friend code and the rest.
**Show total sparks of** (above the results) counts the sparks of the **Parent + grandparents** or of the **Parent only**, in all results. Choosing Parent or Great-grandparent in *Search for a* sets the first, Grandparent the second; it can be changed at any time. It changes only what is shown (and sorted by), not the ranking.

**Click a parent** to see all sparks of it and of its two parents (the grandparents) in a window above the list, in three columns: blue, pink, green, white skills, scenarios, races, each with its stars; the recommended sparks (the ticked white sparks and the pink spark for the distance of the CM searched for) have a green background. The blue **Copy friend code** button then shows its code. A click anywhere else in the app, Escape or ✕ ends the selection
and closes the window.

**Earlier searches stay in the list**, below the newest one after an empty line, until the app closes. A trainer who is found again is only in the newest one. Click a heading to sort (every search by itself), a third time for the ranking again.

Double-click a parent, or **Save to veteran list** / **Save all of the last search**, to keep it after the app closes. **Copy friend code** is for the trainer search in the game. **Use as parent 2 in Inheritance** shows its chances there, for the same character.
Trainers can change the parent they lend at any time: look at it in the game first. A CM without a UmaLog can't be used: choose an earlier one with a similar course.

#### Saved parents

Parents from this tab or a friend code search that were saved are in the veteran list (pink, status **Saved parent**, label = trainer and friend code until you type another one), also after a restart (`output\saved_parents.json`). Only their sparks, wins and score
are known: they can be used in the Inheritance tab like a veteran, also as Uma 1 / Uma 2 and in the parent picker, but not in simulations or test builds. A trainer lends one parent at a time: saving another one of the same trainer replaces the first.
**Delete saved parent** (bottom, only shown while one is selected) removes it.

### Saved Hakuraku data

**Comes with the app:** CM24 data (downloaded 2026-12-26), so it can be used right away: the skills of all four running styles, the decks and sparks of the 16 umas of the CM24 guide samples (each in its style) and some more, the main parents and sparks for all four styles, and three drawn sample sets.

**No data yet** for what is chosen: **Import Hakuraku** is a big blue button, and an empty table in the analyzers and Parent search shows it again in its middle. Data over 48 hours old: orange.

A download is checked before it replaces the saved copy: if Hakuraku changed the layout of its data, the app says so and keeps the copy from before.

The CM Build Analyzer's copies are `builds_cm<N>_<style>_<outfit id>.json` in the same folder, with the same rules for their age. The app keeps its own copy of the hakuraku data in `output\hakuraku\cm<N>_<style>.json`, one file per CM and style that
has been imported (only those), with the time it was downloaded. The planner, the analyzer, the auto build and the L/SP
estimate use the copy and only download when there is none. When the copy for the selected CM and style is **more
than 48 hours old**, the **Import Hakuraku** buttons in the skill planner and the analyzer turn orange and read **Update
Hakuraku (data over 48 h old)**. This doesn't happen once the CM is over on the global server (its global start in
`data\cm_list.json` + 7 days), since its data won't change any more. Downloading a copy that is **less than 24 hours old** again asks for confirmation everywhere. The download is gentle (4 requests at a time,
waits and retries if hakuraku says there were too many requests).

Evolved skills are shown with their uma's name everywhere in the app, e.g. "Teio Step (Tokai Teio)".

### Race conditions and umalator links

The two **Race** rows set the race sent to the umalator:

* **CM** / **LOH**: enter the number of a CM (1-50) or League of Heroes (1-17). Racecourse, distance and conditions are then set to match that CM. Next to the
  number is the CM's name. "(JP)" means global hasn't held it yet, so its conditions come from the JP server.
  "- changed" means you edited something after choosing the CM.
* **Racecourse** and **Distance**: Distance lists only that racecourse's turf and dirt courses, with inner / outer
  where it applies. The label after it shows **Left-handed / Right-handed / Straight**. It shows in red with
  "(not in umalator)" if the umalator can't simulate the course yet (e.g. Del Mar, CM44/45).
* **Season / Ground / Weather / Time**.
* **Use umalator link from clipboard**: copies the course and conditions from any umalator share link.

The choice is remembered. The uma's distance and surface aptitudes for the chosen course go into the JSON.

* **Open in umalator: ...**: opens the umalator page that matches the tab shown, with this race, the simulation
  settings and every skill hint level entered (so the Skill table's SP costs are discounted). The button says which page:
  * **Skill planner** -> **Skill table**, **Stamina** -> **Stamina calculator**, **Compare** (and the default for the
    other tabs) -> **Compare**.
  * On every page, **Uma 1 and Uma 2 set in the Compare tab** go into the link (their styles, aptitudes and stats as
    set there). Without a Compare-tab Uma 1, Uma 1 is the tab's own uma: the selected uma (ticked skills included, the
    planner's style), or on the Stamina tab its uma as set there. Without a Compare-tab Uma 2, the umalator's own
    default Uma 2 is left as it is. (A link has to contain both umas, or the site ignores it, so the link carries the
    site's default uma, which looks the same as an untouched slot.)
* **Copy link**: copies the same link.

Data: `data/cm_list.json`, `data/loh_list.json` and `data/racetracks.json` come from GameTora, and `data/kachi_known.json` lists what Kachi Dev's umalator knows. Refresh them when new CMs are
announced with `python tools\update_cm_data.py` (it does the same as the update button). `data/course_data.json` is the umalator's own course list,
used to check whether a course can be simulated.

## Command line

```
cd app                                    # in the program's folder
python uma_multitool.py                   # everything -> output\veterans, output\companion veterans, output\companion careers
python uma_multitool.py --score 25984     # only the uma with this evaluation score
python uma_multitool.py --live            # the career you are playing now -> output\live\current.json (also printed)
python uma_multitool.py --live --watch    # keeps current.json updated while you play (Ctrl+C to stop)
```

The live mode needs the UmaLadder Companion app running alongside the game. It reads the newest career log, and only
its last complete line, so it never interferes with the app.

Options:
* `--distance short|mile|medium|long` and `--surface turf|dirt` choose which aptitudes go into `distanceAptitude` and `surfaceAptitude`.
  By default these are the uma's best distance, and turf unless dirt is better.
* `--mood -2..2`: career logs use the uma's current mood; everything else defaults to 2 (Great).

## Field mapping

| umalator | from |
|---|---|
| outfitId, starCount | card id, rarity |
| speed … wisdom | trained stats |
| strategy | running style (Nige / Senkou / Sasi / Oikomi; Nige with the Runaway skill becomes Oonige) |
| distance/surface/strategyAptitude | trained aptitudes (sparks included) |
| aptitudes[10] | the outfit's base aptitudes, the same as the umalator fills in itself |
| uniqueLv | level of the uma's unique skill |
| skills | all learned skill ids (inherited uniques `9xxxxx` and scenario skills included) |
| popularity | 1 |

`data\umas.json` and `data\skillnames.json` come from the uma-tools repository and provide names for file names.
The update button downloads them again.
