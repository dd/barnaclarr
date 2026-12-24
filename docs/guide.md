# User guide

[Русская версия](guide.ru.md)

What Barnaclarr does, how to install it on TrueNAS, connect it to Sonarr, Radarr and Jellyfin, and check that it works. All settings are listed in the [README](../README.md#configuration).


## What it does

Many releases, anime especially, hold more than video: dubs, commentaries, subtitles and their fonts, sorted into folders. Sonarr imports only the video, and Jellyfin finds extra tracks only when they lie next to the video and share its name.

Barnaclarr is not tied to a language or a tracker: it reads the language and the title of a track from the structure of the release. The example below has Russian dubs; English, German and others work the same way.

After each import it finds the tracks of that episode in the release, puts them next to the video under the right names, and collects the fonts. Files are not copied. They are hardlinked, so they take no disk space and the torrent keeps seeding.

**The release:**

```
[Erai-raws] Hataraku Saibou [1080p]/
├── Sound/
│   ├── AniLibria/[Erai-raws] Hataraku Saibou - 01 [1080p].mka
│   └── StudioBand/[Erai-raws] Hataraku Saibou - 01 [1080p].mka
├── Subs/
│   ├── laci/
│   │   ├── Fonts/...
│   │   ├── Надписи/[Erai-raws] Hataraku Saibou - 01 [1080p].ass
│   │   └── [Erai-raws] Hataraku Saibou - 01 [1080p].ass
│   └── SovetRomantica/
│       ├── Fonts/...
│       ├── Надписи/[Erai-raws] Hataraku Saibou - 01 [1080p].ass
│       └── [Erai-raws] Hataraku Saibou - 01 [1080p].ass
└── [Erai-raws] Hataraku Saibou - 01 [1080p].mkv
```

**The library** (Sonarr imported and renamed the video, Barnaclarr did the rest):

```
Cells at Work! (2018)/Season 01/
├── S01E01 - Pneumococcus - [JA] WEBRip-1080p.mkv
├── S01E01 - Pneumococcus - [JA] WEBRip-1080p.AniLibria.ru.mka
├── S01E01 - Pneumococcus - [JA] WEBRip-1080p.StudioBand.ru.mka
├── S01E01 - Pneumococcus - [JA] WEBRip-1080p.laci.ru.ass
├── S01E01 - Pneumococcus - [JA] WEBRip-1080p.laci Signs.ru.ass
├── S01E01 - Pneumococcus - [JA] WEBRip-1080p.SovetRomantica.ru.ass
├── S01E01 - Pneumococcus - [JA] WEBRip-1080p.SovetRomantica Signs.ru.ass
└── fonts/
    ├── LC-Chalk-Regular-ff878827e7c0bc22.ttf
    └── ...
```

Jellyfin then offers "AniLibria - Russian" and "StudioBand - Russian" in the audio menu, and "laci", "laci Signs" and so on among the subtitles. The folders in this release do not name a language, so here it comes from `BARNACLARR_DEFAULT_LANGUAGE`. The fonts also go into the shared folder `.barnaclarr-fonts`, which you can connect to Jellyfin.

Barnaclarr downloads nothing, does not rename videos and does not change the files of the release.


## Before you start

- **TrueNAS SCALE** with Sonarr and/or Radarr, a torrent client such as qBittorrent, and Jellyfin.
- **Downloads and the library in one dataset.** A hardlink is only possible inside one filesystem. For example, a `media` dataset with the folders `downloads/` and `anime/`. Details and a way to check are in [storage.md](storage.md) (in Russian).
- **Sonarr imports with hardlinks:** Settings → Media Management → Use Hardlinks instead of Copy.
- **The same paths in Sonarr and the torrent client:** both see the dataset under one path, for example `/mnt/media`.


## Quick start on TrueNAS

Below, `/mnt/tank/media` is your dataset with downloads and library, and `/mnt/tank/apps/barnaclarr` is the place for the service's own files. Replace both with your paths.

### 1. Folder for the database

Barnaclarr keeps its queue of events and the journal of created links in SQLite. In the TrueNAS shell:

```sh
sudo mkdir -p /mnt/tank/apps/barnaclarr/state
sudo chown -R 568:568 /mnt/tank/apps/barnaclarr
sudo chmod 700 /mnt/tank/apps/barnaclarr/state
```

### 2. Webhook token

A random string that Sonarr sends with every request:

```sh
openssl rand -hex 32
```

Keep it: you need it twice, in the app and in Sonarr.

### 3. Installation

Apps → Discover Apps → ⋮ → **Install via YAML**. Name the app `barnaclarr`. Take [deploy/truenas-custom-app.yaml](../deploy/truenas-custom-app.yaml) and change:

| What | Example | Meaning |
| --- | --- | --- |
| `/mnt/tank/media` in `volumes` | `/mnt/tank/media` | Your dataset; inside the container it is `/mnt/media` |
| `/mnt/tank/apps/barnaclarr/state` | | The folder from step 1 |
| `BARNACLARR_DOWNLOAD_ROOTS` | `/mnt/media/downloads/anime` | Category folders of the torrent client, separated by commas, as the container sees them |
| `BARNACLARR_LIBRARY_ROOTS` | `/mnt/media/anime` | Root folders of Sonarr, separated by commas |
| `BARNACLARR_SONARR_URL` | `http://host.docker.internal:8989` | The port Sonarr is published on in TrueNAS; if it does not connect, use the LAN IP of the NAS |
| `BARNACLARR_SONARR_API_KEY` | | Sonarr → Settings → General → API Key |
| `BARNACLARR_WEBHOOK_TOKEN` | | The string from step 2 |
| `BARNACLARR_DEFAULT_LANGUAGE` | `en`, `ru`, `de` | Language of tracks whose folders do not name one; `und` (undetermined) by default |
| `TZ` | `Europe/Berlin` | Time zone of the logs |

If you do not use Radarr, remove both `BARNACLARR_RADARR_*` lines.

Leave `BARNACLARR_DRY_RUN` at `"true"`: in this mode Barnaclarr only logs what it would do and creates nothing.

All variables are described in the [README](../README.md#configuration).

### 4. Check that it runs

The app should become Running. In the TrueNAS shell:

```sh
curl -s http://localhost:8787/health
```

`{"status": "ok"}` means that Barnaclarr runs and processes its queue. A `503` means that the queue is stuck, for example because of a database error: the reason is in the logs, and the service keeps trying to recover. If the app does not start, open its logs: a wrong setting is reported there by name.


## Sonarr

### Webhook

Sonarr → Settings → Connect → + → **Webhook**:

- **Name:** `barnaclarr`
- **Triggers:** On File Import, On File Upgrade, On Rename. Leave On Import Complete off, or the same events arrive twice.
- **Tags:** for a first test, the tag of a single series. You can remove it later.
- **Webhook URL:** `http://<NAS IP>:8787/webhook/sonarr`. The address must be reachable from the Sonarr container. The LAN IP of the NAS usually works, as does the gateway of the Docker network through which Sonarr reaches the torrent client.
- **Method:** POST
- **Username / Password:** empty.
- **Headers** (visible after Show Advanced): key `Authorization`, value `Bearer <token from step 2>`.

Press **Test**: a green check mark should appear. Save.

### Import Extra Files

Settings → Media Management → Import Extra Files. If Sonarr imports audio and subtitles too, it can take the same file name. Barnaclarr then skips that track and the job ends with an error. Remove everything Barnaclarr handles from the list of extensions:

```
srt, ass, ssa, sub, idx, mka, mp3, ac3, flac, m4a, aac
```

Keep the rest, for example `nfo, jpg, jpeg, png`. The list applies to all series. If your other series need tracks too, add their root folders to `BARNACLARR_LIBRARY_ROOTS` and their download folders to `BARNACLARR_DOWNLOAD_ROOTS`.


## Radarr

Movies work like series. You can connect both Sonarr and Radarr, or only one of them.

1. **Barnaclarr settings:** add the address and key of Radarr to `environment`, and add Radarr's download category and movie folder to the folder lists:

   ```yaml
   BARNACLARR_RADARR_URL: http://host.docker.internal:7878
   BARNACLARR_RADARR_API_KEY: <Radarr Settings > General > API Key>
   BARNACLARR_DOWNLOAD_ROOTS: /mnt/media/downloads/anime,/mnt/media/downloads/radarr
   BARNACLARR_LIBRARY_ROOTS: /mnt/media/anime,/mnt/media/movies
   ```

   Redeploy the app.
2. **Webhook in Radarr:** Settings → Connect → + → Webhook, all as in Sonarr except the address: `http://<NAS IP>:8787/webhook/radarr`. Triggers: On File Import, On File Upgrade, On Rename. The token is the same.
3. **Import Extra Files** in Radarr (Settings → Media Management): remove audio and subtitles from the list here too.

If the release holds one video outside its bonus folders, all tracks belong to it, even under other names (`Akira.rus.srt` next to `Akira.1988.1080p.BluRay.mkv`). If it holds several, such as a movie collection, a track is used only when its name matches the video's name or its number matches the number of a neighbouring video. The others are skipped with the notice `Unrecognized sidecar`. In `mappings`, movies are given by their Radarr movie ID.


## Jellyfin (optional)

This is usually not needed. If Sonarr and Radarr report imports to Jellyfin themselves (Settings → Connect), or the library has real-time monitoring on, Jellyfin sees the tracks as well. A refresh from Barnaclarr helps when tracks appear later, for example when a job succeeds on the second attempt.

Create a key in Jellyfin (Dashboard → API Keys) and add to `environment`:

```yaml
BARNACLARR_JELLYFIN_URL: http://host.docker.internal:8096
BARNACLARR_JELLYFIN_API_KEY: <key>
# Only if Jellyfin sees the same folder under another path:
BARNACLARR_JELLYFIN_PATHS: /mnt/media=/media
```

After tracks are created, the log says `jellyfin: asked to refresh …`. Jellyfin refreshes the video after a delay, about a minute by default. If Jellyfin cannot be reached, the job still counts as done and the log says `jellyfin: refresh failed`. If the request succeeds but no tracks appear, check `BARNACLARR_JELLYFIN_PATHS`: Jellyfin silently ignores a path it does not know.


## First import

### 1. Try it in dry run

Import a new episode into the test series: wait for an automatic download, or import by hand (see [typical cases](#a-release-that-sonarr-did-not-find)).

For each event the app's logs (Apps → barnaclarr → Logs) show that a job was queued. Once it is processed, they show the result, the release, the video, and the tracks with their sources:

```
[sonarr] job=12 queued: Download Black Lagoon S01E01
[sonarr] job=12 [dry-run] Download Black Lagoon S01E01: would link 3 tracks, 0 fonts
[sonarr] job=12   release: Black Lagoon
[sonarr] job=12   video:   S01E01 - The Black Lagoon [Bluray-1080p].mp4
[sonarr] job=12   + .AZAZELo.ru.mka      <- RuSound/AZAZELo/BLACK LAGOON 01.mka
[sonarr] job=12   + .MC Ent.ru.mka       <- RuSound/MC Ent/BLACK LAGOON 01.mka
[sonarr] job=12   + .Suzaku&SPAWN2.ru.mka <- RuSound/Suzaku&SPAWN2/BLACK LAGOON 01.mka
[sonarr] job=13 queued: Download The Boondocks S01E01
[sonarr] job=13 [dry-run] Download The Boondocks S01E01: nothing to import, release has only video
[sonarr] job=13   release: The Boondocks (2005) Season 1 S01 (1080p HMAX WEB-DL x265 YOGI)
[radarr] job=14 queued: Download Akira (1988)
[radarr] job=14 [dry-run] Download Akira (1988): would link 2 tracks, 1 fonts
```

- `[sonarr]` / `[radarr]`: who sent the event. Every line of the job is marked this way, errors too.
- `queued`: the event arrived and became a job with this number.
- `release`: the release folder that was searched. `video`: the library file the tracks will appear next to.
- `+`: a track, with the suffix added to the video name and the source file inside the release. Fonts are only counted.
- `-`: an old track that will be removed, for example after an upgrade.
- `!`: a notice about what was skipped and why.
- `nothing to import`: the release has only video, or none of its extra files fit this episode; then look at the `!` notices.
- `already in place`: the tracks were created earlier.
- `webhook rejected: …`: a request was not accepted, for example because of a wrong token.

With writing turned on, `linked` replaces `[dry-run] … would link`. Health checks are not logged. Set `BARNACLARR_LOG_LEVEL: DEBUG` for a full JSON report of every job.

To list the latest jobs, open the shell of the container (Apps → barnaclarr → Workloads → the `>_` icon):

```sh
barnaclarr jobs
```

The job should have `"status": "done"`.

### 2. Turn writing on

If the plan looks right: Apps → barnaclarr → Edit, set `BARNACLARR_DRY_RUN: "false"` and save.

Events processed in dry run are not repeated on their own. To carry them out, queue them again in the same shell:

```sh
barnaclarr retry --dry-run
```

This is safe: Barnaclarr creates no duplicates and does not touch files that are not its own.

### 3. Check the result

- The tracks and a `fonts/` folder are next to the episode.
- They are hardlinks: the track and its source in the release have the same inode (first number) and at least two links (second number):

  ```sh
  stat -c '%i %h %n' "<track next to the episode>" "<source in the release>"
  ```

- Jellyfin: if the tracks do not show yet, run Dashboard → Libraries → Scan All Libraries. Then open the episode and check audio and subtitles in the player.

When all is well, remove the tag from the webhook in Sonarr. Barnaclarr then works for all series.


## Track names

Language words in folder names (`ENG`, `English`, `[rus]`, `German`) become the language of the track. Service words (`Sound`, `Dub`, `Subs`, `5.1`) are dropped, and the name of the group remains:

| Path in the release | Added to the video name |
| --- | --- |
| `Audio/English Dub/….mka` | `.en.mka` |
| `Sounds/Netflix [eng]/….mka` | `.Netflix.en.mka` |
| `RUS Sound [Студийная банда]/….mka` | `.Студийная банда.ru.mka` |
| `Sound/AniLibria/….mka` | `.AniLibria.<language>.mka`, with the language from `BARNACLARR_DEFAULT_LANGUAGE` |
| `rus_dub.ac3` next to a movie | `.ru.ac3` |

Bonus folders (`Extras`, `Special`, `NCOP`, `OST` and similar) are skipped. All rules and examples are in a [separate document](matching.md).


## Typical cases

### An ordinary import

Sonarr finds, downloads and imports the episode. The webhook starts Barnaclarr, and the tracks are put in place. There is nothing to do.

### A release that Sonarr did not find

Sonarr searches by the titles in its databases, so it often misses releases that use a localized title, another language or another year. Then:

1. **Prowlarr:** find the release by hand and press Grab. Send it to a torrent client category whose folder is in `BARNACLARR_DOWNLOAD_ROOTS`, or Barnaclarr will not see it.
2. **Sonarr:** when the download is complete, press Manual Import on the series page or in Wanted → Missing (or open it in Activity → Queue if it is listed there). Choose the release folder, check that the files match the right episodes, and import.
3. Sonarr sends the same webhook as for an automatic import, and Barnaclarr adds the tracks.

The files in the release can have any names (`… - S01E04 [1080p].mkv`, `ReLIFE 04 [BDRip].mkv`): Barnaclarr ties tracks to the source video, not to the series title in Sonarr.

### Upgrade to a better version

When Sonarr replaces an episode with a better release (On File Upgrade), Barnaclarr adds the tracks of the new release and removes its old links. If the new release has no tracks, the old ones stay and the log says `Old sidecars retained`: tracks from another release may be out of sync, so the decision is yours.

### Rename

If Sonarr renames or moves an episode (On Rename), its tracks and fonts follow under the new name. The release is no longer needed for this.

### Your own titles and languages

Rules need a `config.toml`. Create a `config` folder next to `state`, put the file there and uncomment the `/config` line in the YAML:

```toml
# A group name that would otherwise turn out badly.
[[rules]]
pattern = '(?i)funi(mation)?'
group = "Funimation"
language = "en"

# A folder without a language label that holds a Japanese track.
[[rules]]
pattern = '(?i)Audio 5\.1'
language = "ja"
```

`pattern` is a regular expression for the path inside the release; later rules win. A commented example is [config.example.toml](../deploy/config.example.toml).

### Updating Barnaclarr

1. Stop the app and copy the `state` folder.
2. Set the new image tag in the app settings and start it. With the `dev` tag the setting stays the same but a fresh image must be downloaded: `pull_policy: always` or `sudo docker pull ghcr.io/dd/barnaclarr:dev` does that.
3. Check the version in the shell of the container: `barnaclarr --version`.

The journal format changed after 0.1.0. The database is converted automatically, but going back to 0.1.0 needs the copy of `state`.

### OVAs and unusual numbering

If the log says `Unrecognized sidecar, add a mapping: <path>`, Barnaclarr could not tell which episode the file belongs to (for example `Show - 13 OVA.ass`). Name it in `config.toml`:

```toml
[mappings]
"Release/Subs/Show - 13 OVA.ass" = [1234]
```

The key is the path from the download category folder. The value is the episode ID in Sonarr, not the episode number. The Sonarr API shows it at `/api/v3/episode?seriesId=<series ID>` with the `X-Api-Key` header.

### Fonts in Jellyfin

Barnaclarr collects fonts in `.barnaclarr-fonts`, but Jellyfin does not use them by itself. How to connect them is described under [Jellyfin fonts](installation.md#jellyfin-fonts) (in Russian). Mind the 20 MB limit for fallback fonts in the web client: the fonts of a single release can be larger.


## Troubleshooting

**Sonarr: `401 Unauthorized` on Test.** Barnaclarr is reachable, but the header does not match. In Headers the key must be `Authorization` and the value `Bearer <token>` with one space. The token must equal `BARNACLARR_WEBHOOK_TOKEN`, and Username and Password must be empty.

**Sonarr: cannot connect on Test.** The address is not reachable from the Sonarr container. Try the LAN IP of the NAS instead of `172.16.x.x`, or the other way round, and check that port 8787 is published in the YAML.

**The app does not start.** Open the logs. The message names the problem, for example `library_roots is required (BARNACLARR_LIBRARY_ROOTS or config.toml)` or `Webhook token must contain at least 32 characters`.

**`PermissionError` / `Permission denied`.** The service's files and folders must belong to UID 568. If secrets or `config.toml` are kept in files, fix the owner from a root shell so that the wildcard expands:

```sh
sudo sh -c 'chown 568:568 /mnt/tank/apps/barnaclarr/config/*'
```

**No tracks appeared, and the log says `[dry-run]`.** Dry run is on, see [Turn writing on](#2-turn-writing-on).

**A job in `jobs` has the status `failed`.** The `error` field and the app's log (`[sonarr] job=… attempt=… failed: …`) hold the kind of error and its text, for example `UnsafePath: Outside allowed roots: /mnt/media/...`. The other tracks of the same event are still created. A job is retried up to 12 times with growing pauses, for about 4 hours, and then stays `failed`. Common causes:

| Error | Meaning |
| --- | --- |
| `FileExistsError` | Another file already has the track's name, most often created by Sonarr through Import Extra Files. Remove the extensions from that list and delete the duplicate |
| `PermissionError` | UID 568 may not write to the series or font folder |
| `ValueError` (`Cross-filesystem hardlink forbidden`) or `OSError` (`EXDEV`) | Downloads and library are in different datasets or in separate mounts, see [storage.md](storage.md) (in Russian) |
| `UnsafePath: Outside allowed roots` | The release is in a folder missing from `BARNACLARR_DOWNLOAD_ROOTS` (another category), or the series is outside `BARNACLARR_LIBRARY_ROOTS`. Add the folder to the right variable |
| `URLError` / `HTTPError` | Sonarr did not answer: check `BARNACLARR_SONARR_URL` and the API key |

Once it is fixed, queue the job again in the shell of the container:

```sh
barnaclarr retry <id>
```

`barnaclarr jobs --status failed` lists the failed jobs, and `barnaclarr retry --failed` queues them all.

**Notices in the report:**

| Notice | What to do |
| --- | --- |
| `Unrecognized sidecar, add a mapping` | The file could not be tied to an episode: add a [mapping](#ovas-and-unusual-numbering) |
| `Ambiguous video association` | Several videos in the release fit one track: add a mapping |
| `Global font family/style conflict, local only` | Releases carry different versions of one font; the new one is only in `fonts/` next to the episode. Usually nothing needs doing |
| `Invalid font` | The font file is damaged and was skipped |
| `Unreadable font` | The font file could not be read, mostly because of permissions; it is tried again on the next import |
| `Video file is missing` | Sonarr or Radarr remembers a video that is not on disk; the others were renamed. Refresh the series or movie in Sonarr or Radarr |
| `Superseded by a newer track` | An old track with the same title was replaced by a newer version |
| `Old sidecars retained` | The new release was not fully matched, so the old tracks were kept: check them by hand |

**A track has the language `und`.** The folders of the release have no language label, and `BARNACLARR_DEFAULT_LANGUAGE` is not set.

**Jellyfin does not show the tracks.** Scan the library. Check that the track's name starts with exactly the video's name (`S01E01 - … .mkv` → `S01E01 - … .AniLibria.ru.mka`).
