## [⬇ Download Uma Multi-tool (.zip)](https://github.com/CapyUma/Uma-Multi-tool/releases/latest/download/Uma-Multi-tool.zip)

1. Download the zip, then right-click it > **Extract All**.
2. Follow [Set Up Instructions.pdf](Set%20Up%20Instructions.pdf).
3. Double-click **Start Uma Multi-tool.pyw**.
4. Follow instructions in the set up instructions PDF included with the app to set up dependencies.
5. Read the User Guide included with the app for info on functionalities and UI layouts of the app.

# Uma Multi-tool

A fan made Umamusume data analysis interface for other fan made Umamusume databases and racesims: Hakuraku, Uma.Moe, Umalator. Coded by Claude AI.

A comprehensive set of functionalities for winning CMs.

# Functionalities:
(All dependencies are required for full functionality)

### CM Parenting
- Show detailed parent statistics, including exact spark activation chances and affinity numbers.
- Save and compare parent setups, with detailed percentage activation and expected stat and stat cap gain differences.
- Save and compare borrowed parents via friend ID.
- Display shared G1 schedule for a parent set up.
- Recommend strong parents, grandparents, or GGPs for upcoming CMs.

### CM Meta Analysis
- Show character winrates, skill usage rates, skill activation rates, average winrates by skill taken, average win rate by character, and more for upcoming CMs.
- Sample and view high winrate builds of your chosen uma and style from other trainers for upcoming CMs, save and compare them against your own aces or each other.
- Find strong decks or cards for your desired uma, style and CM using usage rates and win rates.

### Statline Optimization
- Calculate marginal lengths gained by stat and S aptitude increase.
- Calculate both full spurt rate and survival rate in one place, with debuffer simulation available.

### Live Career Info
- Tally stat and aptitude gained from inspirations in in-progress careers.
- Compare marginal length gains provided by two different trainings (for final turns of the career).
- Automatically sync statline and attributes, purchased skills, available skills for purchase and hint levels of live careers to the umalator.

### Skill Optimization
- List length gain, activation rates from race data, winrates of skills for your chosen CM and style all in one place.
- Calculate and rank skills based on their accurate to CM environment length / SP gain, automatically adjusting for discrepancies of skill activation rates in CM vs in the Umalator.
- Generate skill build recommendations optimized for upcoming CMs for in-progress careers or test builds, building from a set of manually selected skills or from scratch.

### Ace Comparison
- Syncs to your in game veteran list. Run umalator simulations without manually entering race conditions, race stat and skills.
- Search, import, and compare other trainers' CM veterans of your desired style and uma for upcoming CMs from the Hakuraku Database for comparison.
- Directly import veterans of your opponents from race replays.
- Built in stamina debuffer and velocity debuffer for testing.
- Built in preset of 16 meta CM24 aces of various styles and characters included.

### Future Proofing
- All CM1-50 and LOH1-17 race condition presets are included with the app.
- Look for upcoming CM and LOH dates from gametora and the official news with the click of a button.
- Update newly released skills and umas from gametora with the click of a button.
- Download or update required CM race data from Hakuraku with the click of a button.

LOH win rate and build analysis currently not included, as Hakuraku has no LOH data yet. Simulations work with LOH presets.

# Dependencies
Instructions for all dependencies are in the Set Up Guide.

### Mandatory Dependencies:
- Windows 10 or 11
- Umamusume global version is required, not compatible with other servers.
- Python and its websocket-client package must be installed.
- Umalator and Hakuraku (websites) provide core functionalities of this app (Race Simulation and CM Data).

### Highly Recommended Dependencies:
- horseact.dll plugin is required to import your veteran from the game.
- Umaladder Companion is required for collecting in progress career logs to adjust hint levels.
- Uma.moe API key (free) is required for the parent search tab.
