# Nebula 0.4.31 · Rendimiento para Android ARM64

[Revisión ceeec4d](https://github.com/Finithe-Phoenix/Terminal-Nebula/tree/ceeec4dab5564cbf43ed9e3051aaab0d50fe3b86) · [Ejecución 52062263387](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/52062263387) · [Objetivos](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/ceeec4d/ROADMAP.md)

## Archivos de esta revisión

Los resultados de 0.4.31 están fijados a la revisión de Git indicada arriba.
De los 25 trabajos de CI, la prueba de actualización firmada necesitó
un segundo emulador después de que Pixel Launcher dejase de responder.
Los dos canales pasaron la actualización con firmas temporales. En los archivos de texto de instrumentación se quitaron las líneas vacías finales. Las muestras originales se conservan. El [origen de cada artefacto](datos/origen.json) registra la ejecución y las huellas de los ZIP de rendimiento.

Desde un clon del repositorio entra en `docs/ceeec4d`. Abre [Informe.html](Informe.html) o ejecuta `python3 -B revisar.py --solo-datos` para recalcular las muestras archivadas sin comprobar instaladores. Ejecuta `python3 -B pruebas.py` para comprobar los controles del programa con ADB simulado y comparar el informe HTML con el cálculo. Los instaladores quedan fuera de Git. Para la comprobación completa desde un clon, extrae en este directorio `app-benchmark.apk` y `app-benchmark-androidTest.apk` de los artefactos `nebula-benchmark` y `nebula-benchmark-test` de la [ejecución original](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/52062263387). El kit descargable ya incluye ambos archivos. La verificación de SHA256SUMS se aplica al kit extraído.

## Revisar los resultados sin teléfono

Abre **Informe.html** en el navegador. Los datos incluidos proceden de emuladores x86_64. Las cifras en las tarjetas superiores corresponden a Android 15. Selecciona una barra para revisar una pulsación. La ampliación muestra el intervalo de 0 a 40 ms y marca las observaciones que superan la escala. La pulsación 16 tardó 181,14 ms. La muestra se conserva en los cálculos.

Desde la carpeta extraída, en Linux con Python 3.11 o posterior, verifica la integridad y recalcula las mediciones sin instalar nada.

~~~bash
sha256sum -c SHA256SUMS
python3 -B pruebas.py
python3 -B revisar.py
~~~

Los archivos de datos incluyen el arranque, mediciones por pulsación, desplazamiento, sesiones, reposo y carga. El verificador contrasta la revisión, las sumas y las series con sus resúmenes. Los registros de capacidad e historial proceden del mismo flujo y se revisan por sus marcas internas. Los archivos de android/ proceden de la revisión indicada y se usan como bibliotecas. Los lanzadores internos de CI están diseñados para emuladores desechables. No ejecutes esos lanzadores en un equipo físico.

## Qué se puede repetir con el kit

La medición física opcional cubre el despacho de teclas simuladas, la preparación de cuadros con el eco, el cambio de pestaña, la coincidencia de píxeles, la salida de 100 000 líneas y el desplazamiento. Para cada variante de eco o cambio hay 32 muestras después del calentamiento. La prueba termina al recibir la confirmación del envío del cuadro al sistema gráfico. Quedan fuera la pulsación mecánica y la presentación efectiva del cuadro en el panel. La referencia en frío del informe procede del emulador.

Usa un perfil de prueba limpio, sin datos personales ni instalaciones anteriores de los paquetes de medición. Se necesita un dispositivo Android ARM64 con Android 12 o posterior para medir los plazos de los cuadros, un ordenador con ADB reciente, depuración USB autorizada y una pantalla desbloqueada. El requisito de Android 12 corresponde a esta medición. La aplicación normal admite Android 10.

Los dos archivos de prueba están firmados con el mismo certificado temporal de CI. Solo sirven para este ensayo. No sustituyen el piloto ni la aplicación de uso diario. Confirma sus sumas con los artefactos nebula-benchmark y nebula-benchmark-test del flujo indicado. La huella SHA-256 del certificado de prueba es `47907a53d641c693659906159405efc504b20e96bcdc52d070787b08a8b6553e`.

| Paquete de prueba | SHA-256 del instalador |
|---|---|
| dev.nebula.terminal.benchmark | 938d421bf6c3daf11cd1db0ca690b936534ada6392d918ae2e1ad89ec6cce0ed |
| dev.nebula.terminal.benchmark.test | c19dbca1f3acb4f556c69ec3462aad0005e1fb39cce46429b7a80e4917f6f2e1 |

### Preparación

1. Conecta un solo dispositivo autorizado. Comprueba su identidad en tu terminal local. No compartas el número de serie.
2. Comprueba que el perfil de pruebas esté vacío. Si alguno de los dos paquetes ya existe o hay un conflicto de proveedor con otra instrumentación, usa otro perfil o dispositivo. Conserva las instalaciones existentes. Evita reinstalar o borrar datos.
3. En un perfil vacío instala las dos APK con ADB. El paquete de instrumentación requiere la opción `-t`. Si Android solicita permisos, revisa la instalación de prueba. En Android 13 o posterior, evita que el diálogo de notificaciones interfiera con la prueba. Puedes habilitar las notificaciones de la variante de medición desde los ajustes del equipo de laboratorio.

~~~bash
adb install app-benchmark.apk
adb install -t app-benchmark-androidTest.apk
~~~

4. Mantén oculto el teclado en pantalla, conectado el teclado físico y estable la orientación. Evita ventanas flotantes, ahorro de energía y cambios de refresco durante la serie. Registra de forma privada el modelo, sistema, resolución, refresco, temperatura y brillo. Elige `telefono` o `tableta` en los comandos.

### Verificar antes de medir

~~~bash
python3 -B medir.py --equipo tableta
~~~

Sin la opción de ejecución el programa solo lee datos de ADB y archivos locales. Espera `status=preflight`. Si falla, revisa la autorización, los dos paquetes y la versión del sistema. Comprueba que la aplicación de prueba esté cerrada y el dispositivo desbloqueado. El verificador rechaza emuladores conocidos, varios transportes y archivos instalados de otra compilación.

### Medir en una instalación desechable

El comando siguiente inicia la instrumentación exclusivamente en la variante benchmark. Android puede detener sus procesos. El ensayo abre dos terminales, escribe contenido sintético y compara capturas en memoria. Ante una discrepancia de píxeles puede guardar dos capturas de prueba en la caché privada de la aplicación de medición. No se instala, reemplaza ni desinstala ningún paquete con este comando. No se cambian ajustes del sistema ni se envían resultados por red.

~~~bash
python3 -B medir.py --equipo tableta --ejecutar-en-instalacion-de-prueba --salida tableta-60.json
~~~

No toques la pantalla durante el ensayo. Confirma `status=measured` y revisa `metrics.refresh_hz` y `metrics.grid`. Repite en el teléfono con otro nombre de salida. Para otra frecuencia compatible, conserva las mismas condiciones y usa una instalación de prueba limpia. El programa rechaza archivos de salida existentes y comprueba los dos instaladores antes y después de la prueba. Conserva también los fallos y explica cualquier interrupción.

El JSON solo incluye identificadores de compilación, datos del ensayo y tiempos. Adjunta los resultados como anexos a las fichas físicas del proyecto. La declaración del operador y las propiedades de Android no acreditan por sí solas el uso de hardware real. El controlador se ha probado aquí con transporte simulado y salida real de instrumentación del emulador. Su ejecución en el teléfono y la tableta sigue pendiente.

La jornada de ocho horas, la entrada con teclado real, las mediciones de energía y la actualización desde una beta firmada deben comprobarse aparte con el [protocolo físico](https://github.com/Finithe-Phoenix/Terminal-Nebula/blob/ceeec4d/docs/REVISION-ARM64.md).
