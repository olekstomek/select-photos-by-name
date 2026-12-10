# /// script
# requires-python = ">=3.11"
# ///
"""Select photos from a folder by (parts of) their names listed in a text file."""

import argparse
import locale
import os
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Iterable, Sequence
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

NAMES_FILE = 'IWantThisPicture.txt'
DEFAULT_EXTENSIONS = (
    '.jpeg', '.jpg', '.jps', '.jp2', '.png', '.gif', '.bmp', '.tif', '.tiff',
    '.webp', '.heic', '.heif', '.djvu', '.flif', '.xcf', '.xpm', '.psd',
    '.cr2', '.cr3', '.nef', '.arw', '.orf', '.rw2', '.raf', '.dng',
)


class MatchResult(NamedTuple):
    matched: list[str]
    missing: list[str]
    ambiguous: dict[str, list[str]]


def path_arg(value: str) -> Path:
    """Path('') silently means '.', so an empty -o "" would put (or with -m move) photos into the current folder."""
    if not value.strip():
        raise argparse.ArgumentTypeError('must not be empty')
    return Path(value)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Copy or move photos whose names match entries from a text file.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('-m', '--move', action='store_true', help='move files instead of copying them')
    mode.add_argument('-c', '--copy', action='store_true', help='copy files (default)')
    parser.add_argument('-e', '--extended', '--extensions', dest='extensions', nargs='+', metavar='EXT',
                        help='file extensions to search for, e.g. jpg .png (default: common image formats)')
    parser.add_argument('-p', '--path', type=path_arg, default=Path('.'),
                        help='folder with photos (default: current folder)')
    parser.add_argument('-n', '--names', type=path_arg,
                        help=f'text file with names, one per line (default: {NAMES_FILE} in the '
                             'current folder, then next to the script)')
    parser.add_argument('-o', '--output', type=path_arg,
                        help='destination folder (default: selected_photos-<timestamp> in the current folder)')
    parser.add_argument('-x', '--exact', action='store_true',
                        help='match the whole file name without extension instead of a part of it')
    parser.add_argument('-d', '--dry-run', action='store_true', help='only show what would be done')
    parser.add_argument('--no-open', action='store_true', help='do not open the destination folder at the end')
    return parser.parse_args(argv)


def normalize_extensions(extensions: Iterable[str] | None) -> tuple[str, ...]:
    """'JPG', '.jpg' and 'jpg' all become '.jpg'."""
    if not extensions:
        return DEFAULT_EXTENSIONS
    return tuple(f'.{ext}' for raw in extensions if (ext := raw.strip().lstrip('.').lower()))


def default_names_file() -> Path:
    if (local := Path(NAMES_FILE)).is_file():
        return local
    return Path(__file__).resolve().parent / NAMES_FILE


def normalize(text: str) -> str:
    """Lower-case and NFC-normalize, so 'Zdjęcie' typed on Windows matches a decomposed (NFD) name from macOS."""
    return unicodedata.normalize('NFC', text).lower()


def read_lines(path: Path) -> list[str]:
    """Read as UTF-8 (with or without BOM); fall back to the system ANSI encoding, e.g. cp1250 from old Notepad.

    locale.getencoding() (not getpreferredencoding) is used on purpose: since Python 3.15 UTF-8 mode is on
    by default and getpreferredencoding() then always says 'utf-8', which would turn 'Ślub' into '�lub'."""
    path = Path(path)
    try:
        return path.read_text(encoding='utf-8-sig').splitlines()
    except UnicodeDecodeError:
        return path.read_text(encoding=locale.getencoding(), errors='replace').splitlines()


def load_names(path: Path) -> list[str]:
    """One name per line; empty lines and lines starting with '#' are ignored. Order kept, duplicates removed."""
    names = (normalize(line.strip()) for line in read_lines(path))
    return list(dict.fromkeys(name for name in names if name and not name.startswith('#')))


def list_files(directory: Path, extensions: tuple[str, ...]) -> list[str]:
    """Names of regular files in directory with one of the extensions (case-insensitive). Original case kept."""
    return sorted(
        entry.name for entry in Path(directory).iterdir()
        if entry.is_file() and entry.name.lower().endswith(extensions)
    )


def matches(file_name: str, name: str, exact: bool) -> bool:
    full = normalize(file_name)
    if exact:
        # 'img_1' and 'img_1.jpg' both match exactly IMG_1.JPG
        return name in (full, os.path.splitext(full)[0])
    return name in full


def find_matches(files: Iterable[str], names: Sequence[str], exact: bool = False) -> MatchResult:
    """Every file is returned at most once; names matching more than one file are reported as ambiguous."""
    matched: list[str] = []
    hits_by_name: dict[str, list[str]] = {name: [] for name in names}
    for file_name in files:
        if hits := [name for name in names if matches(file_name, name, exact)]:
            matched.append(file_name)
            for name in hits:
                hits_by_name[name].append(file_name)
    return MatchResult(
        matched=matched,
        missing=[name for name, found in hits_by_name.items() if not found],
        ambiguous={name: found for name, found in hits_by_name.items() if len(found) > 1},
    )


def default_output_dir() -> Path:
    return Path(f'selected_photos-{datetime.now():%Y-%m-%d_%H%M%S}')


def transfer(files: Iterable[str], source_dir: Path, target_dir: Path,
             move: bool = False, dry_run: bool = False) -> tuple[list[str], list[str]]:
    """Copy/move files; never overwrite. Returns (done, failed). An error on one file does not stop the others."""
    action = 'Move' if move else 'Copy'
    source_dir, target_dir = Path(source_dir), Path(target_dir)
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
    done: list[str] = []
    failed: list[str] = []
    for file_name in files:
        src, dst = source_dir / file_name, target_dir / file_name
        if dst.exists():
            print(f'Skip {file_name} - already exists in {target_dir}')
            continue
        print(f'{"[dry run] " if dry_run else ""}{action} {file_name} to {target_dir}')
        if dry_run:
            done.append(file_name)
            continue
        try:
            if move:
                shutil.move(src, dst)
            else:
                shutil.copy2(src, dst)
        except OSError as error:
            print(f'ERROR {action.lower()} {file_name}: {error}', file=sys.stderr)
            failed.append(file_name)
        else:
            done.append(file_name)
    return done, failed


def open_folder(path: Path) -> None:
    try:
        match sys.platform:
            case 'win32':
                os.startfile(path)
            case 'darwin':
                subprocess.Popen(['open', path])
            case _:
                subprocess.Popen(['xdg-open', path])
    except OSError as error:
        print(f'Could not open folder {path}: {error}')


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    extensions = normalize_extensions(args.extensions)
    names_file = args.names or default_names_file()

    if not extensions:
        print('No valid extensions given with -e', file=sys.stderr)
        return 2
    if not args.path.is_dir():
        print(f'Folder not found: {args.path}', file=sys.stderr)
        return 2
    try:
        names = load_names(names_file)
    except OSError as error:
        print(f'Cannot read names file {names_file}: {error}', file=sys.stderr)
        return 2
    if not names:
        print(f'No names in {names_file}', file=sys.stderr)
        return 2

    print(f'Search for file formats: {", ".join(extensions)}')
    print(f'Names to search for ({len(names)}): {", ".join(names)}')

    files = list_files(args.path, extensions)
    print(f'Files with searched extensions in {args.path}: {len(files)}')

    matched, missing, ambiguous = find_matches(files, names, args.exact)
    for file_name in matched:
        print(f'Found {file_name}')
    print(f'\nFound {len(matched)} file(s); {len(names) - len(missing)}/{len(names)} name(s) matched.')
    if missing:
        print(f'Names NOT found ({len(missing)}): {", ".join(missing)}')
        if any(' ' in name or ',' in name for name in missing):
            print('Hint: put each name on its own line.')
    hint = 'add the extension to the name' if args.exact else 'use -x for exact names'
    for name, found in ambiguous.items():
        print(f'Warning: "{name}" matches {len(found)} files: {", ".join(found)} ({hint})')

    if not matched:
        return 1

    target = args.output or default_output_dir()
    if target.exists() and not target.is_dir():
        print(f'Destination is not a folder: {target}', file=sys.stderr)
        return 2
    _, failed = transfer(matched, args.path, target, move=args.move, dry_run=args.dry_run)
    if failed:
        print(f'{len(failed)} file(s) failed: {", ".join(failed)}', file=sys.stderr)

    if not args.dry_run and not args.no_open:
        open_folder(target)
    return 3 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
