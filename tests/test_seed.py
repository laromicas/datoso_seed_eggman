"""The 2.0 definition: golden files, and a whole run with no network."""
import json
import shutil
from pathlib import Path

import pytest
from datoso.features.exports import run_export
from datoso.seed import DatInfo
from datoso.testing import check_definition, golden, name_info, run_offline

from datoso_seed_eggman.seed import SEED, fruit_root

TESTS = Path(__file__).parent
FETCH = TESTS / 'fixtures' / 'fetch'


def test_definition():
    assert check_definition(SEED) == []


def test_golden(update_golden):
    assert golden(SEED, TESTS / 'golden', update=update_golden) == []


def test_run(tmp_path):
    run = run_offline(SEED, FETCH, tmp_path)
    assert (run.fetched.result, run.processed.exit_code) == ('ok', 0)
    assert run.placed == [
        'Arcade/Fruit/EggmanPrivate/!README/!README (2026-12-07_RomVault).xml',
        'Arcade/Fruit/EggmanPrivate/Extras/Audio/Extras - Audio (2026-12-07_RomVault).xml',
        'Arcade/Fruit/EggmanPrivate/Extras/BBS/Extras - BBS (2026-12-07_RomVault).xml',
        'Arcade/Namco/System N2/Sega ALL.Net Collection - Namco (2025-06-20_RomVault).dat',
        'Arcade/Other/Sega ALL.Net Collection - Other (2023-10-31_RomVault).dat',
        'Arcade/Sega ALL.Net Collection/Sega ALL.Net Collection README (2025-06-20_RomVault).dat',
        'Arcade/Sega/Lindbergh/LinuxLoader/Linux Loader Collection (2026-12-05_RomVault).xml',
        'Arcade/TeknoParrot/TeknoParrot Collection/TeknoParrot Collection (2026-12-13_RomVault).dat',
        'Arcade/TeknoParrot/TeknoParrot Supplementary/TeknoParrot Supplementary (2026-11-24_RomVault).dat',
    ]


def test_the_texts_are_exported(tmp_path):
    run_offline(SEED, FETCH, tmp_path)
    dats = next(tmp_path.rglob('extras')).parent
    written, _ = run_export(SEED.exports[0], dats, tmp_path / 'mine')
    files = [path for path in (tmp_path / 'mine').rglob('*') if path.is_file()]
    assert (written, bool(files)) == (len(files), True)


@pytest.fixture
def site(tmp_path):
    """Return the recorded answers, to change some; ``run()`` fetches from them."""
    shutil.copytree(FETCH, tmp_path / 'site')
    file = tmp_path / 'site/responses.json'
    data = json.loads(file.read_text())

    def run():
        file.write_text(json.dumps(data))
        return run_offline(SEED, tmp_path / 'site', tmp_path)
    return data['responses'], run


def test_a_second_fetch_extracts_nothing(site):
    answers, run = site
    for answer in answers:
        answer['headers'] = {'ETag': answer['url']}
    first, second = run(), run()
    assert second.fetched.coverage.same >= {'teknoparrot', 'fruitmachines', 'linuxloader', 'segaalldotnet'}
    assert (second.downloaded, second.fetched.changed) == (first.downloaded, False)


@pytest.mark.parametrize('broken', ['TeknoParrot/releases/latest', 'TeknoParrot.Collection.2026-12-13_RomVault.Rev.1.zip'])
def test_a_collection_that_fails_keeps_its_old_dats(site, broken):
    answers, run = site
    first = run()
    next(answer for answer in answers if answer['url'].endswith(broken))['status'] = 404
    second = run()
    assert second.fetched.result == 'partial'
    assert set(second.fetched.coverage.failed) == {'teknoparrot', 'extras/teknoparrot'}
    assert second.downloaded == first.downloaded


def test_a_damaged_zip_is_a_failed_collection(site, tmp_path):
    _, run = site
    (tmp_path / 'site/files/assets/Linux.Loader.Collection.2026-12-05_RomVault.zip').write_text('not a zip')
    done = run()
    assert 'cannot be read' in done.fetched.coverage.failed['linuxloader']
    assert 'Arcade/TeknoParrot/TeknoParrot Collection/TeknoParrot Collection (2026-12-13_RomVault).dat' in done.placed


def test_folder_date_and_no_version():
    old, new = (DatInfo('x', header={'date': date}, file=Path('x.dat')) for date in ('2026-01-02', '2026-03-04'))
    named = DatInfo('x', file=Path('x (2026-05-06_RomVault).dat'))
    for members, date in (((old, new), '2026-03-04'), ((old, named), '2026-05-06'), ((), None)):
        parts, _ = name_info(SEED, DatInfo('TeknoParrot Collection', format='folder', members=members), 'teknoparrot')
        assert (parts.date, parts.version) == (date, None)  # its hash says if it changed


def test_fruit_machines_folder_of_a_dat(tmp_path):
    root = tmp_path / 'EggmanPrivate'
    for folder in ('!README', 'Games', 'Extras/Audio'):
        (root / folder).mkdir(parents=True)
    assert fruit_root(root / 'Extras/Audio/x.xml') == root
    assert fruit_root(tmp_path / 'other/x.xml') == tmp_path / 'other'
