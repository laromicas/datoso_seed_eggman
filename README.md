![Datoso](https://github.com/laromicas/datoso/blob/master/bearlogo.png?raw=true)

# Datoso Seed Eggman

[Datoso](https://github.com/laromicas/datoso) is a Python command line tool that downloads DAT files and organizes
them into a [ROMVault](https://www.romvault.com/)-compatible DatRoot.
This seed adds the DATs curated by Eggman for arcade, computer and console collections.

## What it fetches

The GitHub release assets of:

- [Eggmansworld/Datfiles](https://github.com/Eggmansworld/Datfiles): eXo, GoodTools, High Voltage SID Collection,
  C64/VIC20 tape archives, Laserdisc, Project EGG, Touhou, Sega ALL.Net and more.
- [Eggmansworld/TeknoParrot](https://github.com/Eggmansworld/TeknoParrot): the TeknoParrot Collection.
- [Eggmansworld/Fruit_Machines-The-Private-Collection](https://github.com/Eggmansworld/Fruit_Machines-The-Private-Collection):
  Fruit Machines, The Private Collection, Eggman's own collection (its `!README`, `Extras` and `Games` go to
  `Arcade/Fruit/EggmanPrivate/`, processed like TeknoParrot).
- [Eggmansworld/Eggmans-Arcade-Repository](https://github.com/Eggmansworld/Eggmans-Arcade-Repository).

Fetching is incremental: assets already in the seed's `backup/` folder are not downloaded again (delete it to force a
full download). GitHub limits unauthenticated API calls to 60 per hour.

Pick the collections with `-do/--download` (config `EGGMAN.download`). The default is every
collection but `segaalldotnet`: `arcadeambience`, `bluemaxima`, `c64ultimatetape`, `digitoxin`,
`eggmans-arcade-repository`, `exo`, `fruitmachines`, `goodtools`, `hvsc`, `ipodclickwheel`, `laserdisc`, `linuxloader`,
`pcsx2x6`, `pinballpc`, `projectegg`, `rpgmaker`, `sharpx68000`, `teknoparrot`, `touhou` and `vic20ultimatetape`.
`segaalldotnet` is abandoned: its files are now in `eggmans-arcade-repository`. `all` takes it too.
The DATs of all of them need about 5 GB. To take only what you want:
`datoso config --set EGGMAN.download teknoparrot,fruitmachines,linuxloader --yes`.
A collection that is not chosen is not downloaded or processed; its old DATs stay.

If you already have these DATs in your DatRoot, run `datoso import` first, so that new versions replace the old ones.

The text files of the releases can go to a folder of yours after each fetch:
`datoso config --set EGGMAN.ExportExtras /my/folder --yes`.

## Installation

Requires Python 3.11+. Use pip (a virtual environment is recommended):

```bash
pip install datoso-seed-eggman
pip install "datoso[eggman]"   # same, through datoso's extras (also in "datoso[all]")
```

## Usage

```bash
datoso eggman --fetch --process   # or -f -p
datoso eggman -f -p -do exo,touhou   # these collections, for this run
datoso config --set EGGMAN.download teknoparrot,exo   # always
datoso eggman -h                  # every option
```

See [Datoso](https://github.com/laromicas/datoso) for configuration and the other commands.

## Contributing

Pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.
Please make sure to update tests as appropriate.

## License

[MIT](https://choosealicense.com/licenses/mit/)
