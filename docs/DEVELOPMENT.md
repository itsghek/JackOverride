# Desarrollo y adaptacion

## Separar interfaz y controlador

JackOverride usa `cs4208-route`, incluido dentro del bundle, para consultar
las fuentes del dispositivo integrado y escribir unicamente la propiedad
CoreAudio de fuente de salida. Rechaza dispositivos integrados ambiguos y
fuentes ausentes o no escribibles; comprueba el valor despues del cambio.
No selecciona Bluetooth, HDMI ni otro dispositivo predeterminado del sistema.

En `main.m`, `applicationDidFinishLaunching` llama a `selectStartupDefault`
una vez. `refresh:` solo consulta. No convertir el temporizador en una
seleccion periodica: impediria usar manualmente los audifonos.
El test del menu compila el codigo real y comprueba la solicitud inicial.

## Instalador e items de inicio

`package.sh` compila y empaqueta la app con `Instalar-JackOverride.command`.
El instalador usa una copia temporal y conserva el bundle anterior antes
de activar el nuevo. Registra el inicio desde el ejecutable instalado, no
desde la descarga. Si el registro falla, deja la app copiada y devuelve error.
Las pruebas usan HOME temporal, bundles sinteticos firmados ad hoc y un
ejecutable falso: no registran servicios reales ni modifican la instalacion
del usuario. La aprobacion y el arranque en la siguiente sesion requieren
validacion real en macOS, no se infieren de esos mocks.

`--enable-login` y `--disable-login` usan SMAppService.mainAppService;
`--login-status` permite consultar sin cambiar audio. No usar plists de
LaunchAgents o AppleScript como fallback para eludir una denegacion.

## Parche V3

La ruta del jack no puede seleccionarse si el perfil solo conserva altavoces.
El perfil experimental mantiene ambas rutas nativas y los hooks:

1. Publican las opciones ausentes tras crear controles.
2. Ejecutan el calculo nativo de prioridad, conservando su trabajo de energia
   y cache, y prefieren la ruta seleccionada solo para el motor objetivo.
3. Ejecutan redireccion y cambios de ruta originales, reponiendo opciones
   ausentes despues. No descartan globalmente los eventos del jack.

Los gates de runtime verifican Sonoma, modelo, clase del motor, codec,
revision y direccion. La politica acepta solo `ispk`/nodo 18 o `hdpn`/nodo 16.
No se agregan escrituras directas a GPIO ni se persiste la eleccion en NVRAM.

### Regresion importante de V2

En el IOAudioFamily inspeccionado, `replaceAvailableSelection` sustituye
el diccionario de una opcion por un OSString, no solamente su descripcion.
Una lectura posterior como diccionario produjo un salto a `0x38` y un panic.
V3 **no reemplaza opciones existentes**, solo agrega las ausentes. El fake
de la prueba declara el metodo de reemplazo como eliminado para impedir
que se reutilice inadvertidamente. No "corregir" los nombres duplicados
de macOS con esa API.

Las llamadas a IOAudioSelectorControl son virtuales y el cast es late-bound
por nombre de clase. No introducir una dependencia temprana de IOAudioFamily
desde el kext de arranque. Los simbolos privados y su ABI deben comprobarse
contra la coleccion del sistema de destino; que compile no garantiza boot.

## Herramientas de investigacion conservadas

| Archivo | Funcion y limites |
|---|---|
| `BuildSupport/build.py` | Compilacion historica del perfil solo altavoces; valida equipo, versiones, recursos e importaciones |
| `BuildSupport/prepare_trial.py` | Prepara una copia de prueba desde un respaldo verificado; no instala en EFI |
| `SpeakerRouteLab/prepare_dual.py` | Prepara recursos con ambas rutas, reutilizando objetos locales comprobados |
| `SpeakerRouteLab/prepare_manual.py` | Integra los hooks V3 en una copia de AppleALC; depende de outputs historicos |
| `SpeakerRouteLab/manual-selector.patch` | Insercion del hook en AppleALC, aplicado sin modificar el checkout upstream |
| `SpeakerRouteLab/native_trace.py` | Inspeccion offline de una coleccion Mach-O, con LLDB sobre una copia temporal |
| `SpeakerRouteLab/Sources/probe.m` | Lecturas fijas de identidad, GPIO y pines; no acepta comandos arbitrarios |
| `CS4208/Info.plist` | Metadatos del perfil historico solo altavoces; no es un kext ni la configuracion dual V3 |

`probe.m` requiere una interfaz de diagnostico AppleALC habilitada
separadamente. La app y el selector CoreAudio **no la requieren**.
No habilitarla en una instalacion normal solo para ejecutar la app.

### Dependencias historicas fijadas

Obtenerlas de sus proyectos oficiales, no de una EFI ajena:

| Proyecto | Commit |
|---|---|
| AppleALC | `c44a22fb41876e9c19a93e89454e2efa18006735` |
| Lilu | `dc01cb583295ceded4f42a6310a15e3abac1c025` |
| MacKernelSDK | `3f750085caa17ec3a7880f11c11bf4f48cd6a164` |

Los preparadores esperan checkouts en `BuildSupport/Dependencies` y
artefactos en `BuildSupport/output`. Algunos nombres de carpetas historicas
estan fijados en los scripts. Estos artefactos y los recursos AppleHDA
`.zlib` no se publican. Las pruebas de recursos de `BuildSupport/test_build.py`
requieren esos recursos locales y AppleHDA del equipo de referencia.
Las pruebas del laboratorio usan fixtures sinteticos y se pueden ejecutar
sin los respaldos privados.

Una contribucion futura util es convertir esa cadena historica en un build
parametrizado y reproducible a partir de recursos obtenidos legalmente en
la propia Mac. No eliminar los controles de integridad para sortearlos.

## Portar a otra computadora

No basta con cambiar el nombre del modelo o el layout:

1. Identificar modelo, controlador, codec, revision y direccion sin compartir
   numeros de serie ni dumps completos.
2. Obtener legalmente los recursos del propio sistema y documentar topologia,
   amplificadores, entradas, energia y eventos del jack.
3. Comprobar simbolos, ABI y llamadas nativas de la version concreta.
4. Mantener el mecanismo de seleccion nativo, sin escrituras GPIO por analogia.
5. Probar solo desde un arranque alternativo recuperable, con volumen bajo:
   ambas salidas, silencio de la otra, jack, suspension, microfono y varios boots.
6. Agregar pruebas para el comportamiento nuevo y documentar lo efectivamente
   probado, no solamente lo que compila.

## Privacidad al contribuir

Enviar codigo, pruebas sinteticas y resultados resumidos. No adjuntar EFI,
`config.plist`, informes completos de IORegistry, NVRAM, panics sin anonimizar,
recursos propietarios ni archivos de `BuildSupport/output`.
