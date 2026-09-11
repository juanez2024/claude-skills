---
name: finanzas-ez
description: Análisis financiero y tributario del grupo Eliana Zaia (EZ, ATA, Tutti, Lazza) sobre Odoo en vivo, más ficha pública de cualquier empresa colombiana (Supersociedades / REPS). Usar cuando Juan pida cruzar impuestos pagados contra Odoo, "qué pagamos de RST/ICA/IVA/retenciones", IVA descontable o prorrateo, tasa impositiva por empresa y mes, ver cómo se armó una declaración o un asiento, o "revisa en Supersociedades" / "dame la info de este NIT" (ventas, utilidad, tasa efectiva, patrimonio, evolución). Scripts determinísticos, solo lectura; Claude interpreta.
---

# finanzas-ez — Finanzas e impuestos del grupo EZ + empresas públicas

Scripts en `scripts/` (stdlib, read-only). Credenciales: reutiliza `claude-skills/odoo/config.env`
(nunca se imprimen). Todos aceptan `--empresa` con alias `EZ`, `ATA`, `TUTTI`, `LAZZA`
(`EZPERU` existe pero no tiene movimiento contable) o parte del nombre; varias con coma.

| Pregunta | Script |
|---|---|
| Cruce de la hoja de "impuestos pagados" de contabilidad contra Odoo; qué declaró y qué pagó cada empresa por bimestre; retenciones causadas vs pagadas | `impuestos_pagos.py --year 2026 [--empresa TUTTI] [--hasta-mes 8] [--csv-dir salidas]` |
| IVA descontable: cuánto se recupera, cuánto va a gasto/costo, pool de prorrateo por proveedor, mix gravado/excluido, IVA perdido como % de la venta | `iva_analisis.py --year 2026 --empresa EZ [--hasta-mes 8] [--top 20]` |
| Tasa impositiva por empresa y mes (venta sin intercompañía vs RST+ICA+renta; IVA aparte); CSV con el esquema de la hoja `Datos` del Excel formulado | `tasa_impositiva.py --year 2025 [--hasta-mes 6] [--empresa EZ] [--csv salidas/tasa.csv]` |
| Ver los asientos completos que tocan una cuenta (cómo se armó una declaración, un pago, una reclasificación) | `asientos_cuenta.py --cuenta 24950205 --year 2026 --empresa TUTTI [--min 1000000] [--solo credito]` |
| **Auditoría de IVA del mes**: clasificación (SKU exento/excluido, cuentas genéricas de Odoo, producto genérico en compras, retenciones por cliente), pendientes (borradores, extemporáneas, saldo a favor negativo, declaración sin cuadrar) y proporciones (prorrateo vs venta gravada, tarifa efectiva SIMPLE). Escribe la nota de corrida en Obsidian | `iva_auditor.py --year 2026 --mes 8 [--empresa] [--md f.md] [--json f.json] [--obsidian]` |
| Ficha pública de una empresa por NIT o nombre: ingresos, márgenes, UAI, renta, tasa efectiva, neta, activos, pasivos, patrimonio, ROE, empleados, 10 años | `empresa_publica.py --nit 890807529` · `empresa_publica.py --nombre normandy [--ciiu C1040]` |

Antes de interpretar impuestos leé `references/cuentas-impuestos.md` (mapa PUC verificado) y
`references/recetas.md` (reglas de lectura aprendidas el 2026-09-11: qué incluye el recibo del
SIMPLE, cuándo se pagan las retenciones, saldos a favor, qué preguntarle al contador, qué empresas
no están en Supersociedades y dónde buscarlas).

## Detector de errores: regla de aprendizaje continuo (pedido de Juan 2026-09-11)
Cada error real, falso positivo o forma nueva de leer un dato se registra **en el momento** en la nota Obsidian
`concepts/detector-errores-financieros-tributarios.md` (catálogo de reglas, errores confirmados, falsos positivos,
preguntas al contador, backlog) y, si aplica, se ajusta la regla en `iva_auditor.py`. La nota manda; el script la implementa.

## Reglas de presentación (pedido de Juan)
- Siempre **por empresa y por mes/bimestre**; decir si la venta excluye intercompañía (los scripts la excluyen).
- Nunca inventar una causación: si el mes está en cero, va en cero y se dice.
- Una diferencia contra una hoja externa se explica con el asiento (`asientos_cuenta.py`), no con hipótesis.
- Cifras de Odoo en COP; las de Supersociedades en **millones** de COP (el script ya convierte).
- Respuestas cortas, con tabla; el detalle largo va a CSV en la carpeta que Juan indique.

## Salidas
`--csv` / `--csv-dir` escriben CSV con `;` y BOM (se abren en Excel/Numbers con doble clic). Para Excel formulado usar openpyxl encima del CSV, como en `~/Downloads/Ventas e impuestos 2025 vs 2026 H1 - Grupo Eliana Zaia.xlsx`.

## Verificación
`python3 -m pytest -q tests` (helpers puros). Los scripts se validaron el 2026-09-11 contra los números
reconciliados a mano ese día: Tutti 2026 declaraciones 34.407.000 / 49.573.103 / 42.841.000 / 63.206.000
(IVA neto ene-feb 28.321.630 vs hoja 28.321.000), ventas H1 2026 iguales a la validación de dos vías,
Normandy 2025 tasa efectiva 35,2 %.
