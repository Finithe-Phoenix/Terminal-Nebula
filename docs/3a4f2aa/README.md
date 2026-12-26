# Salida continua en Nebula 0.4.28

[Revisión](https://github.com/Finithe-Phoenix/Terminal-Nebula/commit/3a4f2aa22cdc1d8abc072611487a68d9172d200c) · [Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/52002442355) · [25 trabajos aprobados](ci.json) · [Artefactos](artifacts.json) · [Mediciones](summary.json)

Cada emulador mantuvo una shell visible durante diez minutos en reposo y luego recibió 60 ráfagas de 1 000 líneas. Las 21 muestras en reposo abarcan 600 s. Las seis con actividad abarcan 50 s del minuto. CPU media del proceso principal como porcentaje de un núcleo y memoria proporcional máxima observada, sin incluir la shell ni sus hijos.

| Emulador x86_64 | CPU en reposo | PSS en reposo | CPU con salida | PSS con salida |
|---|---:|---:|---:|---:|
| [Android 10](idle29/loaded.png) | 0,0700 % | 27,04 MiB | 0,46 % | 31,05 MiB |
| [Android 15](idle35/loaded.png) | 0,0633 % | 37,76 MiB | 0,42 % | 44,54 MiB |

En [Linux x86_64](linux/host.txt) se comparó cada byte de 1 920 000 líneas durante 32 minutos y en [Linux ARM64](linux/arm64.txt) se repitió el ensayo de 60 000 líneas. Android registró tiempos de escritura. Falta medir latencia de presentación y batería en hardware real. Véase la [guía de energía](../PERFORMANCE.md#energía).

La primera recompilación de Gradle falló en packageRelease. La [primera prueba de teléfono](ocpia.png) creó `ocpia` al enviar `copia`. Se desconoce el origen de la transposición. Ambos trabajos pasaron al repetir la misma revisión.

Desde la raíz, con la APK de depuración descargada de esa ejecución en el directorio actual, ejecuta

~~~sh
d=docs/3a4f2aa
python3 android/tools/check-load.py "$d/linux/lines.jsonl" --seconds 1920 --os linux --arch x86_64
for api in 29 35; do
  python3 android/tools/idle.py "$d/idle$api/idle.json" app-debug.apk 3a4f2aa22cdc1d8abc072611487a68d9172d200c "$api" --load "$d/idle$api"
done
~~~
