# Publicacion sin archivos privados

La raiz usa una **lista explicita de archivos permitidos** en `.gitignore`.
Esto mantiene fuera del control de versiones los archivos locales historicos,
incluso documentos antiguos que contienen rutas o identificadores de discos.
No se borra ningun respaldo necesario para recuperar la Mac.

## Publicar

- Codigo propio de app, selector, diagnostico y hooks.
- Scripts historicos y sus pruebas, con sus limites documentados.
- Metadatos genericos del codec y topologia sin identificadores individuales.
- Documentacion publica, licencia MIT y avisos de terceros.

## Mantener solo localmente

- `Backups/`: respaldos de EFI y manifiestos del equipo.
- `BuildSupport/Dependencies/`: dependencias descargadas con sus propias licencias.
- `BuildSupport/output/`: compilaciones, configuraciones, informes y disassembly.
- Recursos `CS4208/*.zlib` derivados de AppleHDA.
- Guias y README historicos no incluidos en la lista permitida.
- Archivos de recuperacion especificos de los discos locales.
- Apps compiladas, firmas, caches y `.DS_Store`.

Los recursos y ejecutables propietarios de Apple no se incluyen en el
repositorio ni quedan relicenciados por la licencia MIT del codigo propio.

## Antes de cualquier push

```sh
git status --short --untracked-files=all
git ls-files
git diff --cached --stat
git diff --cached
```

Revisar el contenido real que se va a publicar. `.gitignore` no protege
archivos que ya se hubieran agregado a Git, ni impide usar `git add -f`.
No forzar archivos ignorados. Los binarios y logs pueden contener rutas
personales aunque sus nombres parezcan genericos.

Para un archivo nuevo de codigo o documentacion, agregar una excepcion
exacta a `.gitignore`, revisar su contenido y comprobarlo antes de incluirlo.
No usar una excepcion amplia que permita todos los `.plist`, `.json` o ZIP.

El repositorio publico no contiene un instalador automatico de EFI. No
publicar una imagen de arranque lista para copiar desde la maquina original.
