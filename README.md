# JackOverride

## Audio en Mac con el sensor del jack atascado: altavoces y audifonos manuales

[English documentation](README.en.md) | [Desarrollo](docs/DEVELOPMENT.md) |
[Licencia MIT](LICENSE)

**JackOverride** es un proyecto de codigo abierto para investigar y recuperar
la seleccion manual de altavoces internos y audifonos en una Mac cuyo sensor
del conector de 3,5 mm queda atascado en modo auriculares. Combina
una app de barra de menus para macOS, tambien llamada **JackOverride**, con el codigo
fuente de un parche experimental AppleALC/AppleHDA para el codec Cirrus Logic
CS4208. El equipo de referencia es un MacBook Air A1466, MacBookAir7,2,
con macOS Sonoma y OpenCore Legacy Patcher (OCLP).

El proyecto nacio del problema **"mi Mac detecta audifonos aunque no hay nada
conectado y no funcionan los altavoces internos"**. La meta es poder elegir
la salida por software, sin depender de la lectura defectuosa del sensor,
manteniendo las rutas nativas de audio. No se propone reparar fisicamente
el jack ni deshabilitar globalmente su circuito.

**English summary:** Open-source research into Mac stuck headphone mode,
missing internal speakers and manual speaker/headphone output switching.
Includes the JackOverride macOS menu bar app, CoreAudio CLI tools, and
experimental CS4208 AppleALC/AppleHDA routing hooks tested on an Intel
MacBook Air running macOS Sonoma with OCLP. Not a universal audio fix.

### Que incluye

- **App JackOverride:** menu con Altavoces y Audifonos, icono segun la ruta
  seleccionada, comprobacion del estado y errores visibles.
- **Altavoces al abrir la app**, sin impedir cambios manuales posteriores.
- **Selector CoreAudio por terminal**, integrado en la app y util por separado.
- **Parche experimental V3** que conserva ambas rutas en el equipo probado.
- **Herramientas de investigacion**, pruebas y notas de adaptacion para que
  otras personas puedan estudiar su propia topologia de audio.
- **Codigo propio bajo MIT**, sin EFI personales, numeros de serie,
  respaldos privados ni recursos propietarios de Apple incluidos.

### Dos componentes distintos

| Componente | Lo que hace | Lo que no hace |
|---|---|---|
| JackOverride y `cs4208-route` | Seleccionan fuentes de salida integradas que CoreAudio ya publica | No recuperan por si solos una ruta eliminada ni instalan el parche |
| Parche V3 | Mantiene las opciones y favorece la seleccion manual en el CS4208 objetivo | No garantiza compatibilidad con otros modelos, codecs o versiones |

El repositorio y la app se llaman **JackOverride**.

Selector de barra de menus para alternar manualmente entre altavoces internos
y audifonos del jack en una Mac con el sensor de presencia atascado.

**La app no repara el sensor ni crea rutas de audio ausentes.** Necesita que
el controlador publique ambas rutas y permita seleccionarlas. Este proyecto
incluye el codigo experimental de un parche V3 que lo consiguio en el equipo
de referencia; no es una solucion universal ni un instalador de EFI.

## Comportamiento

- Al abrirse, selecciona **Altavoces una sola vez**.
- Despues permite elegir **Altavoces** o **Audifonos** desde el menu.
- Consulta el estado cada tres segundos y al abrir el menu, sin volver a
  forzar los altavoces. Los cambios manuales posteriores se conservan.
- Cerrar y volver a abrir la app vuelve a elegir Altavoces.
- No guarda la seleccion entre reinicios, no cambia el volumen ni el
  dispositivo predeterminado global de CoreAudio y no modifica EFI o NVRAM.
- Muestra errores y deshabilita las rutas no disponibles o no escribibles.

El arranque con altavoces depende de abrir la app al iniciar sesion.
No se garantiza sonido por altavoces antes de iniciar sesion, ni se ha
implementado un reintento automatico si el controlador aun no esta listo:
un fallo se muestra al usuario y se puede seleccionar la salida despues.

## Compatibilidad y estado

| Componente | Referencia validada |
|---|---|
| Equipo | MacBookAir7,2 / A1466, Intel x86_64 |
| Codec | Cirrus Logic CS4208, `0x10134208`, revision `0x00100300`, direccion 0 |
| Sistema | macOS Sonoma 14.8.9, Darwin 23.6.0, AppleHDA 540.3 |
| Entorno del parche | OCLP 3.0.0, OpenCore 1.0.5, AppleALC 1.9.8, Lilu 1.7.1 |
| Topologia | Layout 126, PathMap 68, altavoces 18 -> 3, audifonos 16 -> 2 |

V3 arranco desde USB y EFI interna en el equipo de referencia. Se comprobo
audio por ambas salidas, alternancia de ida y vuelta y conservacion de
Altavoces al conectar el jack, con la salida no elegida en silencio.
No se considera completada la validacion prolongada, suspension/reactivacion,
microfono ni la compatibilidad con otros equipos o versiones de macOS.

**El codigo de kernel es experimental y puede impedir el arranque.**
Una version anterior causo un kernel panic. No pruebes cambios en la unica
EFI funcional; prepara y comprueba primero un arranque alternativo.

## Compilar la app sin Xcode completo

Requiere macOS, Command Line Tools de Apple y un Mac Intel. El script genera
ejecutables x86_64 con minimo macOS 14; no produce una app universal.

Descarga o clona primero el repositorio y entra en su carpeta:

```sh
git clone https://github.com/itsghek/JackOverride.git
cd JackOverride
```

```sh
xcode-select --install
sh SpeakerRouteLab/build.sh
```

Si ya estan instaladas las Command Line Tools, omite el primer comando.
La salida es `BuildSupport/output/speaker-route-lab/JackOverride.app`.
El bundle contiene su auxiliar; usa firma ad hoc local, no notarizacion.
El script compila ademas las herramientas de terminal, pero no instala
ni modifica controladores o configuraciones del sistema.

Comprobar el backend **sin cambiar la salida**:

```sh
BuildSupport/output/speaker-route-lab/JackOverride.app/Contents/MacOS/JackOverride --check
```

Abrir la interfaz **selecciona Altavoces**:

```sh
open BuildSupport/output/speaker-route-lab/JackOverride.app
```

## Instalar y abrir al iniciar sesion

### Instalador con registro automatico (0.2.0)

Descarga el ZIP para Mac Intel desde
[Releases](https://github.com/itsghek/JackOverride/releases/latest).
Descomprime, cierra la copia anterior y abre
`Instalar-JackOverride.command`. Copia la app a `~/Applications` y solicita
el registro nativo en los items de inicio usando SMAppService, sin sudo,
LaunchAgents ni cambios de EFI. No abre la app ni cambia el audio al instalar.

Si macOS exige aprobacion o rechaza el registro, el instalador lo indica:
no anuncia inicio automatico habilitado sin comprobar ese estado.
Consulta [las instrucciones completas](docs/INSTALL.md), incluidos
desinstalacion, migracion del nombre antiguo y limitaciones de firma ad hoc.
La descarga no esta notarizada; macOS puede pedir **Abrir igualmente**.
No desactives las protecciones del sistema.

### Instalacion manual desde el codigo fuente

1. Copia el bundle completo `JackOverride.app` a `~/Applications`.
   Cierra una copia anterior antes de reemplazarla; conserva una sola
   instancia abierta.
2. Abre esa copia, no la del directorio de compilacion.
3. En **Ajustes del Sistema > General > Items de inicio > Abrir al iniciar
   sesion**, pulsa **+** y selecciona la app instalada.
4. Si no encuentras la carpeta, pulsa **Cmd+Shift+G** y escribe `~/Applications`.

La apertura normal de la app no la registra por si sola. Puedes usar el
instalador o agregarla manualmente como se indica arriba. Para quitar el
registro del instalador, usa `--disable-login`; para una entrada manual,
retirala en Ajustes. No se crean servicios privilegiados.

Si usabas la app con el nombre anterior IndividualSource, cierra esa copia,
instala JackOverride y sustituye su entrada en Items de inicio. No ejecutes
ambas a la vez: cada apertura solicita Altavoces una vez. Se conserva el
identificador de bundle para mantener la identidad de la aplicacion.

Para construir el ZIP instalador desde el codigo:

```sh
sh SpeakerRouteLab/package.sh
```

Requiere que no exista ya un paquete de esa version en el output: el script
no sobrescribe releases locales. Incluye solo la app, el instalador, las
instrucciones y las licencias; no incluye kexts ni respaldos de la Mac.

## Herramientas y codigo para contribuir

- [App Cocoa](SpeakerRouteLab/Sources/main.m) y
  [selector CoreAudio](SpeakerRouteLab/Sources/route.m).
- [Hooks V3](SpeakerRouteLab/Sources/manual_route.cpp) y
  [politica de conservacion del selector](SpeakerRouteLab/Sources/manual_policy.hpp).
- [Diagnostico de lecturas fijas](SpeakerRouteLab/Sources/probe.m) e
  [inspeccion offline de simbolos](SpeakerRouteLab/native_trace.py).
- [Notas de desarrollo y adaptacion](docs/DEVELOPMENT.md).
- [Contenido publicable y privacidad](docs/PUBLISHING.md).

Los scripts historicos del parche se conservan para investigacion. **La
compilacion del kext no es reproducible desde un clon limpio todavia**:
requiere recursos locales de Apple y artefactos privados de etapas previas.
No se incluyen esos archivos ni una EFI lista para copiar a otra Mac.
La compilacion de la app es independiente de ellos.

## Pruebas

Con Python 3 disponible y las Command Line Tools:

```sh
python3 -m unittest discover -s SpeakerRouteLab -p 'test_*.py' -v
```

Las pruebas compilan harnesses C++/Objective-C y validan politica, menu,
inicio en Altavoces, errores del auxiliar y lectura de estructuras Mach-O.
No sustituyen la prueba audible ni prueban ABI o concurrencia del kernel.
Las pruebas historicas de `BuildSupport` pueden requerir recursos locales
no distribuidos; consultar las [notas](docs/DEVELOPMENT.md).

## Preguntas frecuentes

### Mi Mac dice Audifonos sin tener nada conectado. Sirve este proyecto?

Ese es el problema que motivo JackOverride, pero no todos los fallos de
audio tienen la misma causa. Solo se ha validado la topologia de referencia
indicada arriba. Si el controlador no publica ambas rutas, la app por si sola
no solucionara el sensor atascado ni la ausencia de altavoces.

### Por que hay sonido al elegir Altavoces aunque el jack siga conectado?

En la configuracion V3 probada se conserva la eleccion manual en lugar de
reemplazarla por la prioridad automatica derivada del sensor. Se usa una
salida a la vez; no es una herramienta para duplicar audio en ambas.

### Comienza con altavoces pero permite elegir audifonos despues?

Si. JackOverride solicita Altavoces una vez al abrirse. El temporizador
posterior solo consulta el estado y no deshace las elecciones del usuario.
Para que ocurra al entrar en macOS, agrega la app a Items de inicio.
No se cambia la salida antes del inicio de sesion.

### Necesita Xcode completo, administrador o cambiar la EFI?

Compilar la app solo requiere las Command Line Tools; ejecutarla y elegir
una ruta CoreAudio disponible no requiere instalar un servicio privilegiado.
La app no modifica la EFI. El parche de kernel es una etapa distinta,
experimental, que requiere conocimientos de OpenCore y recuperacion.

### Funciona con todos los MacBook, Apple Silicon o macOS nuevos?

No se afirma esa compatibilidad. El build actual es Intel x86_64 y el parche
tiene gates de modelo y version. Una adaptacion debe estudiar el codec,
recursos, nodos y ABI reales, no eliminar los gates para forzar la carga.

### Hay un kext listo o una EFI universal para descargar?

No. Se publica codigo y documentacion, no una EFI ni recursos AppleHDA.
La app se compila desde un clon limpio. Los preparadores historicos del
kext aun dependen de artefactos locales; no se presentan como una cadena
reproducible ni como instalacion automatica.

## Contribuir y reportar resultados

Son bienvenidas mejoras de accesibilidad y errores de la app, pruebas,
documentacion, compilacion reproducible del parche y adaptaciones
verificadas a otros equipos. Antes de probar cambios de kernel, lee las
[notas de desarrollo](docs/DEVELOPMENT.md) y conserva una via de recuperacion.

En un reporte incluye modelo, version de macOS/AppleHDA, codec y revision,
pasos, salida esperada y resultado observado. Indica si el fallo ocurre en
la app o en el controlador. **No adjuntes una EFI, `config.plist`, numeros
de serie, NVRAM, IORegistry o panics completos sin anonimizar.**
Consulta la [guia de publicacion y privacidad](docs/PUBLISHING.md).

## Licencia

El codigo propio se distribuye bajo [MIT](LICENSE). Las dependencias y el
contexto del parche conservan sus licencias; ver [avisos](THIRD_PARTY_NOTICES.md).
No hay afiliacion ni soporte oficial de Apple, Acidanthera u OCLP.
