# select-photos-by-name
A script that selects photos from a folder by photo names.

The idea of the script was created when selecting wedding photos for the album. The script copies (default) or moves
photos whose names match entries from **IWantThisPicture.txt** into a new folder.

Requirements: Python 3.11+ (no extra packages), tested on 3.11 and the latest 3.15. Works on Windows, Linux and macOS.
On Windows, `py --version` shows which Python `py` uses; with the Python install manager, `py install 3.15` adds the latest one.

## Names file
Put one name (or a part of it) per line into `IWantThisPicture.txt`. Empty lines and lines starting with `#` are ignored.
Save it as UTF-8 (older Windows ANSI/cp1250 files are read too).
The file is looked up in the current folder first, then next to the script; use `-n other.txt` to point to another file.

Matching is case-insensitive and by default uses a part of the name: `img_7` finds `IMG_7.jpg` and `Wedding_IMG_7.JPG`,
but also `IMG_70.jpg`. The script prints a warning for every name that matches more than one file - check it
(or use `--dry-run`) before moving with `-m`. Use `-x` / `--exact` to compare the whole file name, with or without
the extension (`img_7` and `img_7.jpg` both find only `IMG_7.JPG`).

## How to run
```
py .\main.py
```
copies files with common image extensions from the current folder to `selected_photos-<date_time>`
and opens that folder. Default extensions:
`.jpeg .jpg .jps .jp2 .png .gif .bmp .tif .tiff .webp .heic .heif .djvu .flif .xcf .xpm .psd`
and RAW files `.cr2 .cr3 .nef .arw .orf .rw2 .raf .dng`.

| option | meaning |
|---|---|
| `-m`, `--move` | move files instead of copying |
| `-c`, `--copy` | copy files (default; cannot be used with `-m`) |
| `-p`, `--path DIR` | folder with photos (default: current folder) |
| `-e`, `--extended EXT...` | extensions to search for, with or without dot, e.g. `-e jpg png` |
| `-n`, `--names FILE` | names file (default: `IWantThisPicture.txt`) |
| `-o`, `--output DIR` | destination folder |
| `-x`, `--exact` | match the whole name without extension |
| `-d`, `--dry-run` | only print what would be copied/moved |
| `--no-open` | do not open the destination folder at the end |

Files that already exist in the destination are skipped, never overwritten. The order of arguments does not matter.

Example: check first, then move `.bmp` and `.png` files from the `photos` folder:
```
py .\main.py -m -p .\photos\ -e bmp png --dry-run
py .\main.py -m -p .\photos\ -e bmp png
Search for file formats: .bmp, .png
Names to search for (4): photo1, photo2, photo3, photo9
Files with searched extensions in photos: 3
Found photo1.bmp
Found photo2.png
Found photo3.png

Found 3 file(s); 3/4 name(s) matched.
Names NOT found (1): photo9
Move photo1.bmp to selected_photos-2026-12-09_221500
Move photo2.png to selected_photos-2026-12-09_221500
Move photo3.png to selected_photos-2026-12-09_221500
```

If one file cannot be copied/moved (e.g. it is locked), the error is printed and the other files are still processed.

Exit codes: `0` files copied/moved, `1` nothing matched, `2` wrong folder, names file or destination,
`3` some files failed.

## Tests
```
python -m pip install -r requirements-dev.txt
python -m pytest
```
