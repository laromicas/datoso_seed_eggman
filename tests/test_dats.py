"""TeknoParrot folders get a date and version, so unchanged ones are skipped and re-releases are not."""

from datoso_seed_eggman.dats import TeknoparrotDat, header_field

DAT = '<?xml version="1.0"?>\n<datafile>\n<header><name>{name}</name><date>{date}</date><version></version></header>\n</datafile>\n'


def folder_with(tmp_path, name, date, extra=''):
    folder = tmp_path / name
    folder.mkdir()
    (folder / f'{name} ({date}_RomVault).dat').write_text(DAT.format(name=name, date=date) + extra, encoding='utf-8')
    return folder


def test_date_from_header_and_size_as_version(tmp_path):
    folder = folder_with(tmp_path, 'TeknoParrot Collection', '2026-11-23')
    dat = TeknoparrotDat(file=folder)
    size = next(folder.glob('*.dat')).stat().st_size
    assert (dat.get_date(), dat.get_version()) == ('2026-11-23', str(size))


def test_same_date_rerelease_gets_a_new_version(tmp_path):
    (tmp_path / 'first').mkdir()
    (tmp_path / 'fixed').mkdir()
    first = folder_with(tmp_path / 'first', 'TeknoParrot Collection', '2026-09-05')
    fixed = folder_with(tmp_path / 'fixed', 'TeknoParrot Collection', '2026-09-05', '<!-- fixed -->')
    assert TeknoparrotDat(file=first).get_version() != TeknoparrotDat(file=fixed).get_version()


def test_header_field(tmp_path):
    dat = next(folder_with(tmp_path, 'X', '2026-01-02').glob('*.dat'))
    assert (header_field(dat, 'date'), header_field(dat, 'version'), header_field(dat, 'author')) == \
        ('2026-01-02', None, None)


LINUX_LOADER = ('<?xml version="1.0"?>\n<datafile>\n<header>\n<name>Linux Loader Collection</name>\n'
                '<date>2026-11-26</date>\n<author>Eggman</author>\n'
                '<homepage>https://github.com/lindbergh-loader/linuxloader</homepage>\n</header>\n</datafile>\n')


def test_linux_loader_is_processed_and_recognized_on_import(tmp_path):
    from datoso.repositories.dat_file import DatFile
    from datoso.seeds.unknown_seed import detect_from_rules
    from datoso_seed_eggman.actions import get_actions
    from datoso_seed_eggman.dats import LinuxLoaderDat
    from datoso_seed_eggman.rules import get_rules

    assert get_actions()['{dat_origin}/linuxloader'][0]['_class'] is LinuxLoaderDat
    path = tmp_path / 'Linux Loader Collection (2026-11-26_RomVault).xml'
    path.write_text(LINUX_LOADER, encoding='utf-8')
    dat = DatFile.from_file(path)
    dat.load()
    assert detect_from_rules(dat, get_rules()) == ('eggman', LinuxLoaderDat)
    loaded = LinuxLoaderDat(file=str(path))
    assert (loaded.name, loaded.get_date()) == ('Linux Loader Collection', '2026-11-26')


def test_initial_parse_is_repeatable(tmp_path, monkeypatch):
    from datoso_seed_eggman.dats import LinuxLoaderDat
    path = tmp_path / 'Linux Loader Collection (2026-11-26_RomVault).xml'
    path.write_text(LINUX_LOADER, encoding='utf-8')
    override = {'company': 'Sega', 'system': 'Lindbergh', 'suffix': 'LinuxLoader'}

    def overrides(self):  # the systems row for (no company, 'Linux Loader Collection')
        if (self.company, self.system) == (None, 'Linux Loader Collection'):
            self.__dict__.update(override)
    monkeypatch.setattr(LinuxLoaderDat, 'overrides', overrides)
    monkeypatch.setattr(LinuxLoaderDat, 'extra_configs', lambda self, found: None)
    dat = LinuxLoaderDat(file=str(path))
    dat.initial_parse()
    dat.initial_parse()  # processing runs it again (dict(), then the path)
    assert dat.get_path() == 'Arcade/Sega/Lindbergh/LinuxLoader'


FRUIT = ('<?xml version="1.0"?>\n<datafile>\n<header>\n<name>Extras - Audio</name>\n<date>2026-11-23</date>\n'
         '<author>Eggman</author>\n<url>https://github.com/Eggmansworld/Fruit_Machines-The-Private-Collection</url>\n'
         '</header>\n</datafile>\n')


def test_fruit_machines_zip_is_extracted_into_one_collection_folder(tmp_path, monkeypatch):
    import zipfile

    from datoso_seed_eggman import fetch
    from datoso_seed_eggman.classes import GithubDatRelease
    from datoso_seed_eggman.dats import FRUIT_MACHINES
    monkeypatch.setattr(fetch.folder_helper, 'dats', tmp_path)
    monkeypatch.setattr(GithubDatRelease, 'filtered_links', lambda self: self.zip_links)  # not the user's backup
    name = 'Fruit.Machines.The.Private.Collection.2026-11-23_RomVault.zip'
    with zipfile.ZipFile(tmp_path / name, 'w') as archive:
        archive.writestr('Extras/Audio/Extras - Audio (2026-11-23_RomVault).xml', FRUIT)
        archive.writestr('Games/Reel-based FME/x/readme.txt', 'text')
    fetch.unzip_downloaded_files(GithubDatRelease('fruitmachines', [f'https://x/{name}'], FRUIT_MACHINES))
    assert (tmp_path / 'fruitmachines' / FRUIT_MACHINES / 'Extras/Audio/Extras - Audio (2026-11-23_RomVault).xml').is_file()
    assert (tmp_path / 'readme.txt').is_file()  # texts go flat into dats/, not into the DAT folder


def test_fruit_machines_import_finds_the_collection_folder(tmp_path):
    from datoso.repositories.dat_file import DatFile
    from datoso.seeds.unknown_seed import detect_from_rules
    from datoso_seed_eggman.dats import FruitMachinesDat
    from datoso_seed_eggman.rules import get_rules

    path = tmp_path / 'EggmanPrivate' / 'Extras' / 'Audio' / 'Extras - Audio (2026-11-23_RomVault).xml'
    path.parent.mkdir(parents=True)
    (tmp_path / 'EggmanPrivate' / '!README').mkdir()
    (tmp_path / 'EggmanPrivate' / 'Games').mkdir()
    path.write_text(FRUIT, encoding='utf-8')
    dat = DatFile.from_file(path)
    dat.load()
    assert detect_from_rules(dat, get_rules()) == ('eggman', FruitMachinesDat)
    assert FruitMachinesDat.root_of(path) == tmp_path / 'EggmanPrivate'  # whatever the folder is called
    assert next(rule for rule in get_rules() if rule['_class'] is FruitMachinesDat)['priority'] > 50  # pleasuredome
