# Barnaclarr

<img src="docs/images/icon.svg" alt="" width="96" align="right">

Barnaclarr adds extra audio tracks, subtitles and fonts from a torrent to your media library. It works together with Sonarr (series) and Radarr (movies).

**The problem.** Many torrents, especially anime, keep dubs and subtitles in separate folders. Sonarr and Radarr import only the video. Jellyfin does not see the other files, because they must be next to the video and have the same name.

**The solution.** After each import, Barnaclarr finds these files and puts them next to the video:

```
Release/                                  Library/Season 01/
├── Sound/AniLibria [rus]/Show - 01.mka   ├── S01E01 - Title.AniLibria.ru.mka
├── ENG Subs/Commie/Show - 01.ass         ├── S01E01 - Title.Commie.en.ass
└── Show - 01.mkv                         └── S01E01 - Title.mkv  (imported by Sonarr)
```

Files are not copied. Barnaclarr creates hardlinks: a hardlink is a second name for the same file. It uses no extra disk space, and the torrent continues to seed.

Barnaclarr has no web interface. It runs in the background, on TrueNAS SCALE or in Docker. Tested with TrueNAS SCALE 25.10, Sonarr 5.0.0.2701 and Jellyfin 12.2. It uses the `/api/v3` API, which Sonarr v4 also has.

**Documentation**

- **User guide: [English](docs/guide.md) | [Русский](docs/guide.ru.md).** Start here: installation, settings, common problems
- Track names and rules: [English](docs/matching.md) | [Русский](docs/matching.ru.md)
- Only in Russian: [storage requirements](docs/storage.md), [installation details](docs/installation.md), [test report](docs/testing.md)
- Files for installation: [TrueNAS YAML](deploy/truenas-custom-app.yaml), [Docker Compose](deploy/compose.yaml) with [.env](deploy/.env.example), [config.toml](deploy/config.example.toml) (optional)


## Requirements

- Downloads and the media library are in **one dataset** (one filesystem). Hardlinks do not work between different datasets.
- The container gets this dataset as **one mount**. Two separate mounts do not work.
- Sonarr, Radarr, the torrent client and Barnaclarr use the same path for this dataset, for example `/mnt/media`.
- Hardlinks are turned on in Sonarr and Radarr: Settings → Media Management → Use Hardlinks instead of Copy.
- The container user (568:568 by default) can read the downloads and write to the library.


## How it works

1. Sonarr or Radarr imports, upgrades or renames a video and sends a message (webhook) to Barnaclarr.
2. Barnaclarr looks for audio, subtitles and fonts in the torrent folder.
3. It finds the right video for each file: by your own rule, by the file name or by the episode number. If it is not sure, it skips the file and writes the reason to the log.
4. It creates a hardlink next to the video. The name is `<video name>.<title>.<language>.<extension>`, for example `S01E01 - Title.AniLibria.ru.mka`.
5. Fonts go to the `fonts/` folder next to the video and to one shared folder.
6. If you set up Jellyfin, Barnaclarr asks it to refresh this video.

**Upgrade:** new tracks replace the old ones. **Rename:** tracks are renamed together with the video, even if the torrent is already deleted.

**Errors:** an error with one track does not stop the others. Barnaclarr tries again up to 12 times, for about 4 hours. After that the job has the status `failed`, and you can start it again.

**File types:**

- audio: `mka aac ac3 eac3 flac opus ogg mp3 m4a dts wav`
- subtitles: `ass ssa srt sub idx vtt sup smi`
- fonts: `ttf otf ttc otc`

Barnaclarr does not open archives and does not take tracks out of `.mkv` files.


## Safety

- Barnaclarr does not change the files in the torrent.
- It does not replace or delete files that it did not create. If you replace its link with your own file, it does not touch your file.
- It writes only to the library folders and the font folder from your settings.
- Test mode (dry run) is on by default: Barnaclarr only writes its plan to the log and creates nothing.
- The webhook is protected by a secret token (32 characters or more). Tokens and API keys are never written to the log.
- The container works without root and without access to Docker.

**Do not edit the added tracks.** They are the same files that the torrent uses, so an edit breaks the torrent.


## Configuration

All settings are environment variables. Use paths as the container sees them. To write several folders, separate them with commas. If a path contains a comma, use a JSON array.

| Variable | Required | Meaning |
| --- | --- | --- |
| `BARNACLARR_DOWNLOAD_ROOTS` | yes | Download folders of the torrent client, one for each category, for example `/mnt/media/downloads/anime` |
| `BARNACLARR_LIBRARY_ROOTS` | yes | Library folders (root folders in Sonarr and Radarr) |
| `BARNACLARR_FONT_ROOT` | yes | Shared folder for fonts, in the same dataset |
| `BARNACLARR_SONARR_URL`, `BARNACLARR_SONARR_API_KEY` | for Sonarr | Sonarr address and API key. The container must be able to open this address |
| `BARNACLARR_RADARR_URL`, `BARNACLARR_RADARR_API_KEY` | for Radarr | The same for Radarr |
| `BARNACLARR_WEBHOOK_TOKEN` | yes | Secret token: a random string, 32 characters or more |
| `BARNACLARR_DRY_RUN` | no, `true` | `true`: only show the plan in the log. `false`: create the files |
| `BARNACLARR_DEFAULT_LANGUAGE` | no, `und` | Language to use when Barnaclarr cannot find it in the names, for example `en` or `ru` |
| `BARNACLARR_JELLYFIN_URL`, `BARNACLARR_JELLYFIN_API_KEY` | no | Jellyfin address and API key, to refresh videos after changes |
| `BARNACLARR_JELLYFIN_PATHS` | no | Only if Jellyfin uses a different path for the library: `/mnt/media=/media` |
| `BARNACLARR_LOG_LEVEL` | no, `INFO` | `DEBUG` writes more details to the log |
| `BARNACLARR_PORT` | no, `8787` | Port inside the container |
| `BARNACLARR_DATABASE` | no, `/state/sidecar.sqlite3` | Database file. Do not delete it when you update |
| `BARNACLARR_API_VERSION`, `BARNACLARR_MAX_FILES` | no | Usually you do not need to change them (`v3` and `20000`) |
| `BARNACLARR_CONFIG` | no | Path to `config.toml`, by default `/config/config.toml` |

You need Sonarr, Radarr or both.

You can keep the API keys and the token in files: add `_FILE` to the variable name and write the path to the file. Your own rules for names go to `config.toml`, see [Your own rules](docs/matching.md#your-own-rules).


## Commands

Run these commands in the container shell:

```sh
barnaclarr --version
barnaclarr jobs                     # latest jobs
barnaclarr jobs --status failed     # only failed jobs
barnaclarr retry 123                # start job 123 again
barnaclarr retry --failed           # start all failed jobs again
barnaclarr retry --dry-run          # do the jobs that were only planned in test mode
```


## Updating

1. Stop the app.
2. Copy the `state` folder. This is your backup.
3. Start the new version.

The new version changes the 0.1.0 database automatically. If you want to go back to 0.1.0, you need the backup.


## Roadmap

- [ ] Add tracks to videos that were imported before Barnaclarr was installed
- [ ] Delete tracks when Sonarr or Radarr deletes the video
- [ ] Get the exact torrent from qBittorrent
- [ ] Support different paths in Sonarr, Radarr and Barnaclarr
- [ ] Delete old jobs automatically
- [ ] Import extras (openings, endings, promos) to subfolders
- [ ] Optional `forced` flag for subtitles with signs
- [ ] App in the TrueNAS catalog
- [ ] Translate the storage and installation pages into English


## Development

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

The tests do not need Sonarr, Radarr or Jellyfin.

Each push to `dev` publishes the image `ghcr.io/dd/barnaclarr:dev`.

To release a new version, change the version in `pyproject.toml` and merge `dev` into `master`. GitHub Actions then publishes the images `X.Y.Z`, `X.Y` and `latest` and creates a GitHub release.


## License

[Mozilla Public License 2.0](LICENSE)
