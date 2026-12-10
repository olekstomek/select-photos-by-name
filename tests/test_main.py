import os
import shutil
import unicodedata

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
    matched, missing, _ = main.find_matches(['IMG_1.JPG', 'IMG_12.jpg'], ['img_1', 'img_12'])
    assert matched == ['IMG_1.JPG', 'IMG_12.jpg']
    assert missing == []


def test_exact_mode_matches_whole_stem_only():
    matched, missing, _ = main.find_matches(['DSC_001.jpg', 'DSC_0010.jpg'], ['dsc_001', 'dsc_999'], exact=True)
    assert matched == ['DSC_001.jpg']
    assert missing == ['dsc_999']


def test_find_matches_result_has_named_fields():
    result = main.find_matches(['IMG_1.JPG', 'IMG_12.jpg'], ['img_1', 'nope'])
    assert result.matched == ['IMG_1.JPG', 'IMG_12.jpg']
    assert result.missing == ['nope']
    assert result.ambiguous == {'img_1': ['IMG_1.JPG', 'IMG_12.jpg']}


def test_partial_mode_is_case_insensitive():
    matched, _, _ = main.find_matches(['Wesele_IMG_7.jpg'], ['img_7'])
    assert matched == ['Wesele_IMG_7.jpg']


def test_exact_mode_accepts_name_with_extension():
    matched, missing, _ = main.find_matches(['IMG_1.JPG', 'IMG_12.jpg'], ['img_1.jpg'], exact=True)
    assert matched == ['IMG_1.JPG']
    assert missing == []


def test_name_matching_several_files_is_reported_as_ambiguous():
    _, _, ambiguous = main.find_matches(['IMG_1.JPG', 'IMG_12.jpg', 'IMG_2.jpg'], ['img_1', 'img_2'])
    assert ambiguous == {'img_1': ['IMG_1.JPG', 'IMG_12.jpg']}


def test_decomposed_unicode_file_name_matches_composed_name():
    nfd_name = unicodedata.normalize('NFD', 'Ślub_ż.jpg')  # how macOS may return it
    matched, _, _ = main.find_matches([nfd_name], [main.normalize('ślub_ż')])
    assert matched == [nfd_name]


def test_load_names_falls_back_to_system_encoding(tmp_path, monkeypatch):
    path = tmp_path / 'cp1250.txt'
    path.write_bytes('Ślub\n'.encode('cp1250'))
    # Windows with Python 3.15+: UTF-8 mode is on, so getpreferredencoding() says 'utf-8',
    # while getencoding() still returns the ANSI code page.
    monkeypatch.setattr(main.locale, 'getpreferredencoding', lambda do_setlocale=True: 'utf-8')
    monkeypatch.setattr(main.locale, 'getencoding', lambda: 'cp1250')
    assert main.load_names(str(path)) == ['ślub']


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


@pytest.mark.parametrize('option', ['-p', '-n', '-o'])
def test_empty_path_option_is_rejected(option):
    # Path('') would mean the current folder: with -m -o "" photos would land next to the script
    with pytest.raises(SystemExit) as error:
        main.parse_args([option, ''])
    assert error.value.code == 2


def test_move_and_copy_together_is_rejected():
    with pytest.raises(SystemExit):
        main.parse_args(['-m', '-c'])


def test_template_names_file_selects_nothing(tmp_path, photos):
    template = os.path.join(os.path.dirname(main.__file__), 'IWantThisPicture.txt')
    code = main.main(['-p', str(photos), '-n', template, '-o', str(tmp_path / 'out'), '--no-open'])
    assert code == 1


def test_warns_about_name_matching_several_files(tmp_path, photos, capsys):
    run(tmp_path, photos, '--dry-run')
    assert 'Warning: "img_1" matches 2 files: IMG_1.JPG, IMG_12.jpg' in capsys.readouterr().out


def test_one_failed_file_does_not_stop_the_rest(tmp_path, photos, monkeypatch):
    real_move = shutil.move

    def flaky_move(src, dst):
        if str(src).endswith('IMG_1.JPG'):
            raise PermissionError('locked')
        return real_move(src, dst)

    monkeypatch.setattr(main.shutil, 'move', flaky_move)
    code, out = run(tmp_path, photos, '-m', names=('img_1',))
    assert code == 3
    assert (photos / 'IMG_1.JPG').exists()
    assert os.listdir(out) == ['IMG_12.jpg']


def test_output_that_is_a_file_returns_2(tmp_path, photos):
    out = tmp_path / 'out'
    out.write_text('not a folder')
    code, _ = run(tmp_path, photos)
    assert code == 2


def test_exact_mode_warning_does_not_suggest_exact_mode(tmp_path, photos, capsys):
    (photos / 'IMG_1.png').write_bytes(b'data')
    run(tmp_path, photos, '-x', '--dry-run')
    out = capsys.readouterr().out
    assert 'Warning: "img_1" matches 2 files: IMG_1.JPG, IMG_1.png (add the extension to the name)' in out


@pytest.mark.parametrize('extensions', [['.'], [' ']])
def test_no_valid_extensions_returns_2(tmp_path, photos, extensions):
    code, out = run(tmp_path, photos, '-e', *extensions)
    assert code == 2
    assert not out.exists()
