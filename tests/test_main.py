import os

import pytest

import main


@pytest.fixture
def photos(tmp_path):
    folder = tmp_path / 'photos'
    folder.mkdir()
    for name in ['IMG_1.JPG', 'IMG_12.jpg', 'photo3.png', 'notes.txt', 'DSC_0010.nef']:
        (folder / name).write_bytes(b'data-' + name.encode())
    (folder / 'subdir.jpg').mkdir()  # a folder that looks like a photo
    return folder


def write_names(tmp_path, *lines):
    path = tmp_path / 'names.txt'
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return str(path)


def run(tmp_path, photos, *extra, names=('img_1',)):
    out = tmp_path / 'out'
    code = main.main(['-p', str(photos), '-n', write_names(tmp_path, *names), '-o', str(out), '--no-open', *extra])
    return code, out


# --- load_names ---------------------------------------------------------

def test_load_names_one_per_line_ignores_comments_blank_lines_and_duplicates(tmp_path):
    path = write_names(tmp_path, '# comment', '', '  IMG 1  ', 'img 1', 'Zdjęcie_ślub')
    assert main.load_names(path) == ['img 1', 'zdjęcie_ślub']


def test_load_names_handles_utf8_bom(tmp_path):
    path = tmp_path / 'bom.txt'
    path.write_bytes('﻿IMG_1\n'.encode('utf-8'))
    assert main.load_names(str(path)) == ['img_1']


# --- extensions ---------------------------------------------------------

@pytest.mark.parametrize('given, expected', [
    (['jpg'], ('.jpg',)),
    (['.PNG', 'bmp'], ('.png', '.bmp')),
    (None, main.DEFAULT_EXTENSIONS),
])
def test_normalize_extensions(given, expected):
    assert main.normalize_extensions(given) == expected


def test_extension_without_dot_does_not_match_longer_extension(tmp_path):
    (tmp_path / 'anim.apng').write_bytes(b'x')
    (tmp_path / 'pic.png').write_bytes(b'x')
    assert main.list_files(str(tmp_path), main.normalize_extensions(['png'])) == ['pic.png']


# --- list_files ---------------------------------------------------------

def test_list_files_uses_given_folder_keeps_original_case_and_skips_dirs(photos):
    assert main.list_files(str(photos), ('.jpg',)) == ['IMG_1.JPG', 'IMG_12.jpg']


# --- find_matches -------------------------------------------------------

def test_file_matching_several_names_is_returned_once():
    matched, missing = main.find_matches(['IMG_1.JPG', 'IMG_12.jpg'], ['img_1', 'img_12'])
    assert matched == ['IMG_1.JPG', 'IMG_12.jpg']
    assert missing == []


def test_exact_mode_matches_whole_stem_only():
    matched, missing = main.find_matches(['DSC_001.jpg', 'DSC_0010.jpg'], ['dsc_001', 'dsc_999'], exact=True)
    assert matched == ['DSC_001.jpg']
    assert missing == ['dsc_999']


def test_partial_mode_is_case_insensitive():
    matched, _ = main.find_matches(['Wesele_IMG_7.jpg'], ['img_7'])
    assert matched == ['Wesele_IMG_7.jpg']


# --- main (end to end) --------------------------------------------------

def test_copy_from_other_folder_keeps_names_and_sources(tmp_path, photos):
    code, out = run(tmp_path, photos)
    assert code == 0
    assert sorted(os.listdir(out)) == ['IMG_1.JPG', 'IMG_12.jpg']
    assert (photos / 'IMG_1.JPG').exists()
    assert (out / 'IMG_1.JPG').read_bytes() == b'data-IMG_1.JPG'


def test_move_with_overlapping_names_does_not_crash(tmp_path, photos):
    code, out = run(tmp_path, photos, '-m', names=('img_1', 'img_12'))
    assert code == 0
    assert sorted(os.listdir(out)) == ['IMG_1.JPG', 'IMG_12.jpg']
    assert not (photos / 'IMG_1.JPG').exists()
    assert not (photos / 'IMG_12.jpg').exists()


def test_dry_run_changes_nothing(tmp_path, photos):
    code, out = run(tmp_path, photos, '-m', '--dry-run')
    assert code == 0
    assert not out.exists()
    assert (photos / 'IMG_1.JPG').exists()


def test_reports_names_not_found(tmp_path, photos, capsys):
    run(tmp_path, photos, names=('img_1', 'typo_123'))
    assert 'Names NOT found (1): typo_123' in capsys.readouterr().out


def test_existing_file_in_target_is_not_overwritten(tmp_path, photos):
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'IMG_1.JPG').write_bytes(b'keep me')
    run(tmp_path, photos)
    assert (out / 'IMG_1.JPG').read_bytes() == b'keep me'


def test_nothing_found_returns_1_and_creates_no_folder(tmp_path, photos):
    code, out = run(tmp_path, photos, names=('nothing_like_this',))
    assert code == 1
    assert not out.exists()


def test_missing_folder_returns_2(tmp_path):
    code = main.main(['-p', str(tmp_path / 'nope'), '-n', write_names(tmp_path, 'x'), '--no-open'])
    assert code == 2


def test_move_and_copy_together_is_rejected():
    with pytest.raises(SystemExit):
        main.parse_args(['-m', '-c'])


def test_template_names_file_selects_nothing(tmp_path, photos):
    template = os.path.join(os.path.dirname(main.__file__), 'IWantThisPicture.txt')
    code = main.main(['-p', str(photos), '-n', template, '-o', str(tmp_path / 'out'), '--no-open'])
    assert code == 1
