# Proyecto Vástago | Antecedentes

## ¿De qué se trata?

Vástago es un proyecto de investigación y desarrollo que explora un **vástago instrumentado para medir la presión de contacto en la uretra**. En esta etapa se estudia en banco si los sensores candidatos pueden distinguir fuerzas pequeñas de manera repetible y estable antes de integrarlos en el prototipo.

En el banco se aplica y registra **fuerza en newtons (N)**. Para convertirla en una estimación de presión se requiere conocer el área efectiva de contacto y validar el montaje. Los ensayos de esta etapa no constituyen una validación clínica.

## ¿Qué se está probando?

El diseño compara **tres sensores de fuerza**, cada uno **con y sin botón de contacto**, para ver si ese elemento del montaje cambia la sensibilidad, la repetibilidad o la deriva de la señal. La máquina universal de ensayos aplica las cargas; se registran en paralelo la fuerza real, la temperatura y la señal digital cruda del sensor (RAW).

El protocolo propone ocho niveles entre **0 y 0,39 N**, a **36 °C**, con **240 segundos por nivel** y tres corridas independientes por sensor y configuración. Antes de la campaña completa, el piloto debe comprobar que la máquina puede aplicar y medir con suficiente resolución e incertidumbre el nivel de **0,03 N**, y que la señal vuelve cerca de cero al retirar la carga. El repositorio documenta un diseño preliminar, no resultados experimentales validados.

## Qué hay en esta carpeta

| Material | Qué aporta |
| --- | --- |
| [Propuestas del vástago](Propuesta/) | Planteamiento del dispositivo y versiones de la propuesta. |
| [Implementación](Implementaci%2B%C2%A6n/) | Estado del arte, antecedentes del prototipo y documentación del sensor. |
| [Informe del sensor de fuerza](Informe_Sensor_Fuerza.docx) | Antecedente técnico sobre el sensor. |
| [Pruebas de laboratorio](Pruebas%20de%20Laboratorio/) | Material de banco y herramientas de registro, incluidos desarrollos con ESP32 y Python. |

## Por dónde seguir

- [Diseño experimental](../01_experimental_design/experimental_plan.md): preguntas, variables y métricas.
- [Protocolo con y sin botón](../01_experimental_design/test_protocols/EXP-04.md) y [matriz de ensayos](../01_experimental_design/experimental_matrix.csv): condiciones y corridas planificadas.
- [Diseños anteriores](../01_experimental_design/previous_experiments/README.md): cómo se organizaron los ensayos previos y qué información quedó registrada.
- [Plan de trabajo](../09_project_management/work_plan.md): secuencia de actividades para preparar el banco, medir y analizar.
