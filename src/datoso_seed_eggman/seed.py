"""The definition of the seed."""
import json
import re
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from datoso.seed import (
    DatInfo,
    DownloadError,
    Export,
    FetchContext,
    NameContext,
    NameParts,
    SeedDefinition,
    SeedFetchError,
    SeedOption,
    SeedSettings,
    Source,
)

from datoso_seed_eggman import __description__, __version__

SITE = 'https://api.github.com/repos/Eggmansworld'
ALL_RELEASES = f'{SITE}/Datfiles/releases?per_page=100'
LATEST = {  # folder: the collections with a repository of their own
    'teknoparrot': f'{SITE}/TeknoParrot/releases/latest',
    'eggmans-arcade-repository': f'{SITE}/Eggmans-Arcade-Repository/releases/latest',
    'fruitmachines': f'{SITE}/Fruit_Machines-The-Private-Collection/releases/latest',
}
FRUIT_MACHINES = 'EggmanFruitMachines'  # its zip has no top folder
SEGA = 'segaalldotnet'  # its zip has a folder for each DAT; abandoned: its files are now in the Arcade Repository
DATS = ('.dat', '.xml')
WORKERS = 3
DAY = re.compile(r'\d{4}-\d{2}-\d{2}')
GOOD_VERSION = re.compile(r' v\d[\w.]*')
ALL = 'all'
TOUHOU = 'Touhou Project Collection'
LASERDISC = (r'^(!README|Ares|Daphne(4K|AI)?|Hypseus Singe.*|Amiga Genlock Project|MAME|Ports|Standalone'
             r'|(Extras|Video) - .*)$')


def name(dat: DatInfo, _ctx: NameContext) -> NameParts:
    """Name a collection of one DAT."""
    return NameParts(system=dat.name, system_type='Arcade', date=dat.header.get('date'))


def name_folder(dat: DatInfo, _ctx: NameContext) -> NameParts:
    """Name a collection of many DATs, with the newest date in it."""
    days = [member.header.get('date') or next(iter(DAY.findall(member.file.name)), '') for member in dat.members]
    return NameParts(system=dat.name, system_type='Arcade', date=max(days, default='') or None)


def name_fruit(dat: DatInfo, ctx: NameContext) -> NameParts:
    """Name the Fruit Machines: its folder has another name in the DatRoot."""
    return NameParts(name=FRUIT_MACHINES, system=FRUIT_MACHINES, system_type='Arcade', date=name_folder(dat, ctx).date)


def name_in(*place: str, kind: str = 'Computer', group: str = '', moved: Mapping[str, tuple[str, ...]] | None = None,
            ) -> Callable[[DatInfo, NameContext], NameParts]:
    """Return the namer of a collection: its DATs go to ``place``, in the folders of the release.

    ``group``: goes before the name, if the headers have names like ``Games``; ``moved``: ``{folder of the release:
    (system type, *place)}`` for the folders that go to another place.
    """
    def namer(dat: DatInfo, _ctx: NameContext) -> NameParts:
        folder, system_type, target = PurePosixPath(dat.folder), kind, place
        for origin, (other_type, *other) in (moved or {}).items():
            if folder.is_relative_to(origin):
                folder, system_type, target = folder.relative_to(origin), other_type, other
                break
        days = [*DAY.findall(dat.header.get('date') or ''), *DAY.findall(dat.file.name)]
        name = dat.name or ''
        if group and not name.startswith(f'{group} - '):
            name = f'{group} - {name}'
        return NameParts(system=target[0], suffixes=(*target[1:], *folder.parts), system_type=system_type,
                         name=name or None, date=max(days, default=None))
    return namer


def name_good(dat: DatInfo, ctx: NameContext) -> NameParts:
    """Name a GoodTools DAT without its version, so that a new one replaces it."""
    title = GOOD_VERSION.sub('', dat.name or '')
    parts = name_in('GoodTools', title)(replace(dat, folder=''), ctx)
    return replace(parts, prefix='Other', name=f'GoodTools - {title}')


def fruit_root(path: Path) -> Path:
    """Return the folder of the Fruit Machines that a DAT of the DatRoot is in."""
    return next((folder for folder in path.parents
                 if (folder / '!README').is_dir() and (folder / 'Games').is_dir()), path.parent)


def chosen(settings: SeedSettings) -> set[str] | None:
    """Return the collections of ``EGGMAN.download``; ``None``: all, also the abandoned one."""
    names = {one.strip().lower() for one in (settings.get('download') or DEFAULT).split(',')} - {''}
    return None if ALL in names else names


def releases(ctx: FetchContext) -> dict[str, list[str]]:
    """Return the links of each chosen collection; one that cannot be read is marked as failed."""
    wanted = chosen(ctx.settings)
    found = {}
    if wanted is None or wanted - set(LATEST):
        found = {release['tag_name'].lower(): release for release in json.loads(ctx.read(ALL_RELEASES))}
    if wanted is not None:
        if unknown := wanted - set(found) - set(LATEST):
            ctx.log.warning('Eggman has no collection %s; there is: %s', ', '.join(sorted(unknown)),
                            ', '.join(sorted({*found, *LATEST})))
        found = {tag: release for tag, release in found.items() if tag in wanted}
        for tag in wanted - unknown:
            ctx.covered(tag)
            ctx.covered(f'extras/{tag}')
    for tag, url in LATEST.items():
        if wanted is not None and tag not in wanted:
            continue
        try:
            found[tag] = json.loads(ctx.read(url))
        except (DownloadError, ValueError) as exc:
            found.pop(tag, None)
            _failed(ctx, tag, exc)
    return {tag: [asset['browser_download_url'] for asset in release['assets']] for tag, release in found.items()}


def fetch(ctx: FetchContext) -> None:
    """Download every collection: the DATs go into ``<collection>/``, the other files into ``extras/<collection>/``."""
    links = releases(ctx)

    def download(url: str) -> Path | DownloadError:
        try:
            return ctx.download(url)
        except DownloadError as exc:
            return exc
    urls = list(dict.fromkeys(url for some in links.values() for url in some))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        files = dict(zip(urls, pool.map(download, urls), strict=True))
    for tag, some in links.items():
        errors = [file for url in some if isinstance(file := files[url], DownloadError)]
        try:
            if errors:
                raise errors[0]
            _unpack(ctx, tag, [files[url] for url in some])
        except (DownloadError, SeedFetchError) as exc:
            _failed(ctx, tag, exc)


def _failed(ctx: FetchContext, tag: str, error: Exception) -> None:
    for folder in (tag, f'extras/{tag}'):
        ctx.failed(folder, error)


def _unpack(ctx: FetchContext, tag: str, files: list[Path]) -> None:
    extras = f'extras/{tag}'
    dats_same, extras_same = ctx.unchanged(files, tag), ctx.unchanged(files, extras)
    for file in files:
        if file.suffix.lower() != '.zip':
            if not extras_same:
                ctx.keep(file, extras)
            continue
        names = _names(file)
        if not dats_same and any(map(_is_dat, names)):
            _extract_dats(ctx, tag, file, names)
        if not extras_same and any(map(_is_text, names)):
            ctx.extract(file, extras, _is_text)


def _extract_dats(ctx: FetchContext, tag: str, file: Path, names: list[str]) -> None:
    if tag != SEGA:
        ctx.extract(file, f'{tag}/{FRUIT_MACHINES}' if tag == 'fruitmachines' else tag, _is_dat)
        return
    for folder in sorted({str(PurePosixPath(one).parent) for one in names if _is_dat(one)}):
        ctx.extract(file, tag, lambda one: _is_dat(one) and '/' not in one, strip='' if folder == '.' else folder)


def _names(file: Path) -> list[str]:
    try:
        with ZipFile(file) as opened:
            return opened.namelist()
    except (BadZipFile, OSError) as exc:
        msg = f'{file.name} cannot be read: {exc}'
        raise SeedFetchError(msg) from exc


def _is_dat(text: str) -> bool:
    return text.lower().endswith(DATS)


def _is_text(text: str) -> bool:
    return text.lower().endswith('.txt')


SOURCES = (
    Source('teknoparrot', name_folder, kind='folder'),
    Source('fruitmachines', name_fruit, kind='folder', copy_contents=True),
    Source('linuxloader', name),
    Source(SEGA, name),
    *(Source(folder, namer, recursive=True, resolve=False) for folder, namer in {
        'arcadeambience': name_in('Ambience', kind='Audio'),
        'bluemaxima': name_in('Flash', kind='Web', moved={
            'Kahvibreak': ('Mobile', 'Sun', 'J2ME', 'Kahvibreak')}),
        'c64ultimatetape': name_in('Commodore', 'Commodore 64', 'Eggman Tape Archive'),
        'digitoxin': name_in('IBM', 'PC and Compatibles', 'Digitoxin', group='Digitoxin'),
        'eggmans-arcade-repository': name_in('Eggman Arcade Repository', kind='Arcade'),
        'exo': name_in('exo'),
        'goodtools': name_good,
        'hvsc': name_in('High Voltage SID Collection', kind='Audio'),
        'ipodclickwheel': name_in('Apple', 'ipod', kind='Mobile'),
        'laserdisc': name_in('Laserdisc Collection', kind='Arcade', group='Laserdisc', moved={
            'Laserdisc Collection': ('Arcade', 'Laserdisc Collection'),
            'Laserdisc Supplementary': ('Arcade', 'Laserdisc Collection', 'Supplementary')}),
        'pcsx2x6': name_in('Namco', 'System 246', 'pcsx2x6', kind='Arcade'),
        'pinballpc': name_in('IBM', 'PC and Compatibles', 'Pinball'),
        'projectegg': name_in('Project EGG'),
        'rpgmaker': name_in('IBM', 'RPG Maker Archive'),
        'sharpx68000': name_in('Sharp', 'X68000', 'Eggman'),
        'touhou': name_in('IBM', TOUHOU, group='Touhou', moved={
            'Other Platforms/Nintendo DS': ('Handheld', 'Nintendo', 'Nintendo DS', TOUHOU),
            'Other Platforms/Nintendo Switch': ('Console', 'Nintendo', 'Nintendo Switch', TOUHOU),
            'Other Platforms/Sony PSP': ('Handheld', 'Sony', 'PlayStation Portable', TOUHOU)}),
        'vic20ultimatetape': name_in('Commodore', 'VIC-20', 'Eggman Tape Archive'),
    }.items()),
)
COLLECTIONS = tuple(source.folder for source in SOURCES)
DEFAULT = ','.join(one for one in COLLECTIONS if one != SEGA)


def sources(settings: SeedSettings) -> tuple[Source, ...]:
    """Return the sources; the collections that the user did not choose are not processed."""
    wanted = chosen(settings)
    return tuple(replace(source, process=wanted is None or source.folder in wanted) for source in SOURCES)


def _rule(source: str, *conditions: tuple[str, str, str], priority: int = 50) -> dict:
    return {'name': source, 'priority': priority, 'source': source,
            'rules': [{'key': key, 'operator': operator, 'value': value} for key, operator, value in conditions]}


BY_EGGMAN = {'key': 'author', 'operator': 'contains', 'value': 'Eggman'}
REPOSITORY = 'https://github.com/Eggmansworld'

SEED = SeedDefinition(
    name='eggman', prefix='eggman', description=__description__, version=__version__,
    fetch=fetch,
    sources=sources,
    rules=(
        {'name': 'Fruit Machines', 'priority': 60, 'source': 'fruitmachines', 'root': fruit_root, 'rules': [
            {'key': 'url', 'value': f'{REPOSITORY}/Fruit_Machines-The-Private-Collection'}, BY_EGGMAN]},
        {'name': 'Linux Loader', 'source': 'linuxloader', 'rules': [
            {'key': 'homepage', 'value': 'https://github.com/lindbergh-loader/linuxloader'}, BY_EGGMAN]},
        {'name': 'Sega ALL.Net', 'source': SEGA, 'rules': [
            {'key': 'author', 'operator': 'contains', 'value': 'DataMonster'}, BY_EGGMAN]},
        {'name': 'TeknoParrot', 'source': 'teknoparrot', 'rules': [
            {'key': 'name', 'operator': 'starts_with', 'value': 'TeknoParrot '}, BY_EGGMAN]},
        _rule('arcadeambience', ('author', 'contains', 'Andy Hofle')),
        _rule('bluemaxima', ('author', 'contains', 'BlueMaxima')),
        _rule('c64ultimatetape', ('author', 'contains', 'Ultimate Tape Archive'), ('name', 'contains', '64')),
        _rule('vic20ultimatetape', ('author', 'contains', 'Ultimate Tape Archive'), ('name', 'starts_with', 'VIC20')),
        _rule('digitoxin', ('author', 'contains', 'Digitoxin')),
        _rule('eggmans-arcade-repository', ('name', 'starts_with', 'Arcade Repo'), ('author', 'contains', 'Eggman')),
        _rule('exo', ('homepage', 'contains', 'retro-exo.com')),
        _rule('goodtools', ('description', 'eq', 'GoodTools Collection')),
        _rule('hvsc', ('author', 'contains', 'HVSC')),
        _rule('ipodclickwheel', ('name', 'starts_with', 'iPod Clickwheel Games')),
        _rule('laserdisc', ('name', 're', LASERDISC), ('author', 'eq', 'Eggman'),
              ('url', 'eq', f'{REPOSITORY}/Datfiles'), priority=40),
        _rule('pcsx2x6', ('name', 'starts_with', 'PCSX2x6')),
        _rule('pinballpc', ('name', 'starts_with', 'Pinball PC Games Collection')),
        _rule('projectegg', ('name', 'starts_with', 'Project EGG Collection')),
        _rule('rpgmaker', ('name', 'starts_with', 'RPG Maker Archive')),
        _rule('sharpx68000', ('description', 'eq', 'Sharp X68000 Preservation Project')),
        _rule('touhou', ('description', 'eq', TOUHOU)),
    ),
    options=(
        SeedOption('-do', '--download', kind=list, choices=(*COLLECTIONS, ALL), config='download',
                   help=f'Collections to download and process; the default is all but {SEGA}, which is abandoned'),
    ),
    exports=(Export('Extras', 'extras/**/*'),),
    backup='files',
)
