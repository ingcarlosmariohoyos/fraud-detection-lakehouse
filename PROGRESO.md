# PROGRESO.md — Fraud Detection Lakehouse

> Memoria del proyecto entre sesiones. Claude Code lo lee al iniciar y lo actualiza al cerrar cada fase.
> Las reglas fijas del proyecto viven en `CLAUDE.md`; aquí solo va el avance.

---

## Estado actual

- **Fase en curso:** Fase 1 — EDA (en curso). Fase 0 completada.
- **Último paso completado:** secciones 1 a 6 del EDA hechas (`sample_steps = 72`). Hallazgo 4 (saldos): en fraudes TRANSFER/CASH_OUT la cuenta origen se vacía (~96-98%) y queda en 0 (~99%); en TRANSFER fraude el destino tenía saldo 0 (~99%); en normales los saldos de origen "no cuadran" mucho (~89-95%), probable artefacto del simulador (anotar en sección 8, fuga). Hallazgo 5 (TRANSFER→CASH_OUT): pruebas por capas (solo nombre → nombre+monto → nombre+monto+step) sobre todos los TRANSFER: 12 / 0 / 0 según la nota previa (re-ejecutar la celda `pruebas` para confirmar); el simulador no enlaza esas cuentas; la regla 1 de la Fase 4 no puede apoyarse en ese enlace. Hallazgo 6 (cuentas destino): (a) los comercios `M` solo reciben PAYMENT (345.303) y 0 fraude; todo el fraude va a clientes: 452 en CASH_OUT y 438 en TRANSFER. (b) ~440.000 cuentas destino; ~82% recibe 1 sola transacción; el top 20 son todas clientes `C` con `name_origin` = `n_received` (un remitente distinto por transacción). De ~884 cuentas con fraude, ~32% recibió 1 transacción y ~72% recibió 10 o menos → las cuentas con fraude reciben más que la típica, pero la regla de embudo (Fase 4, regla 2) tiene señal parcial y no basta sola. Salvedad: `n_received` cuenta todas las transacciones recibidas, incluida la fraudulenta (sesgo leve hacia valores altos). Gráficos 6a y 6b hechos.
  Hallazgo 7 (regla original `isFlaggedFraud`, código terminado; conclusión: es la línea base que reglas y modelo deben superar): matriz de confusión con `matriz_fraud` (72 h): (0,0)=1.029.673 y (0,1)=890; no hay filas con `isFlaggedFraud=1` → TP=0, FP=0, FN=890. Precisión no definida (0/0, sin alertas; no reportar como 0%); recall = 0% (no atrapó ninguno de los 890 fraudes). La expectativa "precisión alta, recall casi nulo" no se puede comprobar con la muestra; repetir con el dataset completo. Precisión y recall calculados en código (`dict_fraud` → TP/FP/FN/TN con `.get(clave, 0)`, `if/else` para la división por cero).
- **Próximo paso (2026-11-30):** el código del EDA ya está en el repo y los hallazgos 1–3 en el diccionario. Para cerrar la Fase 1: (1) Pull en el Git folder (descartando antes los cambios locales de `04_eda`); (2) *Run all* con `sample_steps = 72`; (3) anotar `total_fraud` y recall exactos de la sección 8 en el diccionario y el Hallazgo 7; (4) marcar la fase como completada y hacer el PR `dev` → `main`. Después: evaluación técnica y Fase 2.
- **Gráficos:** hechos todos los de los Hallazgos 3 a 6 (matplotlib, sin seaborn: no está instalado en serverless). Los gráficos los escribe Claude; las consultas, Carlos.
- **Pendiente menor:** repetir con el dataset completo más adelante las pruebas de los Hallazgos 5, 6 y 7 (matriz de `isFlaggedFraud`) y la razón de IDs distintos de la sección 8(b) (`nameOrig` ≈ 0,9998 y `nameDest` ≈ 0,4269 en la muestra de 72 h).
- **Sección 8 (fuga), avance:** (b) IDs de cuenta cerrada: `nameOrig` y `nameDest` crudos se prohíben (casi no se repiten; el comportamiento por cuenta se construye como feature en la Fase 4). (a) `isFlaggedFraud` cerrada con el dataset completo (`df_full`): solo 16 filas marcadas, todas `TRANSFER`, montos de 353.874 a 10.000.000; las 16 son fraude real → precisión 100%, recall 0,19% (16 de ~8.200 fraudes, anotar `total_fraud` exacto). Es salida de una regla del simulador → se prohíbe como feature y se usa como línea base. El umbral de la regla no se confirmó (el mínimo marcado es 353.874, no 200.000). (c) saldos posteriores cerrada con la tabla del Hallazgo 4 (muestra 72 h): en TRANSFER `newbalanceDest == 0` es 95% en fraude vs 0,9% en normales; `error_balance_origin` es 1-4% en fraude vs 89-95% en normales → artefactos del simulador.
  - **Columnas prohibidas:** `nameOrig`, `nameDest` (IDs, no generalizan; razón de distintos 0,9998 y 0,43); `isFlaggedFraud` (salida de regla del simulador; línea base); `newbalanceOrig`, `newbalanceDest` (saldos posteriores, artefacto); `error_balance_origin` (derivada de `newbalanceOrig`).
  - **Columnas permitidas:** `oldbalanceOrg`, `oldbalanceDest`, `amount`, `type`, `step` (se conocen antes de la transacción). Señal de cuenta vaciada (`amount == oldbalanceOrg`) válida, con la advertencia de que en normales es 0% (rareza del simulador).
  - **Sección 8 terminada.** Falta cerrar la Fase 1: `docs/diccionario_de_datos.md` (hallazgos + columnas prohibidas) y revisar que haya 5–8 hallazgos con gráfico.
- **Nombres de tablas en el notebook:** `fraud_merchant` = tabla de (a) (`is_merchant` × `type`); `por_cuenta` = una fila por `nameDest` (parte b); `fraud_count` = distribución de `n_received`; `fraud_accounts` = esa distribución solo para cuentas con fraude. No reutilizar el nombre `fraud_merchant` para (b).
- **Ojo:** no hacer Pull en el Git folder con cambios sin subir (ver bitácora de errores). Las correcciones finales de `04_eda.py` (hechas por Claude en el PC) aún no se han ejecutado en Databricks.
- **Modo de trabajo del EDA:** Carlos escribe el código de cada sección; Claude solo da preguntas, pistas y revisa (no entregar el código resuelto).
- **Curso:** "Data Transformation" ya vista.
- **Última actualización:** 2026-11-30

---

## Configuración de trabajo

- **Modelo base:** Sonnet 5.5, esfuerzo medio.
- **Esfuerzo alto:** Fase 4 (ventanas sin fuga de información) y Fase 5 (partición temporal, umbral por costo, métrica top-50/día). También ADRs importantes y pitch final.
- **Opus:** solo si hay un error que Sonnet no resuelve tras un par de intentos.
- **Esfuerzo bajo:** tareas mecánicas (`PROGRESO.md`, `schema.yml`, `.gitignore`).
- Claude avisa cuándo conviene cambiar de modelo o esfuerzo.

---

## Curso de Databricks

| Sección | Antes de | Visto |
|---|---|---|
| Introduction + Databricks Intelligence Platform (secciones 1–2) | Fase 0 | [x] |
| Data Governance & Quality, clases de Unity Catalog (sección 7 del curso) | Fase 0 | [ ] pendiente |
| Data Transformation | Fase 1 | [ ] |
| Data Ingestion and Loading | Fase 2 | [ ] |
| Incremental Data Processing | Fase 2 | [ ] |
| Data Governance & Quality (resto) | Fase 3 | [ ] |
| Productionizing Data Pipelines | Fase 6 | [ ] |
| Certification Overview | Después de Fase 9 | [ ] |

---

## Checklist por fase

### Fase 0 — Preparación (COMPLETADA 2026-10-31)
- [x] Repo en GitHub (ramas `main` y `dev`) conectado como Git folder en Databricks (rama `dev`)
- [x] `notebooks/00_setup_catalog.py` (catálogo `fraud_lakehouse` + esquemas, idempotente, con verificación)
- [x] Volumes de `landing` creados (`source_full`, `source_by_hour`, `incoming`)
- [x] PaySim descargado y subido a `landing.source_full/paysim.csv` (6.362.620 filas verificadas con `read_files`)
- [x] `.gitignore` y carpetas base (`notebooks/`, `docs/decisiones/`)
- [x] `docs/caso_de_negocio.md` escrito en mis palabras
- [x] Python 3.12 + `.venv` + `dbt-databricks` (dbt-core 1.12.6, adaptador 1.13.0); `profiles.yml` en `~/.dbt/` (fuera del repo); `dbt debug` pasa
- [x] Databricks CLI 1.22.1 instalado (falta autenticarlo; se hace en la Fase 2/6 cuando se use)
- [x] `dbt/fraud_dbt/dbt_project.yml` mínimo (sin modelos todavía)
- **DoD:** `SELECT` sobre el CSV desde el Volume funciona; `dbt debug` pasa; caso de negocio escrito.

### Fase 1 — EDA
- [ ] `notebooks/04_eda.py`
- [ ] Hallazgos en `docs/diccionario_de_datos.md`
- [ ] Riesgos de fuga de información identificados
- **DoD:** 5–8 hallazgos con gráfico; features candidatas y columnas prohibidas.

### Fase 2 — Simulación de llegada + Bronze (Auto Loader)
- [ ] `01_split_by_step.py`
- [ ] `02_arrival_simulator.py` + `ops.simulator_state`
- [ ] `03_bronze_autoloader.py`
- [ ] Prueba de idempotencia
- [ ] Prueba de archivo corrupto (`_rescued_data`)
- [ ] ADR: Auto Loader vs COPY INTO
- **DoD:** 3 corridas = 72 horas en bronze sin duplicados; prueba documentada.

### Fase 3 — Silver con dbt
- [ ] `sources.yml` con freshness
- [ ] `silver.transactions` (incremental, merge)
- [ ] `silver.accounts`
- [ ] Tests (unique, not_null, accepted_values, amount >= 0, test singular de negocio)
- [ ] `dbt docs` con linaje
- [ ] ADR: dbt vs Lakeflow Declarative Pipelines
- **DoD:** `dbt build --select silver` pasa; captura del linaje.

### Fase 4 — Gold: features y reglas AML (esfuerzo alto)
- [ ] `gold.transaction_features` (ventanas solo hacia atrás)
- [ ] `gold.aml_rule_hits` (5 tipologías) + `docs/reglas_aml.md`
- [ ] Desempeño de cada regla vs `isFraud`
- [ ] Test anti-fuga
- **DoD:** tabla de desempeño por regla; ninguna feature usa información futura.

### Fase 5 — Modelo ML con MLflow (esfuerzo alto)
- [ ] Partición temporal
- [ ] Línea base (regresión logística) + gradient boosting
- [ ] Métricas: PR-AUC, recall a precisión fija, dinero capturado en top 50/día
- [ ] Umbral por costo
- [ ] Modelo registrado en UC (`fraud_lakehouse.ml.fraud_classifier`, alias `champion`)
- [ ] Comparación reglas vs modelo vs `isFlaggedFraud`
- [ ] `06_batch_scoring.py` incremental
- **DoD:** ≥ 2 corridas comparables en MLflow; tabla comparativa; scoring incremental.

### Fase 6 — Cola de alertas, orquestación y operación
- [ ] `gold.alert_queue`
- [ ] `gold.kpi_daily`
- [ ] Job en Lakeflow Jobs con tareas dependientes
- [ ] `07_pipeline_metrics.py` + `ops.pipeline_runs`
- [ ] Job como código (`databricks.yml`, `resources/jobs.yml`)
- **DoD:** job corre de punta a punta; si falla un test dbt, se detiene y reporta.

### Fase 7 — Tablero Streamlit
- [ ] `08_export_snapshot.py`
- [ ] `app/data_access.py` (snapshot | live)
- [ ] Páginas: resumen, alertas, salud del pipeline
- [ ] Publicada en Streamlit Community Cloud
- [ ] Capturas en `docs/img/`
- [ ] ADR: Streamlit + snapshot vs Databricks Apps vs AI/BI
- **DoD:** app pública sin login; ambos modos funcionan; `secrets.toml` en `.gitignore`.

### Fase 8 — CI y calidad de código
- [ ] GitHub Actions: sqlfluff, `dbt parse`, pytest
- [ ] Tests unitarios de `src/`
- [ ] Trabajo con ramas y PRs
- **DoD:** CI en verde con badge en el README.

### Fase 9 — Empaquetado para entrevistas
- [ ] `README.md` (inglés) y `README.es.md`
- [ ] Video demo 3–5 min
- [ ] Portafolio web y CV
- [ ] Post de LinkedIn
- [ ] Pitch STAR con números reales
- **DoD:** un amigo sin contexto entiende el proyecto leyendo el README.

---

## Qué aprendí

(Se completa al cerrar cada fase.)

### Fase 0 (cerrada)
- Unity Catalog: jerarquía catálogo → esquema → objeto (tablas, Volumes); nombres de tres niveles.
- Idempotencia con `IF NOT EXISTS`; widgets para parámetros; notebooks como `.py` (texto plano, mejor para Git).
- Flujo de Git: escribo en el PC → commit/push a `dev` → Pull en Databricks → PR `dev` → `main` al cerrar un bloque → `git pull origin main` en `dev`.

---

## Decisiones tomadas

| Fecha | Decisión | ADR |
|---|---|---|
| 2026-10-31 | Usar Sonnet 5.5 con esfuerzo medio como base; subir en fases 4 y 5 | — |
| 2026-10-31 | `PROGRESO.md` como memoria entre sesiones; `CLAUDE.md` para reglas fijas | — |
| 2026-10-31 | Ramas `main` (estable) y `dev` (trabajo); PR de `dev` a `main` con merge normal, no squash | — |
| 2026-10-31 | El código se escribe solo en el PC; el Git folder de Databricks solo hace Pull y ejecuta | — |

---

## Bitácora de errores

(Error de Databricks → causa → solución. Sirve para preguntas de entrevista.)

- **Conflicto al hacer Pull en el Git folder** ("Conflict(s) from pull", "Error continue merge: tip of your current branch is behind remote").
  - Causa: la copia de Databricks tenía cambios sin subir y, además, `main` y `dev` divergieron tras fusionar un PR.
  - Solución: no resolver conflictos en Databricks; borrar y recrear el Git folder (todo está en GitHub). En el PC, `git pull origin main` en `dev` justo después de cada merge.
  - Pendiente: confirmar por qué Databricks modifica el archivo tras ejecutarlo.
