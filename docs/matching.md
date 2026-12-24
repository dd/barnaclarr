# How tracks are matched and named

[Русская версия](matching.ru.md)


## Where tracks are searched

A release is the first folder inside a download category. If `BARNACLARR_DOWNLOAD_ROOTS` is `/mnt/media/downloads/anime` and the video is in `/mnt/media/downloads/anime/Release/...`, only `Release` is searched.

So list the folders of single categories, not their common parent. A video that lies directly in a category folder counts as a single-file release: the files next to it belong to other releases.


## Which video a track belongs to

These are checked in order:

1. **A manual mapping** from `[mappings]`.
2. **The full video name** at the start of the track name: `Video.ass`, `Video.AniStar.mka`.
3. **The number among neighbouring files.** `ReLIFE 01.mka` fits `ReLIFE 01 [BDRip].mkv`, whatever the naming scheme is.
4. **`S01E01` or an absolute number**, according to Sonarr.

Movies are simpler: if the release holds one video, all tracks belong to it, whatever they are called. If it holds several, the name or the number must match.

A track is skipped, with a line in the log, if several videos fit or none does. Numbers such as `12.5` do not belong to episode 12. Files for several episodes (`E01-E02`) and names like `13 OVA` need a manual mapping, unless they carry the name of the video.


## What is skipped

- **Bonus folders:** `Extras`, `Special`, `SPs`, `Omake`, `BD menu`, `Scan`, `NCOP`, `NCED`, `OST` and similar. If the imported video itself comes from such a folder, its tracks are taken from there.
- **A `BD` or `DVD` folder,** if there is another video outside such folders. Otherwise it counts as the release itself.
- **`sample` videos** and the `Sample` folder.
- **Symbolic links.**
- **An `idx` without its `sub`,** and a binary `sub` without its `idx`.


## Title and language

A track is named `<video name>.<title>.<language>.<forced or sdh>.<extension>`.

**The language** comes from words such as `ENG`, `English`, `[rus]`, `German` or `Русские`. A deeper folder wins. If no language is found, `BARNACLARR_DEFAULT_LANGUAGE` is used.

**The title** is the label in the file name after the video name. If there is none, it is the deepest folder that has a name of its own. Names from different places are never merged. Service words (`Sound`, `Dub`, `Subs`, `Озвучка`, `Full`, `5.1`, `DTS`) are dropped.

| Path in the release | Added to the video name |
| --- | --- |
| `Audio/English Dub/….mka` | `.en.mka` |
| `Sounds/Netflix [eng]/….mka` | `.Netflix.en.mka` |
| `ENG Subs/Crunchyroll ENG/….ass` | `.Crunchyroll.en.ass` |
| `RuSound/Suzaku&SPAWN2/….mka` | `.Suzaku&SPAWN2.ru.mka` |
| `RUS Sound [Студийная банда]/….mka` | `.Студийная банда.ru.mka` |
| `Russian Subtitles [Reanimedia]/Full [ass]/….ass` | `.Reanimedia.ru.ass` |
| `RUS Subs/RS/<video>.RikuSempai.rus.ass` | `.RikuSempai.ru.ass` |
| `Subs/GJM/Signs & Songs/….ass` | `.GJM Signs.<language>.ass` |
| `Sound/AniLibria/….mka` | `.AniLibria.<language>.mka` |

`<language>` here is the value of `BARNACLARR_DEFAULT_LANGUAGE`.

Next to a movie the file name itself counts too. The movie title and words such as `1080p` or `BluRay` are dropped:

| File next to the movie | Added to the video name |
| --- | --- |
| `english.dts` | `.en.dts` |
| `rus_dub.ac3` | `.ru.ac3` |
| `english 5.1.dts` | `.en.dts` |
| `Rus Nemahov.ac3` | `.Nemahov.ru.ac3` |
| `nemahov-ac3.dts` | `.nemahov.<language>.dts` |

`Signs`, `Inscriptions` and `Надписи` add `Signs` to the title but do not set the `forced` flag: signs should not always be forced on. If two tracks end up with the same name, the second one gets a number. An `idx` and `sub` pair keeps one name.


## Your own rules

They need a `config.toml` in the folder mounted as `/config`:

```toml
# pattern is a regular expression for the path inside the release.
# If several rules match, the last one wins.
[[rules]]
pattern = '(?i)funi(mation)?'
group = "Funimation"
language = "en"

# Path from the category folder -> Sonarr episode IDs, or a Radarr movie ID.
[mappings]
"Release/Subs/Show - 13 OVA.ass" = [1234]
```

The episode ID is not the episode number. The Sonarr API shows it at `/api/v3/episode?seriesId=<series ID>`. If a video holds several episodes, list the IDs of all of them.

The file is read at startup: restart the app after a change.


## Fonts

A font is named after the real family and style stored inside the file, not after the file name. Identical fonts are not repeated.

If releases carry different versions of one font, only the first goes into the shared folder. The others stay in `fonts/` next to their video, and the log has a notice. A damaged font is skipped and does not stop the import.

The shared folder is never cleaned up automatically, because several series may need the same font. Attachments inside an `.mkv` are not extracted.


## Upgrades and renames

- **Upgrade to a better release.** The new tracks replace the old links. If the new release has no tracks, or some of its files are not recognized, the old links stay and the log says `Old sidecars retained`. They may be out of sync with the new video, so the decision is yours.
- **Rename.** Tracks and fonts move with the video. If an earlier upgrade left an old track with the same title, the newer one is kept.
