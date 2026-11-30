# Diccionario de datos — PaySim

> Datos **sintéticos** (PaySim, Kaggle). El banco del caso (Banco Andino Digital) es ficticio.
> Este documento se completa con los resultados reales del notebook `notebooks/04_eda.py` (Fase 1).
> Salvo que se indique lo contrario, las cifras vienen de la muestra de las primeras 72 horas (`sample_steps = 72`, 1.030.563 filas).

## Columnas del archivo fuente

| Columna | Tipo | Descripción | Estado |
|---|---|---|---|
| `step` | int | Hora simulada (1–743). Se convierte a timestamp: `2026-01-01 00:00:00 + step horas`, zona America/Bogota (supuesto documentado). | rango completo por validar |
| `type` | string | CASH_IN, CASH_OUT, DEBIT, PAYMENT, TRANSFER. El fraude aparece solo en TRANSFER y CASH_OUT (en la muestra: 438 y 452 filas). | validado en la muestra |
| `amount` | double | Monto de la transacción. Distribución muy asimétrica. | validado en la muestra (hallazgos 1 y 3) |
| `nameOrig` | string | Cuenta que inicia la transacción. Casi cada ID aparece una sola vez (1.030.311 distintos de 1.030.563 filas). | validado; **prohibida** para el modelo |
| `oldbalanceOrg` | double | Saldo de origen antes de la transacción. | validado; permitida |
| `newbalanceOrig` | double | Saldo de origen después de la transacción. | validado; **prohibida** (saldo posterior, artefacto del simulador) |
| `nameDest` | string | Cuenta destino. Prefijo `M` = comercio: en la muestra solo reciben PAYMENT (345.303 filas) y ninguno tiene fraude. | validado; **prohibida** para el modelo |
| `oldbalanceDest` | double | Saldo de destino antes. | validado; permitida |
| `newbalanceDest` | double | Saldo de destino después. | validado; **prohibida** (saldo posterior, artefacto del simulador) |
| `isFraud` | int | Etiqueta de fraude (variable objetivo). | validado en la muestra: 890 de 1.030.563 (~0,09%), solo en TRANSFER y CASH_OUT |
| `isFlaggedFraud` | int | Regla del sistema original. En el dataset completo marca solo 16 filas, todas TRANSFER, con montos de 353.874 a 10.000.000. El umbral exacto no se confirmó. | validado en el dataset completo; **prohibida** (es salida de una regla) |

## Hallazgos del EDA

> Meta de la Fase 1: 5–8 hallazgos, cada uno con su gráfico o tabla.

| # | Hallazgo | Evidencia (sección del notebook) | Implicación para el diseño |
|---|---|---|---|
| 1 | CASH_OUT (369.242) y PAYMENT (345.303) son los tipos más frecuentes y DEBIT el menos (7.004). CASH_OUT mueve el mayor monto total (67.879 millones), seguido de TRANSFER (53.964 millones). TRANSFER tiene el promedio más alto (633.793, frente a 183.833 de CASH_OUT); PAYMENT (11.169) y DEBIT (5.799) son de monto pequeño. | Sección 1 | TRANSFER y CASH_OUT concentran la mayor parte del dinero. |
| 2 | El fraude aparece solo en TRANSFER (438 de 85.144; 0,51%) y CASH_OUT (452 de 369.242; 0,12%): 890 fraudes en 1.030.563 transacciones. PAYMENT, DEBIT y CASH_IN no tienen ninguno. La tasa del dataset completo puede ser distinta. | Sección 2 (gráfico de barras) | El modelo y las reglas AML se limitan a TRANSFER y CASH_OUT. |
| 3 | En CASH_OUT la mediana del fraude es ~2 veces la normal (335 mil frente a 154 mil) y el p95 ~12 veces (5,49 M frente a 448 mil). En TRANSFER la mediana del fraude no es mayor (351 mil frente a 463 mil), pero el p95 es ~3 veces (5,52 M frente a 1,80 M). | Sección 3 (diagrama de caja, escala logarítmica) | El monto por sí solo no separa el fraude; hay que combinarlo con los saldos. |
| 4 | En fraudes (TRANSFER y CASH_OUT) la cuenta origen se vacía (~96–98%) y queda en 0 (~99%). En TRANSFER fraudulento el destino tenía saldo previo 0 (~99%). En transacciones normales los saldos de origen "no cuadran" en ~89–95%, probable artefacto del simulador. | Sección 4 (tabla por `type` e `isFraud`) | La señal de cuenta vaciada es útil si se calcula con `amount` y `oldbalanceOrg` (datos previos). Los saldos posteriores y el error de saldo son artefactos: se prohíben. |
| 5 | El simulador no enlaza un TRANSFER con un CASH_OUT posterior de la misma cuenta: las pruebas por capas (nombre, nombre + monto, nombre + monto + step) dan 12 / 0 / 0 coincidencias en todos los TRANSFER. _(re-ejecutar la celda para confirmar)_ | Sección 5 | La regla 1 de la Fase 4 (vaciado seguido de CASH_OUT del mismo monto) no puede apoyarse en ese enlace; hay que definirla de otra forma. |
| 6 | Los comercios (`M`) solo reciben PAYMENT y no tienen fraude: todo el fraude va a clientes (452 en CASH_OUT, 438 en TRANSFER). Hay ~440.000 cuentas destino y ~82% recibe una sola transacción. De ~884 cuentas destino con fraude, ~32% recibió 1 transacción y ~72% recibió 10 o menos. Salvedad: `n_received` incluye la transacción fraudulenta (sesgo leve al alza). | Sección 6 (gráficos 6a y 6b) | La regla de embudo (Fase 4, regla 2) tiene señal parcial y no basta sola. |
| 7 | La regla original `isFlaggedFraud`, en el dataset completo, marca 16 filas (todas TRANSFER): precisión 100% (16/16) y recall 0,19% (16 de unos 8.200 fraudes; anotar el total exacto). En la muestra de 72 h no marcó ninguna. | Sección 7 | Es la línea base que las reglas y el modelo deben superar. |
| 8 | Fuga de información: los IDs de cuenta casi no se repiten, `isFlaggedFraud` es salida de una regla, y los saldos posteriores y el error de saldo reflejan un artefacto del simulador (en TRANSFER, `newbalanceDest == 0` es 95% en fraude frente a 0,9% en normales; `error_balance_origin` es 1–4% en fraude frente a 89–95% en normales). | Sección 8 | Lista de columnas prohibidas (abajo). |

## Features candidatas

> Solo información disponible antes o en el momento de la transacción. Las ventanas se calculan **solo hacia atrás** (sin mirar el futuro). Se construyen en la Fase 4 y se evalúan contra `isFraud`.

| Feature | Cálculo | Por qué |
|---|---|---|
| Cuenta vaciada | `amount == oldbalanceOrg` | Hallazgo 4: ~96–98% en fraudes. Ojo: en normales es 0%, rareza del simulador; con datos reales también puede ser legítimo. |
| Ratio de monto sobre saldo | `amount / oldbalanceOrg` | Generaliza la señal anterior a vaciados parciales. |
| Destino sin saldo previo | `oldbalanceDest == 0` | Hallazgo 4: ~99% en TRANSFER fraudulento (11% en normales). |
| Tipo de transacción | `type` | El fraude solo existe en TRANSFER y CASH_OUT. |
| Hora del día | derivada de `step` | Patrones horarios (por validar). |
| Actividad reciente del origen | número y monto de transacciones en la última 1 h y 24 h | Comportamiento de la cuenta, sin usar el ID. |
| Remitentes distintos del destino | cuántos orígenes distintos recibió en las últimas 24 h | Hallazgo 6: señal parcial para cuentas mula. |
| Monto frente al histórico | `amount` comparado con el historial previo de la cuenta | Monto inusual (regla 4 de la Fase 4). |

## Columnas prohibidas para el modelo

| Columna | Razón |
|---|---|
| `nameOrig`, `nameDest` | Casi cada ID aparece una sola vez (razón de IDs distintos 0,9998 en origen y 0,43 en destino; ~82% de los destinos recibe 1 sola transacción). El modelo memorizaría cuentas y no generalizaría. El comportamiento por cuenta se construye como feature. |
| `isFlaggedFraud` | Salida de una regla del simulador (16 filas, todas TRANSFER, recall 0,19%). Usarla sería aprender de una regla ya existente. Se conserva como línea base de comparación. |
| `newbalanceOrig`, `newbalanceDest` | Saldos posteriores a la transacción. En TRANSFER el destino termina en 0 en el 95% de los fraudes y en el 0,9% de los normales: patrón incoherente que viene del simulador. |
| `error_balance_origin` | Se calcula con `newbalanceOrig`. En fraude los saldos cuadran casi siempre (1–4% de error) y en no fraude casi nunca (89–95%): artefacto del simulador. |

## Columnas permitidas

| Columna | Razón |
|---|---|
| `oldbalanceOrg`, `oldbalanceDest`, `amount`, `type`, `step` | Se conocen antes de que ocurra la transacción. |
| Señal de cuenta vaciada (`amount == oldbalanceOrg`) | Se calcula con datos previos. Advertencia: en normales es 0%, rareza del simulador. |
