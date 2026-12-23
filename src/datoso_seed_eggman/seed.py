"""The 2.0 definition of the seed (datoso 2 uses it from phase 8 of the overhaul; until then the 1.x modules)."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from datoso.seed import (
    DatInfo,
    DownloadError,
    FetchContext,
    NameContext,
    NameParts,
    SeedDefinition,
    SeedFetchError,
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
SEGA = 'segaalldotnet'  # its zip has a folder for each DAT
DATS = ('.dat', '.xml')
WORKERS = 3
DAY = re.compile(r'\d{4}-\d{2}-\d{2}')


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


def fruit_root(path: Path) -> Path:
    """Return the folder of the Fruit Machines that a DAT of the DatRoot is in."""
    return next((folder for folder in path.parents
                 if (folder / '!README').is_dir() and (folder / 'Games').is_dir()), path.parent)


def releases(ctx: FetchContext) -> dict[str, list[str]]:
    """Return the links of each collection; one that cannot be read is marked as failed."""
    found = {release['tag_name'].lower(): release for release in json.loads(ctx.read(ALL_RELEASES))}
    for tag, url in LATEST.items():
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


BY_EGGMAN = {'key': 'author', 'operator': 'contains', 'value': 'Eggman'}
REPOSITORY = 'https://github.com/Eggmansworld'

SEED = SeedDefinition(
    name='eggman', prefix='eggman', description=__description__, version=__version__,
    fetch=fetch,
    sources=(
        Source('teknoparrot', name_folder, kind='folder'),
        Source('fruitmachines', name_fruit, kind='folder', copy_contents=True),
        Source('linuxloader', name),
        Source(SEGA, name),
    ),
    rules=(
        {'name': 'Fruit Machines', 'priority': 60, 'source': 'fruitmachines', 'root': fruit_root, 'rules': [
            {'key': 'url', 'value': f'{REPOSITORY}/Fruit_Machines-The-Private-Collection'}, BY_EGGMAN]},
        {'name': 'Linux Loader', 'source': 'linuxloader', 'rules': [
            {'key': 'homepage', 'value': 'https://github.com/lindbergh-loader/linuxloader'}, BY_EGGMAN]},
        {'name': 'Sega ALL.Net', 'source': SEGA, 'rules': [
            {'key': 'author', 'operator': 'contains', 'value': 'DataMonster'}, BY_EGGMAN]},
        {'name': 'TeknoParrot', 'source': 'teknoparrot', 'rules': [
            {'key': 'name', 'operator': 'starts_with', 'value': 'TeknoParrot '}, BY_EGGMAN]},
    ),
    backup='files',
)
