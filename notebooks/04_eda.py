# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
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

type_df = (
    df.groupBy("type")
    .agg(
        F.count("*").alias("Cantidad"),
        F.round(F.sum("amount") / 1e6, 1).alias("total_millones"),
        F.round(F.avg("amount"), 0).alias("avg"),
    )
    .orderBy(F.desc("avg"))
)

display(type_df)

# COMMAND ----------

spark.sql("""
SELECT type, count(*) as Cantidad, sum(amount) as total, avg(amount) as avg
FROM paysim
GROUP BY type
ORDER BY Cantidad desc
""").display()

# COMMAND ----------

import matplotlib.pyplot as plt

pdf = type_df.toPandas().sort_values("Cantidad", ascending=False)

fig, axes = plt.subplots(1, 3, figsize=(15, 4))
paneles = [
    ("Cantidad", "Número de transacciones", 1),
    ("total_millones", "Monto total (millones)", 1),
    ("avg", "Monto promedio (miles)", 1000),
]
for ax, (columna, titulo, divisor) in zip(axes, paneles):
    ax.bar(pdf["type"], pdf[columna] / divisor, color="steelblue")
    ax.set_title(titulo)
    ax.tick_params(axis="x", rotation=45)
    ax.ticklabel_format(axis="y", style="plain")
plt.tight_layout()
plt.show()

# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 1:** 
# MAGIC Hallazgo 1: En las primeras 72 horas, CASH_OUT (369.242) y PAYMENT (345.303) son los tipos más frecuentes, y DEBIT el menos frecuente (7.004).
# MAGIC  CASH_OUT mueve el mayor total de dinero (67.879 millones), seguido de TRANSFER (53.964 millones). TRANSFER tiene el monto promedio más alto (633.793), con mucha diferencia sobre CASH_OUT (183.833). Pese a ser pocas transacciones (85.144), concentra mucho dinero por operación. PAYMENT es muy frecuente pero de monto pequeño (promedio 11.169), y DEBIT tiene el promedio más bajo (5.799).
# MAGIC  Hipótesis a verificar: TRANSFER y CASH_OUT son los tipos con más dinero en juego, así que son candidatos a concentrar el fraude (sección 2). Aquí no se usó isFraud, así que no se puede afirmar nada sobre fraude.
# MAGIC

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

spark.sql("""
SELECT type, concat(round(sum(isFraud)/count(*)*100,2),'%') as porcentaje 
FROM paysim
GROUP BY type
""").display()


# COMMAND ----------

fraud_by_type = (
    df.groupBy("type")
    .agg(
        F.count("*").alias("total_tx"),
        F.sum("isFraud").alias("fraud_tx"),
        (F.sum("isFraud") / F.count("*") * 100).alias("fraud_pct"),
    )
    .withColumn("fraud_pct", F.round("fraud_pct", 4))
    .orderBy(F.desc("fraud_pct"))
)
display(fraud_by_type)

# COMMAND ----------

fraud_by_type.printSchema()

# COMMAND ----------

import matplotlib.pyplot as plt

pdf = fraud_by_type.select("type", "fraud_pct").toPandas()

colores = ['#ff9999', '#66b3ff', '#99ff99', '#ffcc99', '#c2c2f0']

plt.figure(figsize=(8,5))
plt.bar(pdf["type"], pdf["fraud_pct"], color="steelblue")
plt.ylabel("Tasa de fraude (%)")
plt.xlabel("Tipo de transacción")
plt.title("Tasa de fraude por tipo de transacción")
plt.show()

# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 2:** En la muestra de 72 horas (1.030.563 transacciones, 890 fraudes), el fraude aparece solo en TRANSFER (438 de 85.144; 0,51 %) y CASH_OUT (452 de 369.242; 0,12 %). PAYMENT, DEBIT y CASH_IN tienen 0 fraudes en más de 576.000 transacciones. Implicación: el modelo y las reglas AML se limitan a TRANSFER y CASH_OUT. Los conteos casi iguales sugieren el patrón TRANSFER→CASH_OUT, pero en la sección 5 no se pudo enlazar por cuenta y monto. La tasa de la muestra puede diferir de la del dataset completo.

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

fraud_no_fraud = (
    df.filter(F.col("type").isin(["TRANSFER", "CASH_OUT"]))
    .groupBy("type","isFraud")
    .agg(
        F.count("*").alias("total_tx"),
        F.min("amount").alias("min_amount"), 
        F.expr("percentile_approx(amount, 0.25)").alias("q1_amount"),
        F.expr("percentile_approx(amount, 0.5)").alias("median_amount"),
        F.expr("percentile_approx(amount, 0.75)").alias("q3_amount"),
        F.expr("percentile_approx(amount, 0.95)").alias("p95_amount"),
        F.max("amount").alias("max_amount")
    

    )
)
display(fraud_no_fraud)



# COMMAND ----------

import matplotlib.pyplot as plt
import pandas as pd

# Convertimos usando collect() si todavía es un DataFrame de Spark
if not isinstance(fraud_no_fraud, pd.DataFrame):
    fraud_no_fraud = pd.DataFrame([row.asDict() for row in fraud_no_fraud.collect()])

# Ordenamos para que se vea limpio en el gráfico
fraud_no_fraud = fraud_no_fraud.sort_values(by=["type", "isFraud"])

# Preparamos los diccionarios con el formato exacto que pide ax.bxp()
stats_boxplot = []
for _, row in fraud_no_fraud.iterrows():
    stats_boxplot.append({
        'label': f"{row['type']}\n(Fraude: {row['isFraud']})",
        'whislo': row['min_amount'],
        'q1': row['q1_amount'],
        'med': row['median_amount'],
        'q3': row['q3_amount'],
        'whishi': row['max_amount']
    })

# Dibujamos el gráfico
fig, ax = plt.subplots(figsize=(9, 5))
ax.bxp(stats_boxplot, showfliers=False)

ax.set_yscale("log")
ax.set_title("Distribución de Montos por Tipo y Fraude")
ax.set_ylabel("Monto (escala logarítmica)")
ax.grid(True, axis='y', linestyle='--', alpha=0.6)

plt.show()



# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 3:** *Muestra de 72 horas, solo TRANSFER y CASH_OUT. Por confirmar con el dataset completo.*
# MAGIC
# MAGIC | Tipo | Grupo | Transacciones | Mediana | p95 | Máximo |
# MAGIC |---|---|---|---|---|---|
# MAGIC | CASH_OUT | Fraude | 452 | 335 mil | 5,49 M | 10 M |
# MAGIC | CASH_OUT | Normal | 368.790 | 154 mil | 448 mil | 1,78 M |
# MAGIC | TRANSFER | Fraude | 438 | 351 mil | 5,52 M | 10 M |
# MAGIC | TRANSFER | Normal | 84.706 | 463 mil | 1,80 M | 6,42 M |
# MAGIC
# MAGIC **Qué vemos**
# MAGIC - En CASH_OUT el fraude mueve más dinero: la mediana es ~2 veces la normal y el p95 es ~12 veces.
# MAGIC - En TRANSFER la mediana del fraude no es mayor que la normal, pero su cola es más larga (p95 ~3 veces).
# MAGIC - Los fraudes de ambos tipos comparten mínimo, Q1 y máximo (10 M). Sugiere que el mismo monto se transfiere y luego se retira (hipótesis no confirmada: en la sección 5 no se pudo enlazar por cuenta y monto).
# MAGIC
# MAGIC **Implicación:** el monto por sí solo no separa el fraude. Hay que combinarlo con los saldos (por ejemplo `amount / oldbalanceOrg` y cuenta vaciada) en las reglas y el modelo.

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

fraud_balanced = (
    df.groupBy("type","isFraud")
    .agg(
        F.count("*").alias("n_rows"),
        F.avg(F.when(F.col("amount") == F.col("oldbalanceOrg"), 1).otherwise(0)).alias("count_empty"),
        F.avg(F.when(F.col("newbalanceOrig") == 0, 1).otherwise(0)).alias("orig_ending_balance_0"),
        F.avg(F.when(F.col("newbalanceDest") == 0, 1).otherwise(0)).alias("dest_ending_balance_0"),
        F.avg(F.when(F.abs(F.col("oldbalanceOrg") - F.col("amount") - F.col("newbalanceOrig")) > 0.01, 1).otherwise(0)).alias("error_balance_origin"),
        F.avg(F.when(F.col("oldbalanceDest")  == 0, 1).otherwise(0)).alias("destiny_0")
    ) 
)
display(fraud_balanced)


# COMMAND ----------


import matplotlib.pyplot as plt

pdf = fraud_balanced.toPandas()
pdf = pdf[pdf["type"].isin(["TRANSFER", "CASH_OUT"])]

tabla = pdf.pivot(index="type", columns="isFraud", values="count_empty") * 100
tabla.columns = ["Normal", "Fraude"]

ax = tabla.plot(kind="bar", figsize=(10, 6), color=["#4C78A8", "#E45756"])
ax.set_title("Cuenta origen vaciada (monto = saldo previo) por tipo de transacción")
ax.set_ylabel("% de transacciones")
ax.set_xlabel("Tipo de transacción")
ax.set_ylim(0, 100)
plt.xticks(rotation=0)
plt.show()

# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 4:** En las transacciones fraudulentas, el monto equivale casi siempre a todo el saldo de la cuenta origen (≈96–98%), que queda en 0 (≈99%). Esto ocurre tanto en TRANSFER como en CASH_OUT, y coincide con el patrón de toma de cuenta. En TRANSFER, además, la cuenta destino ya estaba en 0 antes de recibir el dinero (≈99%), lo que apunta a una cuenta mula; en CASH_OUT esa señal es mucho más débil (27% vs 13% en transacciones normales). En las transacciones normales el vaciado completo no aparece (0%), y los saldos de origen no cuadran con frecuencia (≈89–95%), lo que sugiere un artefacto del simulador; esto se revisa en la sección de fuga de información.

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


fraud_patron = (
    df.filter(F.col("type").isin("TRANSFER"))
    .alias("t")
    .join(
        df.filter(F.col("type").isin("CASH_OUT"))
        .alias("c"),
        on=(F.col("t.nameDest") == F.col("c.nameOrig"))
        & (F.col("t.amount") == F.col("c.amount"))
        & (F.col("c.step") >= F.col("t.step")),
        how="left",
    )
    .select(
        F.col("t.nameDest"),
        F.col("t.amount").alias("amount_transfer"),
        F.col("t.step").alias("step_transfer"),
        F.col("t.isFraud"),
        F.col("t.nameOrig").alias("nameOrig_transfer"),
        F.col("c.nameOrig").alias("nameOrig_cash"),
        F.col("c.amount").alias("amount_cash"),
        F.col("c.step").alias("step_cash"),
    )
)
display(fraud_patron)


# COMMAND ----------


# Paso A: una fila por transfer, con 1 si tuvo al menos una pareja
por_transfer = (
    fraud_patron
    .groupBy("nameOrig_transfer", "step_transfer", "amount_transfer", "isFraud")
    .agg(
        F.max(F.when(F.col("step_cash").isNotNull(), 1).otherwise(0)).alias("tiene_pareja")
    )
)

# Paso B: proporción de transfers con pareja, separada por fraude / no fraude
resultado = (
    por_transfer
    .groupBy("isFraud")
    .agg(
        F.count("*").alias("n_transfers"),
        F.avg("tiene_pareja").alias("prop_con_pareja")
    )
)
display(resultado)

# COMMAND ----------


t = df.filter(F.col("type") == "TRANSFER").alias("t")
c = df.filter(F.col("type") == "CASH_OUT").alias("c")

cond_nombre = F.col("t.nameDest") == F.col("c.nameOrig")
cond_monto  = F.col("t.amount") == F.col("c.amount")
cond_step   = F.col("c.step") >= F.col("t.step")

pruebas = {
    "1. solo nombre":        cond_nombre,
    "2. nombre + monto":     cond_nombre & cond_monto,
    "3. nombre+monto+step":  cond_nombre & cond_monto & cond_step,
}

for nombre, cond in pruebas.items():
    n = t.join(c, on=cond, how="inner").select("t.isFraud", "t.nameOrig", "t.step").distinct().count()
    print(nombre, "->", n, "transfers con pareja")

# COMMAND ----------

import matplotlib.pyplot as plt

valores = []
for nombre, cond in pruebas.items():
    n = t.join(c, on=cond, how="inner").select("t.isFraud", "t.nameOrig", "t.step").distinct().count()
    print(nombre, "->", n, "transfers con pareja")
    valores.append(n)

etiquetas = list(pruebas.keys())

fig, ax = plt.subplots(figsize=(8, 4))
barras = ax.bar(etiquetas, valores)
ax.bar_label(barras)
ax.set_title("El simulador no enlaza TRANSFER con CASH_OUT por cuenta y monto")
ax.set_ylabel("Transfers con pareja")
plt.tight_layout()
plt.show()

# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 5:** En la muestra de 72 horas, ningún TRANSFER tiene un CASH_OUT posterior de la cuenta destino por el mismo monto, ni en fraudes (438) ni en transacciones normales (84.706). Solo 12 transfers tienen una cuenta destino que aparece después como origen de un CASH_OUT, y en ninguno coincide el monto. Es coherente con un artefacto del simulador: las cuentas de los retiros fraudulentos no se enlazan con las cuentas que recibieron el dinero. El patrón de cadena TRANSFER → CASH_OUT existe en el negocio, pero en estos datos no se puede reconstruir uniendo por cuenta y monto.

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

from pyspark.sql import functions as F 
fraud_merchant = (
    df.withColumn("is_merchant", F.when(F.col("nameDest").like("M%"), "merchant").otherwise("customer"))
    .groupBy("is_merchant","type")
    .agg(
        F.count("*").alias("n_received"),
        F.sum("isFraud").alias("total_fraud")    
    )
    .orderBy("is_merchant", "type") 
)
display(fraud_merchant)

# COMMAND ----------

from pyspark.sql import functions as F
por_cuenta = (
    df.groupBy("nameDest")
    .agg(
        F.count("*").alias("n_received"),
        F.countDistinct("nameOrig").alias("name_origin"),
        F.sum("isFraud").alias("total_fraud"),
    )
)
display(por_cuenta.orderBy(F.desc("n_received")).limit(20))

# COMMAND ----------

from pyspark.sql import functions as F
fraud_count = (
    por_cuenta.groupBy("n_received")
    .agg(
        F.count("*").alias("total_count")
    )
    .orderBy("n_received")
)
display(fraud_count)

# COMMAND ----------

fraud_accounts = (
    por_cuenta.filter(F.col("total_fraud") > 0)
    .groupBy("n_received")
    .agg(F.count("*").alias("n_cuentas_con_fraude"))
    .orderBy("n_received")
)
display(fraud_accounts)

# COMMAND ----------

import matplotlib.pyplot as plt

pdf = fraud_merchant.toPandas()
pdf["destino"] = pdf["is_merchant"].map({"merchant": "Comercio (M)", "customer": "Cliente (C)"})
pdf["pct_fraude"] = 100 * pdf["total_fraud"] / pdf["n_received"]
piv = pdf.pivot(index="type", columns="destino", values="pct_fraude").fillna(0)

ax = piv.plot(kind="bar", figsize=(8, 4.5), rot=0, color=["#4C72B0", "#DD8452"])
for c in ax.containers:
    ax.bar_label(c, fmt="%.2f%%", fontsize=8, padding=2)
ax.set_title("Tasa de fraude por tipo de transacción y tipo de cuenta destino")
ax.set_xlabel("Tipo de transacción")
ax.set_ylabel("% de transacciones con fraude")
plt.tight_layout()
plt.show()

# COMMAND ----------

a = fraud_count.toPandas()
b = fraud_accounts.toPandas()
d = a.merge(b, on="n_received", how="left").fillna(0)

# % calculado sobre el total de cuentas, antes de recortar a 30
d["todas_pct"] = 100 * d["total_count"] / d["total_count"].sum()
d["fraude_pct"] = 100 * d["n_cuentas_con_fraude"] / d["n_cuentas_con_fraude"].sum()
d = d[d["n_received"] <= 30].sort_values("n_received")

fig, ax = plt.subplots(figsize=(9, 4.5))
w = 0.4
ax.bar(d["n_received"] - w/2, d["todas_pct"], w, label="Todas las cuentas")
ax.bar(d["n_received"] + w/2, d["fraude_pct"], w, label="Cuentas con fraude")
ax.set_yscale("log")
ax.set_xlim(0.5, 30.5)
ax.set_title("Transacciones recibidas por cuenta destino")
ax.set_xlabel("n_received (transacciones recibidas)")
ax.set_ylabel("% de cuentas (escala log)")
ax.legend()
plt.tight_layout()
plt.show()

# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 6:** (a) Los comercios (M) solo reciben PAYMENT y no tienen fraude; todo el fraude llega a cuentas cliente (452 en CASH_OUT, 438 en TRANSFER). (b) Las cuentas destino con fraude reciben más transacciones que la típica (~32 % recibe una sola, frente a ~82 % del total), pero ~72 % recibe 10 o menos. La regla de embudo tiene señal parcial y no basta por sí sola. Salvedad: n_received incluye la propia transacción fraudulenta y se midió con la muestra de 72 horas; se repetirá con el dataset completo.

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

from pyspark.sql import functions as F
matriz_fraud = (
    df.groupBy("isFlaggedFraud","isFraud")
    .agg(
        F.count("*").alias("n")
    )
    .orderBy("isFlaggedFraud", "isFraud")
)
display(matriz_fraud)

# COMMAND ----------

filas = matriz_fraud.collect()
print(filas)

# COMMAND ----------

rows = filas
dict_fraud = {(fila["isFlaggedFraud"], fila["isFraud"]): fila["n"] for fila in rows}
print(dict_fraud)

# COMMAND ----------

TP = dict_fraud.get((1, 1),0)
FP = dict_fraud.get((1, 0), 0)
FN = dict_fraud.get((0, 1), 0)
TN = dict_fraud.get((0, 0), 0)

print(TP, FP, FN, TN)

# COMMAND ----------

precision = None if (TP + FP) == 0 else TP / (TP + FP)
recall = None if (TP + FN) == 0 else TP / (TP + FN)

texto_precision = "no definida (sin alertas)" if precision is None else f"{precision:.1%}"
print(f"Precisión: {texto_precision}")

print(f"Recall: {recall:.1%}")

# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 7:** En la muestra de 72 horas, la regla original (isFlaggedFraud) no marcó ninguna transacción: TP = 0, FP = 0, FN = 890. La precisión no está definida (no hubo alertas) y el recall es 0%: deja pasar todo el fraude. Con el dataset completo (sección 8) marca solo 16 transacciones, todas TRANSFER y todas fraude: precisión 100% y recall 0,19% (16 de unos 8.200 fraudes). Es la línea base que reglas y modelo deben superar.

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

from pyspark.sql import functions as F
distinct_count = (
    df.agg(
        F.count_distinct("nameOrig").alias("orig_distinct"),
        F.count_distinct("nameDest").alias("dest_distinct"),
        F.count("*").alias("n")
        
        
    )
    .withColumn("origin_ratio",(F.col("orig_distinct") / F.col("n")))
    .withColumn("dest_ratio",(F.col("dest_distinct") / F.col("n")))
   
)
display(distinct_count)


# COMMAND ----------

df_full = spark.read.csv(csv_path, header=True, schema=schema)

full_fraud = (
    df_full.filter(F.col("isFlaggedFraud") == 1)
    .groupBy("type")
    .agg(
        F.count("*").alias("total_tx"),
        F.min("amount").alias("min_amount"), 
        F.max("amount").alias("max_amount"),
    )
    .orderBy("total_tx")
)
display(full_fraud)



# COMMAND ----------

total_fraud_df = (
    df_full.filter(F.col("isFraud") == 1)
    .groupBy("isFraud")
    .agg(
        F.count("*").alias("total_tx")
    )
    .orderBy("total_tx")
)
display(total_fraud_df)

# COMMAND ----------

total_fraud = df_full.filter(F.col("isFraud") == 1).count()
caught = df_full.filter((F.col("isFlaggedFraud") == 1) & (F.col("isFraud") == 1)).count()
if total_fraud > 0:
    recall = (caught / total_fraud) * 100
    print(f"Fraudes totales: {total_fraud} | atrapados: {caught} | recall: {recall:.2f}%")
else:
    recall = None
    print("No hay fraudes")


# COMMAND ----------

# MAGIC %md
# MAGIC **Hallazgo 8:** hay tres riesgos de fuga de información. (a) `isFlaggedFraud` es la salida de una regla del simulador (16 filas, todas TRANSFER, en el dataset completo): se usa solo como línea base. (b) Casi cada ID de cuenta aparece una sola vez (razón de distintos ≈ 0,9998 en origen y ≈ 0,43 en destino, muestra de 72 h): el modelo memorizaría cuentas. (c) Los saldos posteriores separan las clases de forma sospechosa (en TRANSFER `newbalanceDest == 0` es 95% en fraude frente a 0,9% en normales; el error de saldo de origen es 1–4% frente a 89–95%): artefacto del simulador.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Cierre
# MAGIC
# MAGIC **Features candidatas** (solo información disponible antes o en el momento de la transacción; ventanas solo hacia atrás):
# MAGIC - Cuenta vaciada (`amount == oldbalanceOrg`) y ratio `amount / oldbalanceOrg`.
# MAGIC - Destino sin saldo previo (`oldbalanceDest == 0`).
# MAGIC - Tipo de transacción y hora del día.
# MAGIC - Número y monto de transacciones del origen en la última 1 h y 24 h.
# MAGIC - Remitentes distintos que recibió el destino en las últimas 24 h.
# MAGIC - Monto frente al historial previo de la cuenta.
# MAGIC
# MAGIC **Columnas prohibidas para el modelo** (y por qué):
# MAGIC - `nameOrig`, `nameDest`: IDs que casi no se repiten; no generalizan.
# MAGIC - `isFlaggedFraud`: salida de una regla del simulador; queda como línea base.
# MAGIC - `newbalanceOrig`, `newbalanceDest`: saldos posteriores con artefacto del simulador.
# MAGIC - `error_balance_origin`: se calcula con `newbalanceOrig`.
