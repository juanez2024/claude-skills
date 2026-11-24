# Colombia — cómo se liquida y qué no muestra el arancel

Las **tarifas** salen siempre de `dian_arancel.py perfil`. Este archivo explica la mecánica y lista lo que hay que revisar aparte. Las cifras que aparecen aquí son de orientación y pueden haber cambiado: confírmelas en la norma vigente antes de usarlas.

## Cascada de tributos

| # | Tributo | Base | De dónde sale la tarifa |
|---|---|---|---|
| 1 | Arancel (gravamen) | Valor en aduana (CIF hasta el lugar de importación) | `gravamen` (general) o `acuerdos` (preferencial por origen) |
| 2 | Derechos antidumping / salvaguardia | Según la resolución (ad valorem sobre el valor, o diferencia frente a un precio base) | `proteccion_comercial` |
| 3 | IVA | Valor en aduana + arancel (+ derechos antidumping) | `iva` |
| 4 | Otros impuestos nacionales | Según cada norma | Parte en `otras_tarifas`; el resto, ver abajo |

Notas de mecánica:

- **Valor en aduana** = valor de transacción + flete + seguro + otros gastos hasta el puerto o lugar de importación. Ajustes (comisiones, regalías, envases) según el Acuerdo de Valoración de la OMC.
- **Tasa de cambio**: la declaración se liquida en pesos con la tasa de cambio aduanera vigente para la fecha de presentación (no la TRM del día de pago al proveedor). Verifique la regla vigente con la agencia de aduanas.
- **IVA**: es descontable para el importador responsable de IVA si el bien se destina a operaciones gravadas; para quien no puede descontarlo es costo. Hay bienes excluidos, exentos y con tarifa diferencial: lo que mande es lo que devuelve `iva` para la subpartida.
- **Si los derechos antidumping entran o no a la base del IVA** es un punto que conviene confirmar con la agencia de aduanas en el caso concreto; `liquidar.py` los incluye.

## Origen y acuerdos

- `acuerdos` lista el gravamen preferencial por acuerdo y país. Colombia tiene, entre otros, CAN, Alianza del Pacífico, Mercosur, México, Chile, Triángulo Norte, EE. UU., Canadá, Unión Europea, Reino Unido, AELC, Corea, Costa Rica, Israel. **No hay acuerdo con China**: paga el arancel general (y, en varios productos, antidumping).
- Para usar el preferencial se necesita: mercancía originaria según la regla del acuerdo (no basta que se embarque desde allí), prueba de origen válida (certificado o declaración, según el acuerdo) y transporte directo. Sin eso, aplica el general.
- La columna de índice/desgravación indica cronogramas: la tarifa preferencial puede cambiar de un año a otro. Por eso el script consulta por fecha (`--fecha AAAAMMDD` para una importación futura o pasada).
- Algunos acuerdos tienen contingentes (cupos) con una tarifa dentro del cupo y otra fuera: use `--completo` para ver `cupos`.

## Impuestos que el arancel MUISCA no muestra

Se revisan con `fuera_arancel.py revisar --pais CO --subpartida <código> [--plastico]`. Los parámetros, la norma y las fuentes están en `tarifas_fuera_arancel.json`.

| Impuesto | Cuándo mirarlo | Dónde se paga | ¿Recuperable? |
|---|---|---|---|
| Comestibles ultraprocesados (ICUI) | Alimentos de las partidas listadas (16.01, 16.02, 17.04, **18.06**, 19.04, 19.05, 20.05-20.08, 21.03, 21.05, 21.06…) con azúcar, sodio o grasa saturada **adicionados** por encima del umbral. Ser insumo industrial no lo excluye. | En la declaración de importación | No: es mayor costo |
| Bebidas ultraprocesadas azucaradas (IBUA) | Bebidas, concentrados, polvos y jarabes con azúcar añadido | En la declaración de importación | No |
| Plásticos de un solo uso | Envases, tapas, bolsas, film; también el empaque plástico en que llega cualquier mercancía | Declaración anual propia (no en la importación) | No, y no es deducible |
| Impuesto nacional al consumo | Vehículos, motos, aeronaves y otros bienes del Estatuto Tributario | — | — |
| Impuesto al carbono | Combustibles fósiles | — | — |
| Consumo departamental | Licores, vinos, cervezas, cigarrillos | — | — |

Los tres primeros los calcula `fuera_arancel.py`. Los tres últimos no están en el script: si la mercancía cae ahí, verifique la norma vigente con una búsqueda web y rotule la cifra como "por confirmar".

Orden de la liquidación cuando aplica el ICUI: arancel → IVA sobre (valor en aduana + arancel) → ICUI sobre (valor en aduana + arancel + IVA). `liquidar.py --icui` lo hace así, siguiendo la doctrina de la DIAN citada en el archivo de parámetros.

## Precedentes de clasificación de la DIAN

La DIAN publica sus resoluciones de clasificación arancelaria como PDF sueltos, sin índice consultable por script. Para encontrarlas, haga una búsqueda web restringida al sitio con la subpartida con puntos o el nombre de la mercancía, por ejemplo: `"2106.90.90.00" site:dian.gov.co/normatividad/ClasificacionArancelaria`. Descargue el PDF y léalo: trae la descripción de la mercancía, el análisis y la subpartida asignada. La DIAN tiene además una consulta web de resoluciones anticipadas (enlazada desde https://www.dian.gov.co/aduanas/aspectecmercancias/Paginas/SisResoAnticipada.aspx) que el usuario puede abrir manualmente.

## Requisitos no tributarios

- `regimen_comercio`: libre importación, licencia previa o prohibida importación.
- `documentos_soporte`: registros, permisos y vistos buenos (INVIMA para alimentos, medicamentos y cosméticos; ICA para productos agropecuarios; otros según producto), con su carácter (previo / obligatorio / opcional). "Opcional" en MUISCA suele significar que depende de la mercancía concreta dentro de la subpartida, no que se pueda omitir. El skill no puede resolverlo: dígale al usuario que lo confirme con su agencia de aduanas o con la entidad (p. ej. INVIMA para materias primas alimentarias y envases en contacto con alimentos).
- `restricciones`: prohibiciones o condiciones por país u otro criterio.
- `descripciones_minimas`: los datos que la declaración de importación debe traer para esa subpartida. Sirven también como lista de lo que hay que pedirle al proveedor.

## Si necesita ir a la fuente manualmente

Portal: https://muisca.dian.gov.co/WebArancel/DefMenuConsultas.faces → "General" → digitar la subpartida → cada medida abre con su botón en la columna Importaciones.
