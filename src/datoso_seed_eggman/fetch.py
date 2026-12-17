"""Fetch and download DAT files."""

import json
import shutil
import urllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

from datoso.configuration.folder_helper import Folders
from datoso.helpers.download import DownloadProgress, downloader
from datoso.helpers.file_utils import copy_path, move_path

from datoso_seed_eggman import __prefix__
from datoso_seed_eggman.classes import GithubDatRelease
from datoso_seed_eggman.dats import FRUIT_MACHINES

folder_helper = Folders(seed=__prefix__)

def unzip_downloaded_files(release: GithubDatRelease) -> None:
    """Unzip downloaded files."""
    files = [release.file_from_link(link) for link in release.filtered_links() if link.endswith('.zip')]
    for file in files:
        if Path.exists(folder_helper.dats / file):
            target = folder_helper.dats / release.tag / (release.folder or '')
            target.mkdir(parents=True, exist_ok=True)
            with ZipFile(folder_helper.dats / file) as zip_file:
                extract_dats_and_texts(zip_file, target, folder_helper.dats)


def extract_dats_and_texts(zip_file: ZipFile, dat_folder: Path, text_folder: Path) -> None:
    """Extract DATs keeping their folders, and .txt files flat into text_folder (so they aren't copied as DATs)."""
    names = zip_file.namelist()
    zip_file.extractall(dat_folder, members=[name for name in names if name.lower().endswith(('.dat', '.xml'))])
    for name in names:
        if name.lower().endswith('.txt'):
            with zip_file.open(name) as source, (text_folder / Path(name).name).open('wb') as target:
                shutil.copyfileobj(source, target)


def download_dat(href: str, folder: Path, progress: DownloadProgress) -> None:
    """Download a DAT file."""
    file_name = href.rsplit('/', maxsplit=1)[-1]
    downloader(url=href, destination=folder / file_name, progress=progress)

def download_dats(links: list, folder: Path) -> None:
    """Create a thread for each download."""
    with DownloadProgress(total=len(links), description=f'{len(links)} DAT file(s)') as progress, \
            ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(download_dat, href, folder, progress) for href in links
        ]
        for future in futures:
            future.result()


def backup_downloaded_files(files: list, folder_helper: Folders) -> None:
    """Backup downloaded files."""
    for file in files:
        file_name = file.rsplit('/', maxsplit=1)[-1]
        if file.endswith('.zip'):
            move_path(folder_helper.dats / file_name, folder_helper.backup)
        else:
            copy_path(folder_helper.dats / file_name, folder_helper.backup)

def get_folder_file(link: str) -> list:
    """Extract folder file from link."""
    return link.split('/')[-2:]


def fetch() -> None:
    """Fetch and download DAT files."""
    #Get all releases
    releases_url = 'https://api.github.com/repos/Eggmansworld/Datfiles/releases?per_page=100'
    repo_releases = {  # tag: (latest release URL, folder to extract into, for zips without a top folder)
        'teknoparrot': ('https://api.github.com/repos/Eggmansworld/TeknoParrot/releases/latest', None),
        'eggmans-arcade-repository': (
            'https://api.github.com/repos/Eggmansworld/Eggmans-Arcade-Repository/releases/latest', None),
        'fruitmachines': ('https://api.github.com/repos/Eggmansworld/Fruit_Machines-The-Private-Collection/releases/latest',
                          FRUIT_MACHINES),
    }
    response = urllib.request.urlopen(releases_url)
    releases = json.loads(response.read())
    all_releases = [GithubDatRelease.from_release(release) for release in releases]
    for tag, (release, folder) in repo_releases.items():
        all_releases.append(GithubDatRelease.from_repo(tag, release, folder))

    list_of_links = [release.filtered_links() for release in all_releases if len(release.filtered_links()) > 0]
    link_list = [item for sublist in list_of_links for item in sublist]

    folder_helper.clean_dats()
    folder_helper.create_all()
    download_dats(links=link_list, folder=folder_helper.dats)

    for release in all_releases:
        unzip_downloaded_files(release)

    backup_downloaded_files(files=link_list, folder_helper=folder_helper)
