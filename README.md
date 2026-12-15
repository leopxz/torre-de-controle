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
- **Dois tipos de acesso**: administrador (cadastra, edita, gera e revoga chaves) e somente
  leitura (vê o painel e consulta a API; qualquer alteração recebe 403).
- **API keys para robôs**, uma por automação, guardadas só como hash SHA-256.
- **Autorização por escopo**: a chave de uma automação não consegue agir sobre outra (403).
- **Painel web** (FastAPI + Jinja2 + HTMX): indicadores do dia, horas economizadas, saúde de
  cada automação, execuções recentes, edição e gestão de chaves.
- **Vigia de saúde**: a cada 60 s confere quem está **atrasado** (não deu sinal no intervalo
  esperado) ou **falhando**, abre e encerra incidentes e manda **um e-mail-resumo por rodada**.
- **Janela de operação**: dias e horários em que cada robô deve rodar. O intervalo só conta o
  tempo dentro da janela: um robô de segunda a sexta não vira alarme falso no fim de semana, e
  um monitor que roda das 07h à meia-noite não vira alarme falso de madrugada.
- **Cliente para os robôs** (`clients/torre_client.py`): só biblioteca padrão, nunca derruba o
  robô e nunca envia dados de clientes, só o tipo do erro e o local.
- **Em produção** numa máquina Windows, como serviços sempre ligados, com backup diário
  ([como implantar](docs/implantacao-windows.md)).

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
| Painel | Jinja2, HTMX, CSS próprio |
| Qualidade | pytest (258 testes), mypy (strict), ruff |
| Infra | GitHub Actions; produção em Windows Server com WinSW |

## Como rodar

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e um PostgreSQL 17 (instalado na máquina
ou pelo Docker, com o `compose.yaml` do projeto).

```bash
cp .env.example .env            # preencha o DATABASE_URL e o JWT_SECRET_KEY (instruções no arquivo)
docker compose up -d            # opcional: sobe o PostgreSQL no Docker
uv sync                         # instala as dependências
uv run alembic upgrade head     # cria as tabelas
uv run python -m torre.cli create-user
uv run fastapi dev src/torre/main.py
```

A documentação interativa fica em `http://127.0.0.1:8000/docs`, e o painel em
`http://127.0.0.1:8000/painel`. O vigia roda à parte: `uv run python -m torre.vigia`.

## Como um robô usa a Torre

Uma pessoa logada gera a chave da automação no painel. O robô copia o
`clients/torre_client.py` para a pasta dele e envolve o trabalho:

```python
from torre_client import TorreRun  # lê TORRE_API_KEY e TORRE_URL das variáveis de ambiente

with TorreRun(automation_id=3) as execucao:
    execucao.etapa = "consultando a fonte de dados"
    fazer_o_trabalho()
```

Se o bloco termina normalmente, a execução vira **sucesso**; se levanta uma exceção, vira
**falha** com o tipo do erro, o arquivo, a linha e a etapa (sem a mensagem, que pode conter
dados de clientes). Se a Torre estiver fora do ar, o robô segue trabalhando.

## Decisões de arquitetura

| Decisão | Motivo |
| --- | --- |
| Rotas de ação (`/finish`, `/fail`) em vez de `PATCH` no status | Só as transições válidas existem. Uma execução que falhou não volta a "rodando" |
| Erros de domínio separados de HTTP | O service levanta `AutomationNotFoundError`; um único handler traduz para 404 |
| Repositórios definidos por `Protocol` | Os services são testados com fakes em memória, e trocar de banco não muda a regra de negócio |
| SHA-256 para API keys, Argon2 para senhas | A chave tem 256 bits aleatórios e precisa ser buscada pelo hash; a senha é escolhida por pessoas e precisa de um hash lento |
| Revogação de chave idempotente | Repetir a mesma ordem não dá erro e não altera a data original |
| Testes num banco PostgreSQL real, isolado | Mesmo comportamento da produção; o CI sobe o próprio banco e confere as migrations |
| Um incidente aberto por automação, garantido por índice único parcial | O vigia pode rodar a cada minuto sem mandar o mesmo alerta de novo |
| Um e-mail-resumo por rodada do vigia | Dez robôs parados de madrugada geram um e-mail, não dez |
| O cliente dos robôs só usa a biblioteca padrão | Cabe em qualquer robô Python sem instalar nada, e o monitor nunca derruba o monitorado |

## Próximos passos

- [x] Alerta de automação que parou de dar sinal de vida (heartbeat)
- [ ] Janela de funcionamento (ex.: segunda a sábado, das 7h às 23h59) para robôs contínuos
- [ ] Acesso pela rede com HTTPS e proteção CSRF no painel
- [ ] Fila de processamento, reprocessamento e idempotência
- [ ] Métricas, logs estruturados e painel no Grafana
- [ ] Deploy contínuo em nuvem
- [ ] Agente de IA para triagem de falhas

## Autor

**Leonardo Paixão**: [LinkedIn](https://www.linkedin.com/in/leonardo-paix%C3%A3o-4b9582133/) · [Portfólio](https://leonardopaixao.online/)

Licença MIT.
