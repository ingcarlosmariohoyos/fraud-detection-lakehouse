# Databricks notebook source
# MAGIC %md
# MAGIC # 04 — EDA de PaySim (Fase 1)
# MAGIC
# MAGIC **Objetivo:** entender los datos y justificar decisiones de diseño con evidencia.
# MAGIC
# MAGIC **Cómo trabajar este notebook (de a poco):**
# MAGIC 1. Corre la sección 0 (ya está hecha, con explicación).
# MAGIC 2. En cada sección: lee la pregunta y la pista, escribe TU código en la celda vacía, córrelo y compara con el resultado esperado.
# MAGIC 3. Escribe tu **Hallazgo** con tus palabras en la celda markdown de cada sección.
# MAGIC 4. Si te trabas más de 15 minutos, pásale a Claude tu código y el error.
# MAGIC
# MAGIC **Reglas:** datos sintéticos (PaySim), banco ficticio. Solo lectura: este notebook no escribe tablas.
# MAGIC Usa `sample_steps = 72` mientras desarrollas y `0` (todo el dataset) solo una vez al final.

# COMMAND ----------

dbutils.widgets.text("catalog_name", "fraud_lakehouse", "Nombre del catálogo")
dbutils.widgets.text("sample_steps", "72", "Horas a usar (0 = todo)")

catalog = dbutils.widgets.get("catalog_name")
sample_steps = int(dbutils.widgets.get("sample_steps"))

csv_path = f"/Volumes/{catalog}/landing/source_full/paysim.csv"
print(f"Archivo: {csv_path}")
print(f"Horas a usar: {'todas' if sample_steps == 0 else sample_steps}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 0. Carga de datos (ya hecha, léela con calma)
# MAGIC
# MAGIC - Definimos el **esquema a mano** (en vez de `inferSchema`) para fijar los tipos y evitar una pasada extra sobre 470 MB.
# MAGIC - `header=True`: la primera línea del CSV trae los nombres de columna.
# MAGIC - Filtramos por `step <= sample_steps` para trabajar con una muestra y cuidar la cuota diaria.
# MAGIC - `createOrReplaceTempView("paysim")` nos deja usar también SQL (`spark.sql("SELECT ... FROM paysim")`).
# MAGIC - Spark es **perezoso**: `spark.read...` no lee nada hasta que una acción (`count`, `display`, `show`) lo pide.
# MAGIC - En serverless no existe `cache()`, así que cada consulta vuelve a leer el CSV (con 72 horas es barato).

# COMMAND ----------

from pyspark.sql import functions as F

schema = """
    step INT, type STRING, amount DOUBLE,
    nameOrig STRING, oldbalanceOrg DOUBLE, newbalanceOrig DOUBLE,
    nameDest STRING, oldbalanceDest DOUBLE, newbalanceDest DOUBLE,
    isFraud INT, isFlaggedFraud INT
"""

df = spark.read.csv(csv_path, header=True, schema=schema)
if sample_steps > 0:
    df = df.filter(F.col("step") <= sample_steps)

df.createOrReplaceTempView("paysim")

print("Filas:", df.count())
display(df.limit(5))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Conteos por tipo de transacción
# MAGIC
# MAGIC **Pregunta:** ¿cuántas transacciones hay de cada `type` y cuál es su monto total y promedio?
# MAGIC
# MAGIC **Pista:** `df.groupBy("type").agg(F.count("*"), F.sum("amount"), F.avg("amount"))`. Usa `.alias()` para nombrar las columnas
# MAGIC y `.orderBy()` para ordenar. Puedes hacerlo con DataFrame API **o** con `spark.sql(...)`; prueba las dos y compara.
# MAGIC
# MAGIC **Esperado:** 5 filas. CASH_OUT y PAYMENT son los tipos más frecuentes; TRANSFER tiene los montos promedio más altos.
# MAGIC
# MAGIC **Concepto nuevo:** agregaciones en Spark (`groupBy` + `agg`).

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 1)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 1:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Tasa de fraude por tipo
# MAGIC
# MAGIC **Pregunta:** ¿en qué tipos aparece el fraude y qué porcentaje de cada tipo es fraude? Comprueba el hecho "solo en TRANSFER y CASH_OUT".
# MAGIC
# MAGIC **Pista:** `isFraud` vale 0 o 1, así que `F.sum("isFraud")` cuenta los fraudes. La tasa es `n_fraud / n_tx * 100`
# MAGIC (usa `.withColumn()`). Después grafica con `matplotlib` (`df.toPandas()` solo sobre el resultado agregado, que es chico).
# MAGIC
# MAGIC **Esperado:** fraude > 0 solo en TRANSFER y CASH_OUT; tasa global cercana a 0.1 % (con 72 horas puede variar).
# MAGIC
# MAGIC **Concepto nuevo:** columnas derivadas (`withColumn`) y por qué `toPandas()` es seguro solo con datos agregados.

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 2)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 2:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Distribución de montos: fraude vs. no fraude
# MAGIC
# MAGIC **Pregunta:** ¿los fraudes tienen montos distintos a las transacciones normales? (solo TRANSFER y CASH_OUT)
# MAGIC
# MAGIC **Pista:** filtra con `F.col("type").isin(...)`. Para mediana y percentiles usa `percentile_approx(amount, 0.5)` en SQL
# MAGIC (el promedio engaña porque los montos son muy asimétricos). Agrupa por `isFraud`.
# MAGIC
# MAGIC **Esperado:** dos filas (0 y 1) con min, p25, mediana, p75, p99 y máx. Compara las medianas.
# MAGIC
# MAGIC **Concepto nuevo:** percentiles aproximados y por qué la mediana sirve más que el promedio.

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 3)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 3:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Comportamiento de saldos
# MAGIC
# MAGIC **Pregunta:** en los fraudes, ¿la cuenta de origen queda vacía? ¿Los saldos cuadran (`oldbalanceOrg - amount = newbalanceOrig`)?
# MAGIC ¿Cómo se ve el saldo de la cuenta destino antes y después?
# MAGIC
# MAGIC **Pista:** usa `CASE WHEN ... THEN 1 ELSE 0 END` dentro de un `AVG(...)` para obtener porcentajes. Agrupa por `type, isFraud`.
# MAGIC Indicadores sugeridos: cuenta vaciada (`amount = oldbalanceOrg`), `newbalanceOrig = 0`, error de saldo origen,
# MAGIC `oldbalanceDest = 0`.
# MAGIC
# MAGIC **Esperado:** el comportamiento de saldos de los fraudes es claramente distinto al de las transacciones normales.
# MAGIC
# MAGIC **Concepto nuevo:** `CASE WHEN` para construir indicadores y promediarlos.
# MAGIC
# MAGIC **Ojo, fuga de información:** si el simulador deja los saldos "raros" solo en fraudes, un modelo podría aprender ese
# MAGIC artefacto y no una señal real. Anótalo para la sección 8.

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 4)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 4:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Patrón TRANSFER → CASH_OUT (toma de cuenta)
# MAGIC
# MAGIC **Pregunta:** ¿la cuenta que recibe un TRANSFER hace después un CASH_OUT del mismo monto? ¿Pasa más en fraudes que en no fraudes?
# MAGIC
# MAGIC **Pista:** haz un `join` entre TRANSFERs y CASH_OUTs con tres condiciones: `nameDest = nameOrig`, mismo `amount` y
# MAGIC `step` del cash-out >= `step` del transfer. Usa `"left"` para conservar los transfers sin pareja. Renombra las columnas
# MAGIC antes del join (`.select(F.col("step").alias("t_step"), ...)`) para no confundirte. Luego agrupa por `isFraud` del transfer y
# MAGIC cuenta cuántos tuvieron pareja.
# MAGIC
# MAGIC **Esperado:** una proporción mucho mayor de TRANSFERs fraudulentos con CASH_OUT de pareja que de los normales.
# MAGIC
# MAGIC **Concepto nuevo:** joins con condiciones compuestas. Antes del join completo, prueba con 2 DataFrames de juguete de 3 filas.
# MAGIC
# MAGIC **Ojo:** en producción esta señal solo puede mirar hacia atrás en el tiempo (el CASH_OUT es posterior al TRANSFER).

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 5)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 5:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Cuentas destino y comercios
# MAGIC
# MAGIC **Pregunta:** (a) ¿las cuentas que empiezan con `M` son comercios y reciben fraude? (b) ¿cuántas transacciones recibe una cuenta
# MAGIC destino típica y cuáles son las más activas? ¿Las cuentas con fraude reciben muchas o pocas?
# MAGIC
# MAGIC **Pista:** (a) `CASE WHEN nameDest LIKE 'M%'` por `type`. (b) agrupa por `nameDest` y calcula `COUNT(*)`, `COUNT(DISTINCT nameOrig)`
# MAGIC y `SUM(isFraud)`; luego cuenta cuántas cuentas hay por cada valor de `n_received`.
# MAGIC
# MAGIC **Esperado:** no hay fraude con destino a comercios; la mayoría de cuentas destino recibe muy pocas transacciones.
# MAGIC
# MAGIC **Por qué importa:** decide si la regla AML "cuenta mula / embudo" tiene señal en este dataset.

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 6)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 6:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Calidad de `isFlaggedFraud` (la regla original)
# MAGIC
# MAGIC **Pregunta:** ¿qué tan buena es la regla ingenua del sistema original? Calcula su matriz de confusión, precisión y recall.
# MAGIC
# MAGIC **Pista:** agrupa por `isFlaggedFraud, isFraud` y cuenta. TP = flagged=1 y fraude=1; FP = flagged=1 y fraude=0; FN = flagged=0 y fraude=1.
# MAGIC Precisión = TP / (TP + FP). Recall = TP / (TP + FN). Cuidado con la división por cero si no hay flaggeados.
# MAGIC
# MAGIC **Esperado:** precisión alta pero recall casi nulo (atrapa poquísimos fraudes). Con 72 horas puede no haber flaggeados;
# MAGIC confírmalo con el dataset completo.
# MAGIC
# MAGIC **Por qué importa:** es la **línea base** que el proyecto debe superar.

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 7)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 7:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Riesgos de fuga de información (data leakage)
# MAGIC
# MAGIC **Pregunta:** ¿qué columnas no se deben usar en el modelo?
# MAGIC
# MAGIC **Revisa tres cosas:**
# MAGIC - **a) `isFlaggedFraud`:** ¿en qué tipos y con qué montos se activa? ¿Es una regla del simulador?
# MAGIC - **b) IDs de cuenta:** cuenta `COUNT(DISTINCT nameOrig)` frente al total de filas. Si casi cada ID aparece una vez, no generaliza.
# MAGIC - **c) Saldos posteriores** (`newbalanceOrig`, `newbalanceDest`): retoma la sección 4. ¿Separan las clases de forma sospechosa?
# MAGIC
# MAGIC **Esperado:** una lista corta de columnas prohibidas, cada una con su razón.
# MAGIC
# MAGIC **Pregunta de entrevista:** "¿cómo evitas fuga de información en las features?"

# COMMAND ----------

# TU CÓDIGO AQUÍ (sección 8)


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 8:** _(escríbelo tú)_

# COMMAND ----------

# MAGIC %md
# MAGIC ## Cierre
# MAGIC
# MAGIC Completa estas dos listas (y cópialas a `docs/diccionario_de_datos.md`):
# MAGIC
# MAGIC **Features candidatas** (solo información disponible antes o en el momento de la transacción):
# MAGIC _(tu lista)_
# MAGIC
# MAGIC **Columnas prohibidas para el modelo** (y por qué):
# MAGIC _(tu lista)_
