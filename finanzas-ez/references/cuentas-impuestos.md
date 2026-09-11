# Cuentas de impuestos en Odoo — mapa verificado (2026-09-08, ampliado 2026-09-11)

Cuentas del PUC con movimiento real en el grupo, verificadas contra asientos `posted`.
Modelo: `account.move.line`. Filtro base: `parent_state = posted` (excluye solo cancelados).

## Resultado (lo que cuesta el período)
| Cuenta | Nombre | Uso |
|---|---|---|
| 51159505 | Impuesto RST | RST bruto del bimestre. Base de la tasa efectiva. |
| 51150505 | Industria y comercio | ICA del bimestre (SAS bajo SIMPLE). |
| 54050505 | Impuesto de Renta y Complementarios | Renta (EZ, una vez al año). |
| 5115700x | IVA descontable llevado a gasto | IVA del pool de prorrateo que no se pudo descontar. |
| 61359510 | IVA Materia Prima y Empaques | IVA de compras de productos excluidos, capitalizado en costo. |
| 51154005 | De vehículos | Impuesto vehicular (pago directo a gasto). |
| 51159510 | Otros | Sanciones/intereses de declaraciones (ej. ICA anual EZ). |

## Pasivos
| Cuenta | Nombre | Cómo leerla |
|---|---|---|
| 24950205 | Impuesto RST | **Crédito = declaración bimestral SIMPLE completa (ICA + RST neto + IVA neto)**; débito con banco = pago. |
| 240805xx | IVA generado 19 % / 5 % | Crédito en ventas; débito grande = cierre del período. |
| 240806xx | Venta anulada IVA | Notas crédito. |
| 24081005/10/35 | IVA descontable directo | Débito en compras atribuibles a gravados. |
| 24081505/10/15 | IVA descontable (prorrateo) | Pool común: solo se recupera el % de venta gravada. |
| 2365xx | Retención en la fuente por pagar | Crédito = practicada en el mes; se paga (débito) el mes siguiente. |
| 2367xx | Retención de IVA por pagar | Ídem. |
| 2368xx | Retención de ICA por pagar | Ídem, se declara bimestral. |
| 24120505 | ICA vigencia fiscal corriente | ICA anual EZ (régimen ordinario). |
| 24560510 | Impuesto plásticos (IPUSUI) | Pago anual EZ. |
| 28052005 | Aporte Fomento Ganadero (Fedegan) | Cuota mensual, se paga el mes siguiente. |
| 23657510 | Autorretención RST | Pasivo espejo de 13551555. |

## Activos: anticipos, retenciones a favor, saldos
| Cuenta | Nombre | Cómo leerla |
|---|---|---|
| 13309505 | Otros (anticipos) | **Crédito dentro de la declaración SIMPLE = descuento aplicado al RST** (ej. Tutti ene-feb 2026: 7.152.000; ATA 14.611.000). |
| 13552005 | Sobrantes en liquidación privada | Débito = saldo a favor generado (IVA negativo); crédito = aplicado en la siguiente declaración. Si queda negativo, se aplicó más de lo que había → preguntar al contador. |
| 13551705/10 | IVA retenido a favor | Crédito en la declaración = retenciones de IVA que restan del IVA a pagar. |
| 13551555 | Autorretención ventas RST 2,5 % | Anticipo a favor. |
| 13551005 | Anticipo ICA | Se aplica en la declaración anual (EZ). |
| 135518xx | ICA retenido | Ídem. |
| 13551515/50 | Retención en la fuente a favor | Se cruza en renta. |
| 13552015 | Saldo a favor renta / descuento tributario | Ej. IVA de activos fijos reales productivos (art. 258-1). |

## Advertencias que ya costaron confusión
- RST e ICA se causan **bimestralmente**: meses impares en cero; usar bimestre o acumulado.
- Operación pasó de LAZZA a ATA entre jul y ago 2025 y **volvió a LAZZA en jul 2026** (ATA sin ventas desde julio 2026). Leerlas juntas en esos tramos.
- EZ es persona natural en régimen ordinario: no causa RST; IVA cuatrimestral (pago en may/sep/ene); ICA anual en mayo; renta anual.
- Un negativo en una cuenta de gasto es reversión/ajuste, no impuesto del mes (Lazza RST dic-2025 −53,3 M).
- El gasto RST (5115) **no** es toda la carga RST: la declaración completa está en el crédito a 24950205. Mostrar ambas.
- Clasificación de venta gravada/excluida: por nombre de la cuenta 41xx ("Gravados"); confirmar con el contador. EZ ≈ 79 % excluida → prorrateo recupera ~21–28 %.
- `parent_state = posted` excluye solo cancelados; no hay borradores en 2025–2026.
