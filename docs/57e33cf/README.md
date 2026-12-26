# Diez minutos con cuatro terminales abiertas

Se ejecutó la APK de depuración de [57e33cf](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/57e33cf5141091daf9afa6a9c61ddcbdc657038c), versión 0.4.25, en dos emuladores x86_64. En ambos se cerró la interfaz tres veces y se verificó que la app y las cuatro shells conservaran su PID y su instante de inicio. El primer panel completó los once ciclos de diagnóstico. Al regresar se comprobó el índice de Git, el cálculo en Python y la conservación del código 17 de una tarea en los otros tres.

| Sistema | Duración | Ciclo más largo | Mayor PSS observado de la app | Evidencia |
|---|---:|---:|---:|---|
| Android 10 | 600 168 ms | 661 ms | 36 126 KiB | [Registro](api29/session.txt) · [Muestras](api29/session.json) · [Pantalla](api29/four-shells.png) |
| Android 15 | 600 158 ms | 306 ms | 52 232 KiB | [Registro](api35/session.txt) · [Muestras](api35/session.json) · [Pantalla](api35/four-shells.png) |

Los valores de memoria corresponden al proceso de la app en ocho muestras por ejecución. Quedan fuera los procesos hijos. El [resumen](summary.json) incluye los intervalos sin interfaz. Desconectar mantiene el servicio. Si Android lo mata, el comportamiento esperado es [recuperar el contexto](../RECOVERY.md).

La [prueba local en Linux](linux.jsonl) terminó en 600 089 ms. Al suspender el proceso durante 77 segundos, el [control negativo](late.jsonl) registró un fallo de calendario en el segundo ciclo. La [prueba de ocho horas](../DOCTOR.md) y la validación con hardware ARM64 siguen pendientes.

## Revisión

[Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51986665932) terminó con los [25 trabajos en verde](ci.json). En el teléfono, la prueba de proyectos agotó el tiempo al [esperar el prompt](first-attempt.txt). El [segundo intento](retry.txt) pasó. Se desconoce la causa del primer fallo. Las dos pruebas de sesiones terminaron en su primer intento.

[Artefactos](artifacts.json) · [Comprobaciones de binarios](native-check.txt) · [Huellas de certificados de depuración](signing.txt). La huella de la versión de depuración previa difiere de la de esta ejecución. No desinstales la app para forzar una actualización.

Con la APK de esta ejecución en el directorio actual y desde la raíz del repositorio, comprueba el SHA-256 de la APK, el archivo de ciclos y las invariantes de cada sesión con

~~~sh
for api in 29 35; do
  python3 android/session_check.py docs/57e33cf/api$api app-debug.apk \
    57e33cf5141091daf9afa6a9c61ddcbdc657038c "$api"
done
~~~
