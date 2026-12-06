# Holtenbronx Wizard

> **Eén klik en Kodi staat klaar.** De Holtenbronx Wizard is een open-source Kodi-add-on die de **NOVA-build** automatisch installeert en onderhoudt.

## Wat is de NOVA-build?

De NOVA-build is een kant-en-klare, Nederlandstalige Kodi-omgeving voor IPTV:

- **skin.nova** — een donkere, rustige skin (gebaseerd op Kodi Estuary) met IPTV-menu's.
- **Xstraem** — live tv per land, films & series met Nederlandse info, terugkijken en tv-gids.
- **PVR IPTV Simple** — live tv in Kodi's TV-sectie met programmagids.
- Smart playlists, favorieten en skin-instellingen, allemaal vooraf geregeld.

## Wat de wizard doet

- **Installeer NOVA-build** — downloadt de build-zip en plaatst automatisch:
  skin, Xstraem + repository, favorieten, smart playlists en instellingen.
  Daarna zet hij de NOVA-skin aan, schakelt Xstraem in én opent HTTP-besturing (poort 8080).
- **Onderhoud** — ruimt eenvoudig pakketten, thumbnails en cache op.

> De build bevat **geen** zenders, accounts of providergegevens. Die voer je zelf in Xstraem in.

## Installeren (aanbevolen: via repository)

1. Download `repository.holtenbronx-1.0.0.zip` (uit deze repository).
2. Kodi → *Add-ons* → *Installeren vanuit zip* → kies de repository-zip.
3. *Installeren vanuit repository* → **Holtenbronx Repository** → Programma → **Holtenbronx Wizard** → Installeren.
4. Open: *Add-ons* → *Program-add-ons* → **Holtenbronx Wizard** → *Installeer NOVA-build*.

Werkt op Windows, Android/TV en Xbox. Xstraem installeer je op dezelfde manier via de repository.

> Liever losse zip? Gebruik `plugin.program.novawizard-1.0.0.zip` hierboven.

## De build-zip

`build/nova-build.zip` wordt door de wizard gedownload. Inhoud:

| In de build | Gaat naar |
|---|---|
| `skin.nova/` | `addons/skin.nova` |
| `plugin.video.xstraem/` | `addons/plugin.video.xstraem` |
| `repository.xstraem/` | `addons/repository.xstraem` |
| `favourites.xml` | `userdata/favourites.xml` |
| `playlists/*.xsp` | `userdata/playlists/` |
| `skin-settings.xml` | `userdata/addon_data/skin.nova/settings.xml` |

## Build bijwerken

Pas `build/nova-build.zip` aan en commit/push. De wizard haalt dan automatisch de
nieuwste versie op. Wil je de build ergens anders hosten? Pas de *build-URL* aan
in de instellingen van de wizard.

## Structuur

```
plugin.program.novawizard/
├── addon.xml
├── default.py
├── resources/
│   ├── settings.xml
│   └── lib/
│       ├── buildinfo.py      (constanten + build-URL)
│       ├── installer.py      (download + installatie)
│       ├── maintenance.py     (onderhoud)
│       └── wizard.py          (menu)
├── build/nova-build.zip               (de NOVA-build)
└── plugin.program.novawizard-1.0.0.zip  (installeerbare wizard)
```

## Licentie

GPL-3.0. Zie `LICENSE`.
