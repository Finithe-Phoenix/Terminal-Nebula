# Nebula 0.4.15 · Compilación reproducible y actualización de la variante release

[Revisión e58f47d](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/e58f47df52517199d8d2002ee6c866bff4474fb6)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51922595458)
· [Guía de entrega](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/e58f47d/docs/RELEASE.md)

**La APK de este ensayo está sin firmar.** El responsable de distribución
debe custodiar la identidad definitiva fuera de CI. Para probar la aplicación
en una instalación limpia sigue disponible el piloto de depuración 0.4.15.
Los dos paquetes usan espacios privados distintos. Protege los datos del
piloto antes de cambiar de instalación.

## Repetición de la compilación

Dos ejecutores de Ubuntu produjeron el [mismo archivo](reproducible.json)
de 30 924 212 bytes. Se compararon las dos copias completas en GitHub
Actions y se descargaron de los artefactos `nebula-unsigned` y
`nebula-unsigned-repeat` para repetir la comparación en el entorno de
desarrollo. Ambos instaladores sin firmar tienen la siguiente suma SHA-256.

```text
32582f365e4aea65ffd287c362c595b4c45b978b450eed0ca1ce783699bb7f86
```

En el [primer intento](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51921857536),
dos de las 658 entradas variaban. En las bibliotecas Rust del núcleo se
incluía la fecha en que Cargo extrajo los recursos de localización.
La [corrección](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/e58f47d)
fija `SOURCE_DATE_EPOCH` al instante de la revisión. La comprobación no
excluye ni reescribe las entradas que diferían. Coincidieron el archivo
entero y el [registro de herramientas](toolchain.txt). El registro externo
identifica la revisión. El campo interno de control de versiones de
Gradle no detectó el repositorio Git en el directorio superior.

La [inspección nativa](native.txt) comprobó las dos arquitecturas y la
alineación de 16 KiB. Se revisó el [manifiesto compilado](manifest.xml)
y la [identidad de la variante](output-metadata.json). En la
[comparación con el piloto anterior](comparison.json) se observaron
diferencias en dos de los 102 archivos nativos. Coincidieron los 540
archivos de recursos en `assets/`. El piloto anterior es otra revisión
y otra variante. La igualdad byte por byte corresponde exclusivamente a
las dos compilaciones sin firmar de e58f47d.

## Ensayo de firma temporal en Android 15 x86_64

El ejecutor generó dos certificados desechables. El paquete de referencia
0.4.4, código 13, y el nuevo 0.4.15, código 24, se firmaron con la misma
identidad. Para el control negativo se firmó el código 24 con una identidad
distinta. El [informe de firmas](release-signatures.json) distingue las
huellas de los certificados públicos de las sumas de las APK. Las tres
copias de prueba eran de `dev.nebula.terminal`, con depuración desactivada.
Las 658 entradas de la candidata conservaron su contenido tras la firma.

| Comprobación | Resultado |
|---|---|
| Instalar 0.4.4, crear tarea y escribir una línea | Correcto |
| Reemplazar con firmante distinto | Android rechazó el reemplazo y mantuvo UID y SHA-256 |
| Actualizar con el mismo firmante | UID conservado y SHA-256 de la nueva APK confirmado |
| Recuperar el directorio y consultar la tarea | Se recuperó `team` y la tarea `api` mostró salida 17 |
| Leer el archivo y ejecutar el diagnóstico | Una línea y tres ciclos completos |

[Registro de instalación](installation.txt)

![Después de la actualización se ve la tarea y el diagnóstico](release.png)

Este ensayo demuestra la ruta de actualización con firmas temporales.
La comprobación desde la futura beta, la validación en hardware ARM64,
la etiqueta de 1.0 y la firma estable del propietario siguen pendientes.
Las claves y las APK de firma temporal quedaron fuera de los artefactos.

## Estado de integración

Los 19 trabajos de Actions terminaron correctamente. En el primer intento
dos emuladores Android 10 perdieron el servicio de instalación por falta de
memoria en procesos de Android. Se repitieron esos dos trabajos en la misma
revisión. El [diagnóstico](doctor-29.jsonl), el [flujo local de Git y
Python](offline-29.txt) y la [actualización de depuración](upgrade-29.txt)
pasaron en el segundo intento, con los registros de cierre y ANR vacíos.
Estas pruebas de Android 10 usan la variante de depuración. El ensayo de
la variante release con firmas temporales se hizo en Android 15.
