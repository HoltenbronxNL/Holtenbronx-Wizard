# Holtenbronx Wizard

Eén klik en Kodi staat klaar. De wizard installeert een complete Kodi 22-build
én een aparte **Kodi 21.2 (Omega)**-variant van AI Holtenbronx en voert onderhoud
uit. De wizard kiest automatisch de juiste versie. Er zitten **geen** zenders,
streams of accountgegevens in de build; die stel je zelf in (bijvoorbeeld met
Xstraem).

**Laatste release: [v1.6.2](https://github.com/HoltenbronxNL/Holtenbronx-Wizard/releases/tag/v1.6.2)**
([downloads](#downloaden) · [controlegetallen](SHA256SUMS.txt))

![AI Holtenbronx: nieuwe Kodi 22-build](docs/ai-holtenbronx.jpg)

## Drie builds

| Build | Skin | Voor wie |
|---|---|---|
| **AI Holtenbronx** (nieuw) | Arctic Zephyr (martian) | de complete build: films, series, live-tv, muziek, nieuws, kids, weer en widgets in één |
| **Aether** | Arctic Fuse 3 | moderne streaming-look met spotlight en widgetrijen |
| NOVA | skin.nova | lichte, rustige indeling met IPTV-menu's |

### AI Holtenbronx (nieuw)

- werkt op **Kodi 22** én **Kodi 21.2 (Omega)**: de wizard kiest automatisch de
  juiste manifesten, Kodi-mirror (piers of omega), skin (4.1.13 of 3.20.13) en
  menu-bestanden (Skin Shortcuts 3.x of 2.x)
- eigen donkerblauwe look met cyaan/violet accenten en AI Holtenbronx-logo
- menu: **Ontdek · Films · Series · Live TV · VPN · Kids · Muziek & Radio · Video · Nieuws & Docs · Weer · Add-ons · Zoeken · Instellingen**
- per menu eigen widgetrijen: TMDb Trending, Populair, Nu in de bioscoop, Vandaag op TV, YouTube, radio, nieuws en documentaires
- **Xstraem** standaard meegeïnstalleerd en gekoppeld als TMDb Helper-speler
- **AI VPN** in het hoofdmenu: gratis, open-source VPN via OpenVPN + VPN Gate (geen account; één klik verbinden of land/server kiezen; werkt op Windows met de officiële OpenVPN-client, die de add-on desnoods zelf installeert)
- live-tv en TV-gids via je eigen Xtream/M3U-provider (IPTV Simple + Pluto TV)
- Nederlands menu, Nederlandse widgettitels, TMDb Helper in het Nederlands
- weer via Open-Meteo, zoeken via TMDb Helper en Global Search, volgende aflevering via Up Next
- 80+ legale add-ons en modules: YouTube, VRT MAX, Retrospect, Dumpert, Pluto TV, NPO/RTL via Xstraem, radio (Radio Browser, SomaFM, VRT, Radio.de, SoundCloud, Mixcloud, podcasts), ARD/ARTE, SVT, NRK, PBS Kids, Red Bull TV, ESA, Vimeo, Dailymotion en meer
- eigen build-config: `build/ai-config.zip` (bron in `build/ai-src/`, logo's in `build/ai-assets/`)

### Aether

- spotlight met fanart, clearlogo, beoordeling en speelduur
- rijen met Trending films, Trending series, populaire films en nieuwe films (TMDb)
- menu: **Start · Live-tv · Films · Series · Muziek · Agenda · Add-ons**
- volledig Nederlands: menu, widgets, skinteksten en info-labels
- live-tv en TV-gids via je eigen provider

![Aether: widgetrijen met posters](docs/aether-widgets.png)

![Aether: live-tv met Nu en Straks](docs/aether-live-tv.png)

![Holtenbronx Wizard: menu](docs/wizard-menu.png)

## Downloaden

| Bestand | Wat het is | Download |
|---|---|---|
| Repository 1.1.2 | verplicht voor installatie en updates | [zip](https://github.com/HoltenbronxNL/Holtenbronx-Wizard/releases/download/v1.6.2/repository.holtenbronx-1.1.2.zip) |
| Wizard 1.6.2 | de wizard zelf (Kodi 22 + 21.2) | [zip](https://github.com/HoltenbronxNL/Holtenbronx-Wizard/releases/download/v1.6.2/plugin.program.novawizard-1.6.2.zip) |
| AI VPN 1.0.1 | gratis open-source VPN (OpenVPN + VPN Gate), zit ook in de wizard | [zip](https://github.com/HoltenbronxNL/Holtenbronx-Wizard/releases/download/v1.6.2/plugin.program.aivpn-1.0.1.zip) |
| AI-config | AI Holtenbronx-instellingen, menu's en widgets (Kodi 22 + 21.2) | [zip](https://github.com/HoltenbronxNL/Holtenbronx-Wizard/releases/download/v1.6.2/ai-config.zip) |
| NOVA-build | volledige NOVA-build (16 MB) | [zip](https://github.com/HoltenbronxNL/Holtenbronx-Wizard/releases/download/v1.6.2/nova-build.zip) |
| Aether-config | Nederlandse instellingen (los) | [zip](https://github.com/HoltenbronxNL/Holtenbronx-Wizard/releases/download/v1.6.2/aether-config.zip) |

**Controle:** vergelijk je download met `SHA256SUMS.txt`.
In PowerShell: `Get-FileHash bestand.zip -Algorithm SHA256`.

## Installeren

### 1. Repository

Installeer `repository.holtenbronx-1.1.2.zip` (Kodi → Add-ons → Installeren vanuit zip).

> Heb je nog `repository.holtenbronx-1.0.0`, `1.1.0` of `1.1.1`? Verwijder die
> eerst. Die versies gebruiken het oude repo-schema en worden door Kodi 22
> geweigerd, waardoor de wizard niet verschijnt.

### 2. Wizard

Add-ons → Installeren vanuit repository → **Holtenbronx Repository** →
Programma-add-ons → **Holtenbronx Wizard**.

Liever direct: installeer `plugin.program.novawizard-1.6.2.zip`.

### 3. Build plaatsen

Open de wizard en kies **AI Holtenbronx-build installeren (Arctic Zephyr Martian)**,
**Aether-build installeren (Arctic Fuse 3)** of **NOVA-build installeren**. De wizard:

1. downloadt en plaatst alle benodigde add-ons rechtstreeks (AI: 80+ pakketten uit de Kodi-mirror — automatisch `piers` op Kodi 22 of `omega` op Kodi 21.2 — plus Xstraem en AI VPN uit de eigen repository; Aether: jurialmunkey-repository; NOVA: de NOVA-bestanden),
2. installeert de skin met de benodigde add-ons,
3. past de Nederlandse menu-indeling, widgets en skininstellingen toe,
4. zet de skin actief en herlaadt Kodi.

Daarna: **Menu en instellingen herstellen** als je de indeling ooit terug wilt.

## Automatisch installeren en bijwerken

De wizard draait een lichte achtergronddienst:

- ontbreken de AI- en Aether-skin, dan installeert de wizard automatisch de AI Holtenbronx-build (uit te zetten in de instellingen);
- elke 6 uur wordt gecontroleerd op een nieuwe wizardversie en nieuwe
  build-instellingen;
- alleen bij een echte versieverhoging wordt iets aangepast;
- de controle start pas 45 seconden na het opstarten en gebruikt geen
  blokkerende vensters.

Handmatig controleren kan met **Nu controleren op updates** in het menu.

## Fresh install

**Fresh install (schone installatie)** verwijdert alleen de build en zet die
volledig opnieuw neer:

- eerst wordt een back-up gemaakt in `backups/holtenbronx`;
- je IPTV-account, mediabibliotheek, bronnen en Xstraem-instellingen blijven
  behouden;
- daarna start Kodi automatisch opnieuw, zodat de schone build direct laadt.

## Wat zit er in de builds?

- **AI Holtenbronx**: skin Arctic Zephyr (martian) met 80+ add-ons uit de
  Kodi-mirror, Xstraem 3.7.0, repository.xstraem, TMDb Helper (Nederlands) met
  Xstraem als speler, AI VPN (OpenVPN + VPN Gate), Skin Shortcuts-menu's en widgets, Skin Variables,
  Global Search, Up Next, Open-Meteo, IPTV Simple, Pluto TV, Inputstream
  Adaptive/FFmpegDirect/RTMP en alle video-, audio- en nieuwsadd-ons uit het
  menu. Config: `build/ai-config.zip`, manifest Kodi 22:
  `resources/lib/ai_manifest.json`, manifest Kodi 21.2:
  `resources/lib/ai_manifest_21.json`
- **Aether**: skin Arctic Fuse 3 met de bijbehorende officiële add-ons
  (TMDb Helper, Skin Variables, Texture Maker, lettertypen en weericonen)
- **NOVA**: skin.nova met Xstraem en bijbehorende repo
- legale add-ons: YouTube, VRT MAX, Retrospect, ESA, Vimeo, Dailymotion,
  Radio Browser, SomaFM, podcasts, Mixcloud, SoundCloud, Dumpert,
  ARD/ARTE, SVT, NRK, PBS Kids, Red Bull TV, UpNext, Open-Meteo en meer
- Nederlandse menustructuur en widgetnamen, opgeslagen in
  `build/ai-config.zip` (AI) en `build/aether-config.zip` (Aether)

## PS4/PS5-uploader (GitHub → console)

`tools/ps4_uploader.py` houdt de homebrew op de console (PS4/PS5) én een map
met Wizard-bestanden automatisch gelijk aan GitHub.

**Payloads (PS5 via Payload Manager, PS4 via FTP):** in `ps4-uploader.json` staat welke
homebrew-projecten gevolgd worden. De uploader kijkt bij elke run via de
github.com-redirect naar de nieuwste release-tag (zonder GitHub-API-limiet),
vergelijkt die met de geïnstalleerde versie en downloadt alleen bij een update
het juiste `.elf`/`.bin`-bestand. Op PS5 uploadt hij het via de HTTP-interface van **Payload Manager**
(`http://<console-ip>:8084/manage:upload`, met `X-PLDMGR-Request: 1`, modus
`new` of `replace`); op PS4 via de FTP-server van GoldHEN/nexHEN (poort `2121`).
Zo worden deze projecten bijgehouden:

- **nexHEN (PS4)** — `ItsJokerZz/nexHEN` → `nexHEN-PS4.elf`, via FTP naar `/data/nexHEN/payloads`
- **Kodi PS4** — `washaka81/KODI-for-PS4` → `kodi-ps4.pkg` naar `/data/nexHEN/pkgs`
- **PS4 File Manager** — `TheMZ001/PS4_File_Manager` → `PS4_File_Manager.pkg` naar `/data/nexHEN/pkgs`
- **Overdrive Store PS4** — `shun1582/overdrive-ps4` → `Overdrive-Store-PS4.pkg` naar `/data/nexHEN/pkgs`
- **kstuff 14.23 (ElKerninoStuff)** — `Fenix46/kstuff-ng-14.23` → `kstuff.elf` (PS5)
- **nexHEN (PS5)** — `ItsJokerZz/nexHEN` → `nexHEN-PS5.elf` (PS5)
- **Payload Manager** — `itsPLK/ps5-payload-manager` (alleen versiecontrole, PS5)
- **ShadowMountPlus 14.23** — `Fenix46/ShadowMountPlus-14.23` → `shadowmountplus.elf` (PS5)
- **Overdrive** — `MyLuxy/overdrive` (alleen versiecontrole; werkt zelf bij, PS5)

`platform` staat standaard op `auto`: de uploader kiest PS5 als Payload Manager
op poort `8084` open is, anders PS4 (FTP op poort `2121`, zoals GoldHEN/nexHEN).
Je kunt dit forceren met `"platform": "ps4"` of `"ps5"`. Per payload filter je
met `"platforms": ["ps4"]` of `["ps5"]`; met `"id"` houd je staten gescheiden
als hetzelfde project voor beide platforms gebruikt wordt. Bij methode `ftp`
kan een payload een eigen `remote_dir` krijgen (zoals `/data/nexHEN/payloads`).

Per payload stel je in `payloads` in: `repo`, `asset_patterns`, `upload_name`,
`method` (`pldmgr`, `check`, `ftp` of `local`) en `installed_version` als
startwaarde. De laatste geüploade/geziene versies en SHA256 staan in
`.ps4-uploader/state.json`. `check` betekent: alleen melden dat er een nieuwe
versie is, niet uploaden.

**Automatisch installeren op de PS4:** zet `"install": true` bij een
`.pkg`-payload. Zodra het pakket via FTP in `/data/nexHEN/pkgs` staat, zet de
uploader het automatisch in de nexHEN-pakketinstallatie op poort `12800`
(`POST http://<console-ip>:12800/add`). Is die poort dicht, dan onthoudt hij
het pakket als *wachten op PS4* en probeert hij het opnieuw zodra nexHEN
luistert. De status (`in wachtrij`, `installeren`, `geïnstalleerd` of `fout`)
staat per pakket in `state.json`.

**Wizard-release:** daarnaast synchroniseert de uploader de nieuwste
GitHub-release van deze repository (alle `*.zip` plus `SHA256SUMS.txt`) naar de
console via FTP (standaard `192.168.178.121`, poort `2121`, anoniem — zoals
GoldHEN — in `/data/Holtenbronx-Wizard`) of naar een lokale map. Alleen nieuwe
of gewijzigde bestanden worden verstuurd. Zet `"sync_wizard": false` als je
alleen payloads wilt bijhouden.

`auto_discover` staat standaard aan: de uploader zoekt de console via het
MAC-adres (`BC:60:A7:F5:C3:5D`) in de ARP-tabel en gebruikt anders het vaste
`host`-adres. Eigen poorten, mappen of FTP-gegevens pas je aan in
`ps4-uploader.json`.

```bat
py -3 tools\ps4_uploader.py --status      REM versies en laatst geüploade bestanden
py -3 tools\ps4_uploader.py --dry-run     REM laat zien wat er zou gebeuren
py -3 tools\ps4_uploader.py --once        REM eenmalig controleren en uploaden
py -3 tools\ps4_uploader.py --watch       REM blijft draaien en controleert elke 15 minuten
py -3 tools\ps4_uploader.py --find-ps4    REM zoek het IP van de console via het MAC-adres
```

**Automatisch bijhouden op Windows:**

```powershell
powershell -ExecutionPolicy Bypass -File tools\ps4_uploader_task.ps1
```

Dat maakt de Windows-taak **Holtenbronx PS4 Uploader** die elke 15 minuten
`--once` draait (interval aanpassen met `-IntervalMinutes 30`). Verwijderen kan
met `-Remove`. Log en status staan in `.ps4-uploader/`.

**Windows-programma (GUI): `tools/ps4_manager.py`**

`Holtenbronx PS4 Manager` is een venster-app die op de achtergrond automatisch
bijwerkt: hij controleert elke 15 minuten GitHub, uploadt nieuwe Wizard- en
PS4-homebrewbestanden via FTP en zet nieuwe pakketten automatisch in de
nexHEN-installatiewachtrij. De installatiewachtrij wordt elke 4 seconden
gecontroleerd, zodat een pakket ook automatisch installeert zodra poort `12800`
open is. In het venster zie je per onderdeel de versie op de PS4, de nieuwste
versie en de status (up-to-date, update beschikbaar, in wachtrij, geïnstalleerd
of fout), plus het logbestand. Knoppen: **Nu controleren & bijwerken**,
**Installaties nu proberen**, **Log openen** en **Map openen**.

Op de pc staat het programma in `~\.holtenbronx-ps4-uploader\tools\ps4_manager.py`
met snelkoppelingen **Holtenbronx PS4 Manager** op het bureaublad en in de
Windows-opstartmap (start automatisch mee bij inloggen). De oude geplande taak
blijft als reserve draaien; een bestandslock voorkomt dubbele runs.

Het programma **koppelt automatisch met de PS4**: elke 5 seconden zoekt het via
het MAC-adres (`auto_discover`/`mac`) naar de console, past het IP automatisch
aan als DHCP een ander adres geeft en test de poorten `2121` (FTP), `12800`
(nexHEN-pakketinstallatie) en `8084` (Payload Manager). Zodra de PS4 online
komt, start het direct een synchronisatie en zet het openstaande pakketten in
de installatiewachtrij. Als poort `12800` later opengaat, pakt hij die
vanzelf op. Verbreekt de verbinding, dan blijft hij automatisch opnieuw zoeken.

## Onderhoud

- **Menu en instellingen herstellen** – zet de Nederlandse indeling terug
- **Fresh install** – build schoon opnieuw plaatsen (back-up wordt gemaakt); apart voor AI Holtenbronx en Aether
- **Nu controleren op updates** – direct wizard en build bijwerken
- **Onderhoud** – pakketten, thumbnails en cache opruimen

## Structuur

```
addon.xml                          wizard-definitie (plugin.program.novawizard)
default.py                         startpunt, ook met ?action=ai|ai-fresh|ai-restore|install|restore
resources/lib/ai.py                AI Holtenbronx-build installeren, herstellen en fresh install
resources/lib/ai_manifest.json     vaste pakketlijst en mirrorpaden voor Kodi 22 (piers)
resources/lib/ai_manifest_21.json  vaste pakketlijst en mirrorpaden voor Kodi 21.2 (omega)
resources/lib/aether.py            Aether-build installeren, herstellen en fresh install
resources/lib/updater.py           automatische installatie en updates
resources/lib/installer.py         NOVA-build installeren
resources/lib/maintenance.py       onderhoud
resources/lib/wizard.py            menu
service.py                         achtergronddienst (start bij inloggen)
resources/ai-config.zip            AI Holtenbronx-instellingen, menu's en widgets
resources/aether-config.zip        Nederlandse Aether-instellingen
build/ai-src/                      bron van ai-config.zip (menu's, widgets, skin-settings, spelers)
build/ai-assets/                   AI Holtenbronx logo, icoon en achtergrond
build/ai-config.zip                idem, publiek downloadbaar
build/aether-config.zip            idem, publiek downloadbaar
build/nova-build.zip               volledige NOVA-build
tools/build_ai_config.py           bouwt ai-config.zip vanuit build/ai-src/
tools/build_ai_manifest_21.py      bouwt ai_manifest_21.json vanuit Omega addons.xml
tools/build_skinshortcuts_legacy.py zet de menu-JSON om naar Kodi 21-formaat (.DATA.xml/.properties)
tools/ps4_uploader.py             PS4-uploader: GitHub-release naar PS4 (FTP of lokale map)
tools/ps4_manager.py              Windows-programma: automatisch bijwerken + installeren
ps4-uploader.json                  instellingen voor de PS4-uploader
repo/                              addons.xml + md5 + zip-bestanden
repository.holtenbronx/            repository-add-on (1.1.2)
docs/                              screenshots en AI Holtenbronx-achtergrond/logo
SHA256SUMS.txt                     controlegetallen van de downloads
```

## Aanroepen zonder menu

```
plugin://plugin.program.novawizard/?action=ai
plugin://plugin.program.novawizard/?action=ai&silent=1
plugin://plugin.program.novawizard/?action=ai&target=21&silent=1
plugin://plugin.program.novawizard/?action=ai-fresh
plugin://plugin.program.novawizard/?action=ai-restore
plugin://plugin.program.novawizard/?action=install        (Aether)
plugin://plugin.program.novawizard/?action=install&silent=1
plugin://plugin.program.novawizard/?action=fresh          (Aether)
plugin://plugin.program.novawizard/?action=fresh&silent=1
plugin://plugin.program.novawizard/?action=restore        (Aether)
plugin://plugin.program.novawizard/?action=update
```

## Licentie

GPL-3.0. Zie `LICENSE`.

## Wijzigingen

- **1.6.2** – Xbox/UWP-fixes: binaire add-ons (`inputstream.*`, `pvr.iptvsimple`, `pvr.plutotv`) worden op Xbox overgeslagen en een oude kopie in `special://home/addons` wordt verwijderd (Xbox laadt de ingebouwde versie uit het app-pakket); herstart gebruikt op UWP `RestartApp`; AI VPN (1.0.1) toont op Xbox status/IP en uitleg zonder OpenVPN-installatie; Kodi 21.3 wordt als 21.3 herkend.
- **1.6.1** – herstart na installatie gebruikt geen `subprocess` meer (Kodi's Windows-Python mist soms `_winapi.CreateProcess`); de installatie toont daardoor geen foutmelding "module '_winapi' has no attribute 'CreateProcess'" meer en herstart via `os.startfile` of Kodi's eigen `RestartApp`.
- **1.6.0** – **AI Holtenbronx nu ook voor Kodi 21.2 (Omega)**: de wizard herkent automatisch Kodi 22 of 21.2 en gebruikt het juiste manifest (Piers of Omega), de juiste skin (Arctic Zephyr Martian 4.1.13 of 3.20.13), TMDb Helper 5.4.16 en een eigen Kodi 21-menuconfiguratie (Skin Shortcuts 2.x). Bevat ook alle verbeteringen uit 1.5.x (AI Holtenbronx-build, AI VPN, Xstraem, widgets).
- **1.5.0** – nieuwe **AI Holtenbronx-build**: Arctic Zephyr (martian), 80 add-ons, Xstraem als TMDb Helper-speler, eigen menu's en widgets (Ontdek, Films, Series, Live TV, VPN, Kids, Muziek & Radio, Video, Nieuws & Docs, Weer, Add-ons, Zoeken, Instellingen), ingebouwde gratis open-source **AI VPN** (OpenVPN + VPN Gate), Open-Meteo, AI Holtenbronx-logo/achtergrond en automatische installatie/updates voor de AI-build
- **1.4.5** - herstart na een automatische build-installatie gebeurt nu betrouwbaar: Kodi sluit af en wordt door een kleine helper opnieuw gestart, zodat de skin direct goed laadt
- **1.4.4** – Fresh install-knop in de wizard: back-up, build schoon opnieuw plaatsen en Kodi automatisch herstarten; IPTV-account en mediabronnen blijven behouden
- **1.4.3** – automatische updates pakken altijd de nieuwste feed, ook als GitHub Pages verouderd is
- **1.4.2** – terugval op raw.githubusercontent voor updates
- **1.4.1** – kleine correcties in de updatecontrole
- **1.4.0** – automatisch installeren en bijwerken via achtergronddienst; lichtere startschermen zonder lege rijen en zonder agendafouten

- **1.3.3** – Aether-installatie betrouwbaar: pakketten worden rechtstreeks gedownload en uitgepakt, geen installatiefouten meer op een verse Kodi

- **1.3.2** – versie zichtbaar in de titel en in het Over-scherm
- **1.3.1** – repository werkt op Kodi 22 (nieuw `dir`-schema); wizard
  installeert add-ons via de ingebouwde opdracht, want Kodi 22 heeft geen
  JSON-RPC `InstallAddon` meer
- **1.3.0** – Aether-build (Arctic Fuse 3) met Nederlandse indeling
- **1.2.0** – NOVA-skin en vooringesteld menu
