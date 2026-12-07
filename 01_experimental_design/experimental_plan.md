# Diseño experimental v0.3 — borrador
Objetivo: caracterizar individualmente tres sensores de fuerza y comparar el efecto del botón sobre sensibilidad, repetibilidad y estabilidad.
## Preguntas
EXP-01 ruido basal; EXP-02 fuerza mínima detectable; EXP-03 repetibilidad; EXP-04 efecto del botón; EXP-05 estabilidad temporal; EXP-06 temperatura; EXP-07 histéresis; EXP-08 montaje; EXP-09 variación entre sensores; EXP-10 calibración independiente; EXP-11 respuesta dinámica; EXP-12 fatiga (exploratoria).
## Hipótesis
El botón modifica sensibilidad, dispersión o deriva; no se presupone una mejora. El efecto puede depender del sensor.
## Diseño principal
Tres sensores, dos configuraciones, ocho niveles (0, 0.03, 0.05, 0.09, 0.14, 0.19, 0.29, 0.39 N), tres réplicas por configuración, 36 °C y 240 s por nivel. 18 corridas, 144 registros, 9.6 h de mantenimiento. Ampliar a diez réplicas si es viable (480 registros, 32 h de mantenimiento).
Confirmar niveles con el Excel original antes de ejecutar. Alternar configuración entre bloques como propuesta, mantener orden de fuerzas original. Registrar fuerza real, temperatura, tiempo, RAW, montaje y configuración ADC.
## Análisis
Promedio RAW de últimos 60 s (propuesto), ruido temporal, deriva, retorno a cero, desviación estándar entre réplicas, sensibilidad local counts/N. CV solo con señal corregida de cero suficientemente alejada de cero. Comparar por sensor y nivel; muestras temporales no son réplicas. Histéresis en ensayo separado; calibración y validación con datos independientes. Tres sensores no justifican generalizar a producción.
## Pendientes
Resolución e incertidumbre de celda a 0.03 N, tolerancia térmica, velocidad, frecuencia, recuperación, geometría del botón, sincronización y criterios de aceptación. Presión requiere área efectiva conocida.
