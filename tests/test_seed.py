"""The 2.0 definition: golden files, and a whole run with no network."""
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from datoso.domain.rules import matches
from datoso.features.exports import run_export
from datoso.seed import DatInfo
from datoso.testing import check_definition, golden, name_info, run_offline

from datoso_seed_eggman.seed import COLLECTIONS, DEFAULT, SEED, fruit_root

TESTS = Path(__file__).parent
FETCH = TESTS / 'fixtures' / 'fetch'
THREE = 'teknoparrot,fruitmachines,linuxloader'
WITH_SEGA = f'{THREE},segaalldotnet'


def test_definition():
    assert check_definition(SEED) == []


def test_golden(update_golden):
    assert golden(SEED, TESTS / 'golden', update=update_golden) == []


def test_run(tmp_path):
    run = run_offline(SEED, FETCH, tmp_path, {('EGGMAN', 'download'): WITH_SEGA})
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


def test_the_abandoned_collection_is_not_in_the_default(tmp_path):
    assert set(COLLECTIONS) - set(DEFAULT.split(',')) == {'segaalldotnet'}
    run = run_offline(SEED, FETCH, tmp_path)
    assert {path.split('/')[1] for path in run.placed} >= {'Eggman Arcade Repository', 'Fruit', 'TeknoParrot'}
    assert not [path for path in (*run.placed, *run.downloaded) if 'ALL.Net' in path]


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

    def run(download=THREE):
        file.write_text(json.dumps(data))
        return run_offline(SEED, tmp_path / 'site', tmp_path, {('EGGMAN', 'download'): download})
    return data['responses'], run


def test_a_second_fetch_extracts_nothing(site):
    answers, run = site
    for answer in answers:
        answer['headers'] = {'ETag': answer['url']}
    first, second = run(), run()
    assert second.fetched.coverage.same >= {'teknoparrot', 'fruitmachines', 'linuxloader'}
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


XML = ('<?xml version="1.0"?>\n<datafile>\n<header>\n<name>{name}</name>\n<date>{date}</date>\n</header>\n'
       '<game name="g">\n<rom name="r" size="1" crc="00000000"/>\n</game>\n</datafile>\n')
README = 'Computer/IBM/Touhou Project Collection/!README/!README (2026-05-29_RomVault).dat'
TOUHOU = [README, 'Computer/IBM/Touhou Project Collection/Fan Content/Games/Rhythm/Rhythm (2026-05-29_RomVault).dat',
          'Consoles/Nintendo/Nintendo DS/Touhou Project Collection/DS (2026-05-29_RomVault).dat']


@pytest.fixture
def touhou(site, tmp_path):
    """Add a release with folders in folders."""
    answers, run = site
    url = 'https://github.com/Eggmansworld/Datfiles/releases/download/touhou/Touhou.zip'
    with zipfile.ZipFile(tmp_path / 'site/touhou.zip', 'w') as opened:
        for name in ('!README/!README', 'Fan Content/Games/Rhythm/Rhythm', 'Other Platforms/Nintendo DS/DS'):
            opened.writestr(f'{name} (2026-05-29_RomVault).dat', XML.format(name=name.split('/')[-1], date='2025-01-01'))
    answers.append({'url': url, 'status': 200, 'body': 'touhou.zip', 'headers': {'ETag': 'touhou'}})
    listed = tmp_path / 'site' / next(one['body'] for one in answers if one['url'].endswith('Datfiles/releases?per_page=100'))
    releases = json.loads(listed.read_text())
    listed.write_text(json.dumps([*releases, {'tag_name': 'Touhou', 'assets': [{'browser_download_url': url}]}]))
    return run


def of_touhou(run):
    return [path for path in run.placed if 'Touhou' in path]


def test_only_the_chosen_collections(touhou):
    """The others are not downloaded; what was downloaded before stays, is not processed and is not missing."""
    first = touhou()
    assert {path.split('/')[0] for path in first.downloaded} - {'extras'} == set(THREE.split(','))
    second = touhou('touhou, other')
    assert (second.fetched.result, of_touhou(second)) == ('ok', TOUHOU)
    assert set(second.placed) > set(first.placed)
    assert set(second.downloaded) > set(first.downloaded)
    assert [str(one.action) for one in second.processed.results] == ['Create'] * 3
    third = touhou('linuxloader')
    assert ([str(one.action) for one in third.processed.results], third.placed) == (['Unchanged'], second.placed)
    assert of_touhou(touhou('all')) == TOUHOU


def test_a_collection_that_comes_later_waits_for_the_user(touhou, tmp_path):
    """An old download has everything: only the chosen ones go to the DatRoot."""
    touhou('all')
    shutil.rmtree(tmp_path / 'datroot')
    shutil.rmtree(tmp_path / 'store')
    assert of_touhou(touhou()) == []


def test_nothing_to_download(site):
    assert site[1]('other').fetched.result == 'failed'


def test_every_collection_has_a_rule():
    assert {rule['source'] for rule in SEED.rules} == set(COLLECTIONS)


def test_the_rules_find_the_collection_of_every_dat():
    rules = sorted(SEED.rules, key=lambda rule: rule.get('priority', 50), reverse=True)
    for file in (TESTS / 'golden').glob('*.json'):
        data = json.loads(file.read_text(encoding='utf-8'))
        for dat in data['dats']:
            if dat.get('kind') != 'folder':
                found = next((rule['source'] for rule in rules if matches(rule, dat['header'])), None)
                assert (dat['file'], found) == (dat['file'], data['source'])


def test_a_new_version_of_goodtools_is_the_same_dat():
    names = {name_info(SEED, DatInfo(f'GoodNES {version}', file=Path('x.dat')), 'goodtools')[0].name
             for version in ('v3.23b', 'v4.0')}
    assert names == {'GoodTools - GoodNES'}
