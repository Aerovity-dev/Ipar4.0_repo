# Kemencefelügyelet MQTT-kapcsolattal

Bánfi András Ipar 4.0 beadandója. A szimulált kemencében az érc olvasztásához szén szükséges. A külön ablakban futó műszerfal megmutatja, hogy az olvasztást tüzelőanyaghiány állította-e meg, vagy a legutóbbi állapotjelzés avult el.

## A videón látható játék

A felvételen a saját, fejlesztés alatt álló voxeljátékom látható. A játékmotort én írtam, a játék a Minecrafttól függetlenül fut. Jelenleg a Minecraft látványát idéző textúrákat használok, mert így volt a legegyszerűbb elkezdenem a játékmenet tesztelését. A terephez MysticTempest **REFI Textures** csomagját használom. A terep egyes felületei a csomag alaptextúráiból és fedőrétegeiből állnak össze. [A felhasznált textúracsomag](https://github.com/MysticTempest/REFI_Textures/tree/33f1f719930d1d202beaa5fa6251c26d3a711149) · [CC BY-SA 4.0 licenc](https://creativecommons.org/licenses/by-sa/4.0/)

A videóban a kezelő a játékban tölti be az ércet és a szenet. Az itt futtatható, grafika nélküli változat előre feltöltött kemencével indul. Mindkét változat ugyanazt az olvasztási lépést végzi, és az állapotot élő MQTT-kapcsolaton küldi a műszerfalnak. [UML-komponensdiagram](docs/kemence-komponensdiagram.svg) · [Adatkimaradás a műszerfalon](docs/adatkimaradas.png)

## Indítás Windowson

1. Klónozza a tárolót, vagy csomagolja ki a letöltött ZIP-et egy írható mappába. A következő lépések kiindulópontja a Cargo.toml fájlt tartalmazó könyvtár.
2. Szükséges a [Rust és Cargo](https://rustup.rs/) Windows MSVC buildkörnyezettel, a [Python 3](https://www.python.org/downloads/windows/) Tk támogatással és az [Eclipse Mosquitto](https://mosquitto.org/download/) három programja (`mosquitto`, `mosquitto_pub`, `mosquitto_sub`). A tesztelt verziók Rust 1.99.0, Python 3.11 és Mosquitto 2.1.4. A Python szabványos könyvtára elegendő. A Mosquitto kerülhet a Windows szokásos Program Files könyvtárába vagy a PATH keresési útvonalára. Az indító saját helyi közvetítőt indít.
3. Kattintson a `monitor/Start demo.cmd` fájlra. Az első indítás lefordítja a kis Rust-programot. A Cargo az első fordításkor letöltheti a Cargo.lock által rögzített függőségeket.
4. A kezdőállapot három vasérc és egy szén. Figyelje meg az első vasrúd elkészültét, majd nyomja meg a **Pause telemetry bridge** gombot. Két másodperc után láthatóvá válik az elavult utolsó állapot. A **Resume telemetry bridge** gomb után ismét élő adatok érkeznek. A műszerfal bezárása leállítja a hozzá tartozó folyamatokat.

## Automatikus ellenőrzés

A forráskönyvtárban futtassa az alábbi két parancsot. A próba egy szénnel és egy vasérccel indul.

```powershell
& ".\monitor\Build demo.cmd"
python monitor/demo.py --verify
```

A próba a szén felhasználását, az előrehaladást, az első vasrudat és az adatkimaradási küszöb elérését ellenőrzi. Az eredmény a `runtime/run-*/result.json` fájlba, a fogadott minták a mellette található `received.jsonl` fájlba kerülnek. A helyi UDP-port 17741. Az MQTT TCP-port alapértéke 18884, foglaltsága esetén a program másik szabad helyi portot választ.

## Forrás és reprodukciós határ

- `src/engine_step.rs` tartalmazza a játékmotor eredeti `Furnace::planned_tick` és `consume` függvényeit. Ezek végzik a szén elhasználását, a számlálók léptetését és a késztermék előállítását.
- `src/model.rs` biztosítja az egy kemencéhez szükséges rekeszeket, a receptkeresést és az anyagmérleg ellenőrzését. `config/furnace.json` az eredeti recept- és tüzelőanyag-konfiguráció.
- `src/main.rs` az önálló bemutató futtatókörnyezete. A kemencét névlegesen 20 Hz-en lépteti, és minden ötödik lépésből helyi UDP-mintát küld. A bemutató egyetlen, rögzített helyű kemencét futtat.
- `monitor/demo.py` indítja a folyamatot, a Mosquitto-közvetítőt, a publikálót és a feliratkozót. `monitor/furnace_monitor.py` a videón szereplő műszerfal forrása.
- `native-reference/` a felvételhez használt Rust-mintavevőt és Python-indítót tartalmazza. A jelentés 6. fejezetében leírt grafikus futás a teljes játékmotort használta. Az önálló ellenőrzés ugyanazt az olvasztási lépést futtatja, a térbeli világ és az ablakfókusz viselkedéséhez a videó és a külön mentett mérés szolgál bizonyítékként.
