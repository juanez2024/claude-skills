# synta-n8n — skill de Claude Code para construir flujos de n8n

Réplica local del producto [Synta](https://synta.io) como skill de Claude Code. Construye, edita, valida, deployea, testea y auto-repara workflows de n8n contra tu instance, con paridad funcional 17/17 y 4 features únicos (cost report, file-map sync, bulk executions, secret-blocking).

- **23 Python scripts** (validate, deploy, diff, autofix, search, cost, self-heal, etc.)
- **19 diff ops** para edición parcial (Synta tiene 17)
- **0 tokens** en validación, deploy, autofix, search — solo el LLM razona en planning y fixing
- **Integra** con el MCP comunitario [`n8n-mcp`](https://github.com/czlonkowski/n8n-mcp) para el catálogo de nodos

## Requisitos

- macOS o Linux
- Claude Code (`claude --version` debería funcionar)
- Python 3.10+ con `pip`
- Una instance de n8n (self-hosted o cloud) con API key
- Nodejs/npx (para el MCP `n8n-mcp`)

## Instalación (5 minutos)

### 1. Copiar el skill a tu `~/.claude/skills/`

```bash
# Desde este repo:
cp -r synta-n8n ~/.claude/skills/

# O clonar directo:
# git clone <repo-url> ~/.claude/skills/synta-n8n
```

### 2. Instalar dependencias Python

```bash
python3 -m pip install --user requests jsonschema
```

### 3. Registrar el MCP `n8n-mcp` en Claude Code

```bash
claude mcp add n8n-mcp --scope user \
  -e MCP_MODE=stdio -e LOG_LEVEL=error -e DISABLE_CONSOLE_OUTPUT=true \
  -- npx -y n8n-mcp
```

Verificá que quede `✓ Connected`:
```bash
claude mcp list | grep n8n-mcp
```

### 4. Configurar credenciales

```bash
cd ~/.claude/skills/synta-n8n
cp config.example.env config.env
chmod 600 config.env
```

Editá `config.env`:
```
N8N_URL=https://tu-instance.com
N8N_API_KEY=<tu-api-key>
```

**Crear la API key** en n8n: Settings → n8n API → Create an API Key. Guardala en `config.env` y no la commitees.

### 5. Verificar que todo funciona

```bash
bash ~/.claude/skills/synta-n8n/install.sh
```

Debería mostrar:
```
==> python deps OK
==> config.env OK (N8N_URL=https://tu-instance.com)
==> n8n-mcp registered in Claude Code
==> testing n8n API connection
    connection OK
==> done. Skill is ready.
```

## Uso

Una vez instalado, **el skill se activa solo** en cualquier sesión de Claude Code cuando mencionás:
- "n8n", "workflow", "flow n8n"
- Cualquier JSON bajo `~/Documents/Antigravity/N8N/` (ajustable)
- Nombres de workflows conocidos

Ejemplos:
- *"Creame un n8n que reciba webhooks de Stripe y me mande WhatsApp"*
- *"Arreglame el max_tokens en Gastos M&M"*
- *"Hay drift entre mis flows locales y los de producción?"*
- *"Cuánto cuesta por ejecución el flow de Facturas OCR?"*

También podés correr los scripts directo:
```bash
cd ~/.claude/skills/synta-n8n/scripts
python3 list_workflows.py
python3 cost_report.py --id <workflow-id> --executions 20
python3 workflow_file_map.py --sync-status
python3 autofix_workflow.py --id <workflow-id>        # dry-run
python3 autofix_workflow.py --id <workflow-id> --apply
```

## Lo que vas a encontrar

```
synta-n8n/
├── SKILL.md                    # entry point — lo que Claude lee primero
├── install.sh                  # setup idempotente
├── config.example.env          # template para config.env
├── references/                 # docs que se cargan on-demand
│   ├── workflow-lifecycle.md
│   ├── ai-efficiency-patterns.md
│   ├── antigravity-conventions.md
│   ├── mcp-tools.md
│   ├── partial-update-ops.md
│   ├── common-patterns.md
│   └── self-healing-loop.md
├── scripts/                    # 17 scripts Python
│   ├── n8n_api.py              # cliente REST compartido
│   ├── list_workflows.py
│   ├── validate_workflow.py    # schema + secret grep (0-tok)
│   ├── deploy_workflow.py      # auto-backup en update
│   ├── diff_workflow.py        # 19 ops de partial update
│   ├── test_run.py
│   ├── inspect_execution.py
│   ├── self_heal.py            # loop capped en 5 iters
│   ├── restore_backup.py
│   ├── autofix_workflow.py     # fixes determinísticos
│   ├── search_workflow.py      # AST search adentro del flow
│   ├── delete_workflow.py
│   ├── pindata.py
│   ├── manage_credentials.py
│   ├── cost_report.py          # USD/run estimator
│   ├── workflow_file_map.py    # sync remote↔local
│   └── bulk_executions.py      # analyze/stats/retry
└── assets/
    └── secret-patterns.txt     # regex de secretos a bloquear
```

## Hard rules (el skill las enforcea)

1. **Nunca deploy sin validate local pasando** — `deploy_workflow.py` aborta si hay errores.
2. **Nunca secrets en workflow JSON** — `assets/secret-patterns.txt` bloquea deploy si detecta `sk-ant-`, `sk-`, `Bearer ...`, tokens AWS, PEM keys.
3. **Siempre backup antes de PATCH** — si el write del `.bak` falla, el update se aborta.
4. **Pindata en test durante dev** — no quemes API calls reales hasta el test final.
5. **Self-heal capped a 5 iteraciones** — después escala con diagnóstico completo.

## Paridad con Synta

| | Synta | synta-n8n |
|---|---|---|
| Tools totales | 23 | 24 (17 Python + 7 MCP) |
| Diff ops | 17 | 19 |
| Autofix determinístico | sí | sí, 8 reglas |
| Self-heal | sí | sí, capped |
| Secret blocking | no | **sí** |
| Cost estimation | no | **sí** |
| Local ↔ remote sync | no | **sí** |
| Costo | $34/mes | $0 |

## Seguridad

- `config.env` **nunca** se committea al repo.
- Permisos 600 — solo tu usuario puede leerla.
- El validator pre-deploy grepea regex de secretos contra el JSON completo y aborta si encuentra match.
- Todos los deploys hacen backup automático; rollback con `restore_backup.py --id <wf-id>`.

## Soporte / preguntas

Pregúntale al autor del skill (Juan) o abrí un ticket.

## Licencia

Uso interno Antigravity. No redistribuir fuera del equipo sin aprobación.
