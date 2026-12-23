<div align="center">

![CPC-MIDI: un sol con forma de conector MIDI sale sobre un teclado de piano](docs/assets/img/cpc-midi.png)

```
Ready
RUN"MIDITEST
█
```

**Toca tu Amstrad CPC 6128 con un teclado MIDI.**
Un módulo MIDI 6N138, un Arduino Pro Micro y unos cables en el puerto de impresora. El Pro Micro recibe las notas, descarta el reloj y se las da al CPC de una en una, al ritmo al que puede tocarlas. El programa MIDITEST las toca en el AY-3-8912, con 24 sonidos chiptune y rueda de tono (pitch bend).

![Plataforma](https://img.shields.io/badge/Amstrad-CPC%206128-000080?style=flat-square&labelColor=FFFF00)
![MIDI](https://img.shields.io/badge/MIDI%20IN-31.250%20baudios-000080?style=flat-square&labelColor=00FFFF)
![Firmware](https://img.shields.io/badge/firmware-Pro%20Micro%205%20V-000080?style=flat-square&labelColor=FF8000)
![Lenguaje](https://img.shields.io/badge/Z80-ensamblador%20rasm-000080?style=flat-square&labelColor=00FF00)
[![Release](https://img.shields.io/badge/release-v1.2-000080?style=flat-square&labelColor=FF00FF)](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest)

🇪🇸 Español · [🇬🇧 English](README.md) · [🇫🇷 Français](README.fr.md)

</div>

> **Probado en un CPC 6128 real** el 22 de diciembre de 2026: 7.294 mensajes recibidos del teclado, ninguno perdido por el Pro Micro.

## 🔌 El montaje

![Esquema de cableado: teclado MIDI, módulo 6N138, Pro Micro y puerto de impresora del CPC 6128 (textos en francés)](docs/assets/img/cablage.png)

| De | A | |
|---|---|---|
| Pro Micro **VCC** | módulo **VCC** | 5 V |
| Pro Micro **GND** | módulo **GND** | masa |
| módulo **RX** | Pro Micro **RXI** (pin 0) | notas recibidas, sin cruzar |
| Pro Micro **GND** | CPC, un pin del **19 al 26** | masa, imprescindible |
| Pro Micro **TXO** (pin 1) | CPC **11** (BUSY), con 470 Ω | notas ordenadas |
| CPC **1** (STROBE), con 470 Ω | Pro Micro **2** | opcional, para el futuro sintetizador |

- El Pro Micro debe ser la versión de **5 V / 16 MHz**: la otra no soporta los 5 V del CPC.
- El pin 11 solo debe recibir el Pro Micro: quita cualquier cable directo desde el módulo.

## 💾 Primeros pasos

1. **Firmware.** En el IDE de Arduino, abre `promicro/promicro.ino`, elige la placa «Arduino Leonardo» y súbelo. El archivo `.hex` listo para usar está en la [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest).
2. **Cableado.** Con todo apagado, sigue el esquema de arriba.
3. **Disco.** Pon [`miditest.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest.dsk) en tu Gotek o en un disco de verdad.
4. **Sin teclado.** Alimenta primero el Pro Micro, después ejecuta `RUN"MIDITEST` y elige la prueba 4. Debes oír **do, mi, sol** cada 4 segundos.
5. **Con el teclado.** Conéctalo al módulo: las notas de prueba se paran y el CPC toca las tuyas.

📖 **El tutorial completo** (en francés), con cada paso, comprobación y solución, está en [`docs/index.html`](docs/index.html): ábrelo en un navegador tras descargar el repositorio, o usa `cpc-midi-tutoriel.zip` de la release.

## 🎹 MIDITEST

Las pantallas del programa están en francés.

| ![El menú de MIDITEST: la imagen del proyecto y las cuatro pruebas](docs/assets/img/menu.png) | ![La prueba JOUER: 24 sonidos, la última nota, la rueda de tono y un teclado de piano](docs/assets/img/jouer.png) |
|---|---|

| Prueba | Para qué sirve |
|---|---|
| **1 SONDE** (sonda) | ¿Llega la señal? Cuenta los flancos en las entradas de casete y BUSY. |
| **2 CAPTURE** (captura) | ¿Está limpia? Graba 205 ms, decodifica los bytes y da un veredicto. |
| **3 RECEPTION** (recepción) | ¿Qué dice el teclado? Muestra cada mensaje MIDI en texto claro. |
| **4 JOUER** (tocar) | Una nota a la vez, 24 sonidos: ondas simples, acordes, arpegios, ecos, campanas, percusiones. Flechas, o programas 1 a 24. La rueda de tono sube o baja la nota hasta 2 semitonos. |

**Los 24 sonidos:** 1 cuadrada · 2 octava · 3 chorus · 4 buzzer · 5 triángulo · 6 sync · 7 punteado · 8 ruido · 9 vibrato · 10 eco · 11 bajo · 12 órgano · 13 cuerdas · 14 campana · 15 quinta · 16 acorde mayor · 17 acorde menor · 18 arpegio mayor · 19 arpegio menor · 20 arpegio de octava · 21 láser · 22 moneda · 23 sirena · 24 batería (una percusión por tecla)

`ESPACIO` vuelve al menú. `RETURN` muestra los contadores al momento, pero espera a dejar de tocar: podría faltar una nota. El contador **Sautes** (saltados) puede subir: son los bytes de aviso del Pro Micro, no notas perdidas.

## 🧠 Cómo funciona

El CPC no tiene puerto serie: MIDITEST lee la señal bit a bit, uno cada 32 µs. Mientras toca una nota deja de escuchar, y lo que llega en ese momento se pierde. El Pro Micro escucha siempre. Guarda las notas, deja 2 ms al CPC después de cada una y lo avisa con un byte sin efecto tras un silencio.

- **0 mensajes perdidos de 36.472** en simulación: tocando muy rápido, con la rueda de tono, cambiando de sonido y mientras se dibuja la pantalla. Conectado directamente al módulo, el CPC pierde del 5 al 17 %.
- **3 ms de retraso** por nota, 9 ms en la primera tras un segundo de silencio.

## 🧪 Los experimentos

Seis intentos llevaron a este montaje. Cada uno tiene su etiqueta, con el código y el disco de entonces:

| | Intento | En el CPC real |
|---|---|---|
| 1 | El módulo directamente en el CPC, por el casete o BUSY | 🔴 pierde notas a menudo |
| 2 | Decodificar primero, dibujar después | 🟠 casi perfecto |
| 3 | Ocho sonidos chiptune | 🔴 muchos errores |
| 4 | Leer los bytes incluso durante el proceso | 🔴 no funciona |
| 5 | MIDITEST v1.1, de vuelta a lo que funcionaba | 🟠 limitado al tocar rápido (simulación) |
| 6 | Un Pro Micro entre el módulo y el CPC | 🟢 **funciona** |

➡️ [El cuaderno de experimentos](docs/experiences.md) (en francés)

## 🛠️ Compilar y probar

```bash
RASM=/ruta/rasm ./build.sh         # el disco (build.bat en Windows)
pip install z80
python tools/test_miditest.py      # MIDITEST en un CPC simulado (51 pruebas)
python tools/test_loader.py        # la pantalla de carga (6 pruebas)
python tools/test_promicro.py      # el firmware y toda la cadena (21 pruebas, necesita g++)
```

## 📁 Organización

| Carpeta | Contenido |
|---|---|
| `promicro/` | el firmware del Pro Micro (Arduino) |
| `src/` | MIDITEST y su cargador (ensamblador Z80, rasm) |
| `build/` | el disco listo para usar |
| `docs/` | el tutorial, el cuaderno de experimentos, las imágenes |
| `tools/` | el CPC simulado, las pruebas, la pantalla de carga, las capturas |

## 🗺️ Lo que viene

Un **sintetizador chiptune** para el CPC, tocado desde el teclado MIDI. Con el cable STROBE, el CPC vendrá a buscar las notas cuando esté listo.

Mira también [SEQ-16](https://github.com/ChristopheCruz/CPC-SEQ-16), el secuenciador chiptune, y [CPC DISK](https://github.com/ChristopheCruz/CPC-DISK), el editor de discos.

## 📜 Licencia

[MIT](LICENSE). Las tipografías del tutorial (Press Start 2P, VT323) tienen licencia [OFL](docs/assets/fonts), igual que la de MIDITEST, derivada de Press Start 2P. Amstrad, Schneider, CPC y Arduino son marcas de sus respectivos propietarios.
