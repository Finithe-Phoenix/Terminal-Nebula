# Actualización del canal de equipo · 0.4.19

[Revisión 41c9a83](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/41c9a83)
· [GitHub Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51945953234)
· [Guía de distribución privada](../PILOT.md)

La [APK de Nebula Piloto](pilot-reproducible.json) resultó idéntica en dos
compilaciones independientes. Los [cuatro artefactos](actions.json) de
los canales de piloto y entrega se comprobaron contra sus sumas y el
commit de Actions. Gradle no incluyó el identificador Git en los paquetes.
Coincidieron los [102 archivos nativos y 540 recursos](pilot-review.json)
de ambos canales. Sus manifiestos, tablas de recursos y DEX son diferentes.

La [herramienta de firma local](pilot-local.json) comprobó las dos copias
antes de firmar y las 658 entradas de la APK después de firmar.
En Android 15 x86_64 emulado se instalaron la [variante de entrega](installation.txt)
y el [piloto](pilot-installation.txt) con UID y directorios privados distintos.
El instalador rechazó la sustitución por otro firmante y mantuvo la
huella del archivo original. El mismo certificado permitió actualizar de
código 13 a 28 sin cambiar de UID. Tras restaurar, el archivo seguía
teniendo una línea y la tarea api seguía mostrando salida 17.

![Terminal del piloto tras la actualización](pilot-release.png)

La base era la revisión 9fdf234 con un sufijo añadido al identificador
para simular una versión previa del piloto. Se usaron certificados de
ensayo desechables. La actualización de una beta real con la clave del
propietario y la validación ARM64 física siguen pendientes.

Pasaron los [22 trabajos](ci.json) al repetir tres sobre el mismo commit.
En Android 15 la primera espera del foco de la versión 13 agotó el plazo
sin captura de la causa. En Android 10, el proceso del sistema agotó su
memoria con un límite de 16 MiB en [reposo](api29-reposo-intento1.txt)
y en la [prueba de teléfono](api29-telefono-intento1.txt). La repetición
completó [diez minutos](debug-idle-29.json) con 21 observaciones.
La variante de depuración también completó el ensayo en
[Android 15](debug-idle-35.json).
