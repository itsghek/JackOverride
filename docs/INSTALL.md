# JackOverride 0.2.0: instalador para macOS Intel

## Espanol

Este paquete instala **solo la app** en `~/Applications/JackOverride.app`
y solicita a macOS que la abra al iniciar sesion mediante SMAppService.
No requiere sudo, no instala el parche CS4208 ni modifica EFI, NVRAM,
AppleHDA, SIP o recursos del sistema.

1. Descarga el ZIP de la seccion Releases del repositorio y descomprimelo.
2. Cierra JackOverride o IndividualSource desde su menu antes de instalar.
3. Abre `Instalar-JackOverride.command` con doble clic. Conserva la app
   y el instalador juntos en la carpeta descomprimida.
4. Lee el resultado en Terminal. Solo anuncia instalacion completa si
   macOS confirma el estado habilitado del item de inicio.
5. Si pide aprobacion, abre **Ajustes del Sistema > General > Items de
   inicio** y habilita JackOverride. La app queda copiada aunque esa
   autorizacion siga pendiente. No se sortea una denegacion del usuario.
6. Abre `~/Applications/JackOverride.app` para usarla ahora.
   Al abrirse selecciona Altavoces una vez; luego puedes elegir Audifonos.

El instalador no abre automaticamente la app ni cambia el audio durante
la instalacion. Si habia una copia anterior de JackOverride, la conserva
en una subcarpeta `.JackOverride-install.*` de `~/Applications`; su ruta
exacta aparece en Terminal. No reemplaza un destino con otro identificador
ni sigue enlaces simbolicos en el destino.

Si usabas un item de inicio manual para IndividualSource o una copia vieja
en otra ubicacion, retiralo en Ajustes para evitar duplicados. El instalador
no elimina entradas ajenas ni borra la app antigua de nombre distinto.

### Comprobar o desactivar el inicio automatico

Estas operaciones no cambian la salida de audio:

```sh
~/Applications/JackOverride.app/Contents/MacOS/JackOverride --login-status
~/Applications/JackOverride.app/Contents/MacOS/JackOverride --disable-login
```

Los estados de consulta son `enabled`, `not-registered`, `requires-approval`
o `not-found`. Para volver a solicitar el registro:

```sh
~/Applications/JackOverride.app/Contents/MacOS/JackOverride --enable-login
```

Tambien puedes quitar/desactivar la app desde Items de inicio.
Para desinstalar, deshabilita primero el registro y despues mueve la app
a la Papelera. Conserva tus respaldos de EFI: son independientes de la app.

### Firma y seguridad de macOS

El paquete tiene firma **ad hoc**, no Developer ID ni notarizacion de Apple.
Gatekeeper puede bloquear una descarga de Internet. Si decides confiar en
esta version, usa el procedimiento de macOS **Privacidad y seguridad >
Abrir igualmente** cuando este disponible. No desactives Gatekeeper, SIP
ni la proteccion de cuarentena globalmente. El registro de inicio podria
ser rechazado por macOS; el instalador informa el error, no promete eludirlo.
Puedes inspeccionar el codigo y compilar localmente.

Compatibilidad: app x86_64, macOS 14 o posterior; no universal. Alternar
requiere rutas de audio disponibles. La unica topologia de parche probada
es CS4208 en MacBookAir7,2 con Sonoma/AppleHDA de referencia.

## English

This package installs **only the app** to `~/Applications/JackOverride.app`
and requests native login registration using SMAppService. It does not
install an audio driver, require sudo, or change EFI, NVRAM, SIP or AppleHDA.

1. Download and extract the release ZIP.
2. Quit JackOverride or IndividualSource from its menu.
3. Double-click `Instalar-JackOverride.command`; keep it beside the app.
4. Read the Terminal result. Successful installation is reported only when
   macOS confirms login registration is enabled.
5. If approval is required, enable JackOverride in **System Settings >
   General > Login Items**. A pending/failed registration leaves the app
   installed but does not mean automatic startup is working.
6. Open the installed app manually to use it now. It selects speakers once
   on launch, then allows manual headphone selection.

The installer does not launch the app or change audio during installation.
An existing JackOverride copy is preserved in a `.JackOverride-install.*`
backup directory inside your user Applications folder. Unrelated or symlinked
destinations are rejected. Remove any old manual IndividualSource login item
yourself to avoid duplicate launches; unrelated items are never removed.

Use `--login-status`, `--enable-login` or `--disable-login` on the installed
executable to inspect/request/remove registration without changing audio.
Disable registration before deleting the app.

The download is **ad hoc signed, not Developer ID signed or notarized**.
macOS may require explicit Open Anyway approval or reject registration.
Do not disable system security protections to bypass that decision.
Intel x86_64, macOS 14+ only; the app cannot create missing audio routes.
