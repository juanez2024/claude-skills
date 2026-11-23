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

## Impuestos que el arancel MUISCA puede no mostrar

Revise si la mercancía cae en alguno; si es así, **verifique tarifa y base en la norma vigente** (búsqueda web: Estatuto Tributario y DIAN) y márquelo en la respuesta como "fuera de la consulta arancelaria".

| Impuesto | A qué mercancías mirar |
|---|---|
| Impuesto a los comestibles ultraprocesados y con alto contenido de azúcares añadidos, sodio o grasas saturadas (Ley 2277 de 2022; Estatuto Tributario arts. 513-6 y siguientes) | Embutidos, snacks, galletería y panadería, confitería, **chocolates y preparaciones con cacao (18.06)**, helados, mermeladas, salsas, cereales, cuando tienen azúcares, sodio o grasas saturadas añadidos por encima de los umbrales. Se causa en la importación y **no es recuperable**: en estos productos puede pesar más que el arancel. Orientación por confirmar: tarifa 20 % desde 2025. La base en importaciones hay que leerla en la norma (hay lecturas con y sin IVA dentro de la base): corra `liquidar.py` con las dos opciones de `--otros-impuestos-base` y muestre el rango. Confirme también si el uso como insumo industrial cambia algo; no lo asuma. |
| Impuesto a las bebidas ultraprocesadas azucaradas (Ley 2277 de 2022) | Bebidas con azúcares añadidos, concentrados, polvos y jarabes para prepararlas. Tarifa por contenido de azúcar. |
| Impuesto nacional al consumo | Vehículos, motos, aeronaves y otros bienes del Estatuto Tributario; bolsas plásticas. |
| Impuesto a los productos plásticos de un solo uso utilizados para envasar, embalar o empacar (Ley 2277 de 2022) | **Envases, empaques y embalajes plásticos de un solo uso** importados para uso propio (tapas, frascos, bolsas, film). Se liquida por gramo de plástico, con tarifa expresada en UVT: para calcularlo se necesita peso unitario, cantidad y la UVT del año. Orientación por confirmar: se declara en una declaración propia del impuesto, no en la declaración de importación; tiene exclusiones y una no causación ligada a certificación de economía circular. Cálculelo aparte y páselo a `liquidar.py` con `--otros-impuestos-valor`. |
| Impuesto al carbono | Combustibles fósiles. |
| Impuestos al consumo departamentales | Licores, vinos, cervezas, cigarrillos. |

## Requisitos no tributarios

- `regimen_comercio`: libre importación, licencia previa o prohibida importación.
- `documentos_soporte`: registros, permisos y vistos buenos (INVIMA para alimentos, medicamentos y cosméticos; ICA para productos agropecuarios; otros según producto), con su carácter (previo / obligatorio / opcional). "Opcional" en MUISCA suele significar que depende de la mercancía concreta dentro de la subpartida, no que se pueda omitir. El skill no puede resolverlo: dígale al usuario que lo confirme con su agencia de aduanas o con la entidad (p. ej. INVIMA para materias primas alimentarias y envases en contacto con alimentos).
- `restricciones`: prohibiciones o condiciones por país u otro criterio.
- `descripciones_minimas`: los datos que la declaración de importación debe traer para esa subpartida. Sirven también como lista de lo que hay que pedirle al proveedor.

## Si necesita ir a la fuente manualmente

Portal: https://muisca.dian.gov.co/WebArancel/DefMenuConsultas.faces → "General" → digitar la subpartida → cada medida abre con su botón en la columna Importaciones.
