# Torre de Controle

[![CI](https://github.com/leopxz/torre-de-controle/actions/workflows/ci.yml/badge.svg)](https://github.com/leopxz/torre-de-controle/actions/workflows/ci.yml)

Plataforma para registrar, monitorar e auditar automações de qualquer origem:
scripts Python, fluxos n8n, Power Automate e bots de RPA (UiPath, Automation Anywhere).

## O problema

Em muitas empresas, as automações vivem espalhadas: scripts no Agendador de Tarefas de
várias máquinas virtuais, fluxos em ferramentas diferentes, cada um com o próprio log.
Quando uma automação para (uma credencial expira, uma máquina é desligada), ninguém fica
sabendo até alguém reclamar.

A Torre de Controle centraliza isso: cada automação avisa quando começa, termina ou falha,
e as pessoas responsáveis passam a ter um único lugar para acompanhar tudo.

## O que ela faz hoje

- **Cadastro de automações**, com validação e nome único.
- **Registro de execuções** com uma máquina de estados: `running → succeeded` ou `running → failed`.
- **Login de pessoas** com JWT e senhas guardadas em hash Argon2.
- **API keys para robôs**, uma por automação, guardadas só como hash SHA-256.
- **Autorização por escopo**: a chave de uma automação não consegue agir sobre outra (403).

## Arquitetura

```mermaid
flowchart LR
    P["Pessoa<br/>(login JWT)"] -->|cadastra automações<br/>e gera chaves| API
    R["Robô<br/>(X-API-Key)"] -->|registra execuções| API
    subgraph API["API FastAPI"]
        direction TB
        Router --> Service --> Repository
    end
    Repository --> DB[("PostgreSQL")]
```

O código é dividido em camadas, e cada uma só conhece a de baixo:

| Camada | Responsabilidade |
| --- | --- |
| `api/` | HTTP: rotas, autenticação, tradução de erros para status |
| `services/` | Regras de negócio, testadas sem banco |
| `repositories/` | Acesso a dados, definido por contratos (`Protocol`) |

## Stack

| Área | Tecnologia |
| --- | --- |
| API | Python 3.14, FastAPI, Pydantic v2 |
| Banco | PostgreSQL 17, SQLAlchemy 2.0, Alembic |
| Segurança | JWT (PyJWT), Argon2 (pwdlib), API keys com SHA-256 |
| Qualidade | pytest (77 testes), mypy (strict), ruff |
| Infra | Docker Compose, GitHub Actions |

## Como rodar

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e Docker.

```bash
cp .env.example .env            # preencha o JWT_SECRET_KEY (instruções no arquivo)
docker compose up -d            # sobe o PostgreSQL
uv sync                         # instala as dependências
uv run alembic upgrade head     # cria as tabelas
uv run python -m torre.cli create-user
uv run fastapi dev src/torre/main.py
```

A documentação interativa fica em `http://127.0.0.1:8000/docs`.

## Como um robô usa a Torre

Uma pessoa logada gera a chave da automação. O robô a usa em cada execução:

```python
import httpx

TORRE = "http://127.0.0.1:8000"
HEADERS = {"X-API-Key": "torre_..."}  # em produção, lida de uma variável de ambiente
AUTOMATION_ID = 1

run = httpx.post(f"{TORRE}/automations/{AUTOMATION_ID}/runs", headers=HEADERS).json()
try:
    ...  # o trabalho de verdade da automação
    httpx.post(f"{TORRE}/runs/{run['id']}/finish", headers=HEADERS)
except Exception as erro:
    httpx.post(f"{TORRE}/runs/{run['id']}/fail", headers=HEADERS,
               json={"error_message": str(erro)})
    raise
```

## Decisões de arquitetura

| Decisão | Motivo |
| --- | --- |
| Rotas de ação (`/finish`, `/fail`) em vez de `PATCH` no status | Só as transições válidas existem. Uma execução que falhou não volta a "rodando" |
| Erros de domínio separados de HTTP | O service levanta `AutomationNotFoundError`; um único handler traduz para 404 |
| Repositórios definidos por `Protocol` | Os services são testados com fakes em memória, e trocar de banco não muda a regra de negócio |
| SHA-256 para API keys, Argon2 para senhas | A chave tem 256 bits aleatórios e precisa ser buscada pelo hash; a senha é escolhida por pessoas e precisa de um hash lento |
| Revogação de chave idempotente | Repetir a mesma ordem não dá erro e não altera a data original |
| Testes num banco PostgreSQL real, isolado | Mesmo comportamento da produção; o CI sobe o próprio banco e confere as migrations |

## Próximos passos

- [ ] Fila de processamento, reprocessamento e idempotência
- [ ] Alerta de automação que parou de dar sinal de vida (heartbeat)
- [ ] Métricas, logs estruturados e painel no Grafana
- [ ] Deploy contínuo em nuvem
- [ ] Agente de IA para triagem de falhas

## Autor

**Leonardo Paixão**: [LinkedIn](https://www.linkedin.com/in/leonardo-paix%C3%A3o-4b9582133/) · [Portfólio](https://leonardopaixao.online/)

Licença MIT.
