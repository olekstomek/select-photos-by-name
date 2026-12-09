"""Select photos from a folder by (parts of) their names listed in a text file."""

import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime

NAMES_FILE = 'IWantThisPicture.txt'
DEFAULT_EXTENSIONS = (
    '.jpeg', '.jpg', '.jps', '.jp2', '.png', '.gif', '.bmp', '.tif', '.tiff',
    '.webp', '.heic', '.heif', '.djvu', '.flif', '.xcf', '.xpm', '.psd',
    '.cr2', '.cr3', '.nef', '.arw', '.orf', '.rw2', '.raf', '.dng',
)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description='Copy or move photos whose names match entries from a text file.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('-m', '--move', action='store_true', help='move files instead of copying them')
    mode.add_argument('-c', '--copy', action='store_true', help='copy files (default)')
    parser.add_argument('-e', '--extended', '--extensions', dest='extensions', nargs='+', metavar='EXT',
                        help='file extensions to search for, e.g. jpg .png (default: common image formats)')
    parser.add_argument('-p', '--path', default='.', help='folder with photos (default: current folder)')
    parser.add_argument('-n', '--names', help='text file with names, one per line (default: {} in the '
                                              'current folder, then next to the script)'.format(NAMES_FILE))
    parser.add_argument('-o', '--output', help='destination folder (default: selected_photos-<timestamp> '
                                               'in the current folder)')
    parser.add_argument('-x', '--exact', action='store_true',
                        help='match the whole file name without extension instead of a part of it')
    parser.add_argument('-d', '--dry-run', action='store_true', help='only show what would be done')
    parser.add_argument('--no-open', action='store_true', help='do not open the destination folder at the end')
    return parser.parse_args(argv)


def normalize_extensions(extensions):
    """'JPG', '.jpg' and 'jpg' all become '.jpg'."""
    if not extensions:
        return DEFAULT_EXTENSIONS
    return tuple('.' + ext.strip().lstrip('.').lower() for ext in extensions if ext.strip().lstrip('.'))


def default_names_file():
    if os.path.isfile(NAMES_FILE):
        return NAMES_FILE
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), NAMES_FILE)


def load_names(path):
    """One name per line; empty lines and lines starting with '#' are ignored. Order kept, duplicates removed."""
    names = []
    with open(path, encoding='utf-8-sig') as source:
        for line in source:
            name = line.strip().lower()
            if name and not name.startswith('#') and name not in names:
                names.append(name)
    return names


def list_files(directory, extensions):
    """Regular files in directory with one of the extensions (case-insensitive). Original names are kept."""
    return sorted(
        name for name in os.listdir(directory)
        if os.path.isfile(os.path.join(directory, name)) and name.lower().endswith(extensions)
    )


def matches(file_name, name, exact):
    stem = os.path.splitext(file_name)[0].lower()
    return stem == name if exact else name in file_name.lower()


def find_matches(files, names, exact=False):
    """Return (matched files, names that matched nothing). Every file is returned at most once."""
    matched = []
    used_names = set()
    for file_name in files:
        hits = [name for name in names if matches(file_name, name, exact)]
        if hits:
            matched.append(file_name)
            used_names.update(hits)
    missing = [name for name in names if name not in used_names]
    return matched, missing


def default_output_dir():
    return 'selected_photos-' + datetime.now().strftime('%Y-%m-%d_%H%M%S')


def transfer(files, source_dir, target_dir, move=False, dry_run=False):
    action = 'Move' if move else 'Copy'
    if not dry_run:
        os.makedirs(target_dir, exist_ok=True)
    done = []
    for file_name in files:
        src = os.path.join(source_dir, file_name)
        dst = os.path.join(target_dir, file_name)
        if os.path.exists(dst):
            print('Skip {} - already exists in {}'.format(file_name, target_dir))
            continue
        print('{}{} {} to {}'.format('[dry run] ' if dry_run else '', action, file_name, target_dir))
        if not dry_run:
            if move:
                shutil.move(src, dst)
            else:
                shutil.copy2(src, dst)
        done.append(file_name)
    return done


def open_folder(path):
    try:
        if sys.platform.startswith('win'):
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
    except OSError as error:
        print('Could not open folder {}: {}'.format(path, error))


def main(argv=None):
    args = parse_args(argv)
    extensions = normalize_extensions(args.extensions)
    names_file = args.names or default_names_file()

    if not os.path.isdir(args.path):
        print('Folder not found: {}'.format(args.path), file=sys.stderr)
        return 2
    try:
        names = load_names(names_file)
    except OSError as error:
        print('Cannot read names file {}: {}'.format(names_file, error), file=sys.stderr)
        return 2
    if not names:
        print('No names in {}'.format(names_file), file=sys.stderr)
        return 2

    print('Search for file formats: {}'.format(', '.join(extensions)))
    print('Names to search for ({}): {}'.format(len(names), ', '.join(names)))

    files = list_files(args.path, extensions)
    print('Files with searched extensions in {}: {}'.format(args.path, len(files)))

    matched, missing = find_matches(files, names, args.exact)
    for file_name in matched:
        print('Found ' + file_name)
    print('\nFound {} file(s); {}/{} name(s) matched.'.format(len(matched), len(names) - len(missing), len(names)))
    if missing:
        print('Names NOT found ({}): {}'.format(len(missing), ', '.join(missing)))

    if not matched:
        return 1

    target = args.output or default_output_dir()
    transfer(matched, args.path, target, move=args.move, dry_run=args.dry_run)

    if not args.dry_run and not args.no_open:
        open_folder(target)
    return 0


if __name__ == '__main__':
    sys.exit(main())
