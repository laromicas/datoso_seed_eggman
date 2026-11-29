"""Rules for the 'eggman' seed."""
from datoso_seed_eggman.dats import FruitMachinesDat, LinuxLoaderDat, TeknoparrotDat

rules = [
    {
        'name': 'Fruit Machines Dat',
        '_class': FruitMachinesDat,
        'seed': 'eggman',
        'priority': 60,  # above pleasuredome's "name contains Fruit Machine" (50): this one checks the repo URL
        'rules': [
            {'key': 'url', 'operator': 'eq', 'value': 'https://github.com/Eggmansworld/Fruit_Machines-The-Private-Collection'},
            {'key': 'author', 'operator': 'contains', 'value': 'Eggman'},
        ],
    },
    {
        'name': 'Linux Loader Dat',
        '_class': LinuxLoaderDat,
        'seed': 'eggman',
        'priority': 0,
        'rules': [
            {'key': 'homepage', 'operator': 'eq', 'value': 'https://github.com/lindbergh-loader/linuxloader'},
            {'key': 'author', 'operator': 'contains', 'value': 'Eggman'},
        ],
    },
    {
        'name': 'Teknoparrot Dat',
        '_class': TeknoparrotDat,
        'seed': 'eggman',
        'priority': 0,
        'rules': [
            {
                'key': 'author',
                'operator': 'contains',
                'value': 'EggmanPEI',
            },
            {
                'key': 'homepage',
                'operator': 'eq',
                'value': 'https://discord.gg/27Bsg5BzQN',
            },
        ],
    },
]


def get_rules() -> list:
    """Get the rules."""
    return rules
