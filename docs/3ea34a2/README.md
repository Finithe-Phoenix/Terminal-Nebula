# Nebula 0.4.24 · Primeros ensayos de fondos de teclas

En la [ejecución de Actions](https://github.com/Finithe-Phoenix/Terminal-Nebula/actions/runs/51968302730)
pasaron 21 de 22 trabajos, incluida la [prueba de teclado](input-test.txt)
en una tableta Android 15 emulada. Falló el verificador de arranque.
Ambos intentos terminaron las 240 aperturas. En el [primero](attempt-1.json)
Android no marcó como primer dibujo la muestra 184. En el
[segundo](attempt-2.json) sucedió en 132, 152 y 198. Ningún informe
indicó pérdida de notificaciones. Se conservan las referencias de Actions
del [primer artefacto](attempt-1-source.json) y del [segundo](attempt-2-source.json).

El protocolo original exigía 30 marcas de primer dibujo en cada grupo de
30 inicios en frío. Ambos ensayos quedaron descartados. Los datos
posteriores usan el [nuevo protocolo](../PERFORMANCE.md#comparación-de-fondos-de-teclas-y-pestañas)
y se recogen desde cero. Para reproducir el rechazo desde la raíz usa
`python3 docs/3ea34a2/revisar.py`.
