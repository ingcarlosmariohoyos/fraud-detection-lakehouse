# Diccionario de datos — PaySim

> Datos **sintéticos** (PaySim, Kaggle). El banco del caso (Banco Andino Digital) es ficticio.
> Este documento se completa con los resultados reales del notebook `notebooks/04_eda.py` (Fase 1).

## Columnas del archivo fuente

| Columna | Tipo | Descripción | Estado |
|---|---|---|---|
| `step` | int | Hora simulada (1–743). Se convierte a timestamp: `2026-01-01 00:00:00 + step horas`, zona America/Bogota (supuesto documentado). | por validar |
| `type` | string | CASH_IN, CASH_OUT, DEBIT, PAYMENT, TRANSFER. | por validar |
| `amount` | double | Monto de la transacción. | por validar |
| `nameOrig` | string | Cuenta que inicia la transacción. | por validar |
| `oldbalanceOrg` | double | Saldo de origen antes de la transacción. | por validar |
| `newbalanceOrig` | double | Saldo de origen después de la transacción. | por validar (riesgo de fuga) |
| `nameDest` | string | Cuenta destino. Prefijo `M` = comercio (hecho a comprobar). | por validar |
| `oldbalanceDest` | double | Saldo de destino antes. | por validar |
| `newbalanceDest` | double | Saldo de destino después. | por validar (riesgo de fuga) |
| `isFraud` | int | Etiqueta de fraude (variable objetivo). | por validar |
| `isFlaggedFraud` | int | Regla ingenua del sistema original (transferencias > 200.000). | por validar |

## Hallazgos del EDA

> Meta de la Fase 1: 5–8 hallazgos, cada uno con su gráfico o tabla. Se llenan después de correr el notebook con `sample_steps = 0`.

| # | Hallazgo | Evidencia (sección del notebook) | Implicación para el diseño |
|---|---|---|---|
| 1 |  | Sección 1 |  |
| 2 |  | Sección 2 |  |
| 3 |  | Sección 3 |  |
| 4 |  | Sección 4 |  |
| 5 |  | Sección 5 |  |
| 6 |  | Sección 6 |  |
| 7 |  | Sección 7 |  |
| 8 |  | Sección 8 |  |

## Features candidatas

_(pendiente: solo información disponible antes o en el momento de la transacción)_

## Columnas prohibidas para el modelo

_(pendiente: con la razón de cada una — fuga de información, regla original, IDs de alta cardinalidad, etc.)_
