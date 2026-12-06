# Holtenbronx Wizard

Open-source Kodi-wizard die de **NOVA-build** installeert en onderhoudt.

## Wat het doet
- **Installeer NOVA-build** — downloadt de build-zip en plaatst: de NOVA-skin,
  Xstraem (IPTV), het Xstraem-repository, favorieten, smart playlists en
  skin-instellingen. Zet daarna de NOVA-skin aan en HTTP-besturing (poort 8080).
- **Onderhoud** — ruimt pakketten, thumbnails en cache op.

## Installeren (in Kodi)
1. `plugin.program.novawizard-1.0.0.zip` downloaden en in Kodi via
   *Installeren vanuit zip* installeren.
2. Open hem via **Add-ons → Program-add-ons → NOVA Wizard**.

## De build-zip
De wizard downloadt `build/nova-build.zip` uit deze repository. Die zip bevat:

```
skin.nova/           → addons/skin.nova
plugin.video.xstraem/  → addons/plugin.video.xstraem
repository.xstraem/    → addons/repository.xstraem
favourites.xml         → userdata/favourites.xml
playlists/*.xsp        → userdata/playlists/
skin-settings.xml      → userdata/addon_data/skin.nova/settings.xml
```

De build bevat **geen** streams, accounts of providergegevens. Die voer je
zelf in Xstraem in.

## Build bijwerken
Pas `build/nova-build.zip` aan en commit/push; de wizard haalt de nieuwste
versie op via de default build-URL (of pas de URL aan in de wizard-instellingen).

## Licentie
GPL-3.0. Zie `LICENSE`.
