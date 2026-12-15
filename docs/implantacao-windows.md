# Implantação em Windows Server

Como a Torre de Controle roda **sempre ligada** numa máquina Windows (testado no
Windows Server 2019), na mesma máquina dos robôs que ela monitora.

```mermaid
flowchart LR
    subgraph VM["Máquina Windows"]
        direction LR
        R1["Robô 1<br/>(Agendador de Tarefas)"] -->|torre_client.py| API
        R2["Robô 2"] -->|torre_client.py| API
        API["Serviço torre-api<br/>127.0.0.1:8765"] --> PG[("PostgreSQL 17")]
        V["Serviço torre-vigia<br/>(a cada 60 s)"] --> PG
        B["Tarefa de backup<br/>(diária)"] --> PG
    end
    V -->|alertas| SMTP["Relay SMTP"]
```

| Peça | Como roda | Conta |
| --- | --- | --- |
| API e painel | Serviço do Windows (WinSW), início automático | `LocalService` |
| Vigia (alertas) | Serviço do Windows (WinSW), início automático | `LocalService` |
| Banco | Serviço `postgresql-x64-17`, só em `localhost` | do instalador |
| Backup | Tarefa agendada diária (`pg_dump`, 14 dias de retenção) | `LocalService` |
| Robôs | Tarefas agendadas que já existiam, com o `torre_client.py` | a conta de cada tarefa |

Os caminhos usados abaixo são exemplos (`C:\automacoes\...`). Ajuste para os da sua máquina.
Todos os comandos são do **PowerShell como administrador**, salvo quando indicado.

## Decisões de segurança

- **A API escuta só em `127.0.0.1`.** Não há HTTPS nesta implantação, então o painel só é
  aberto na própria máquina (por isso também `COOKIE_SECURE=false`).
- **Os serviços rodam com `LocalService`**, uma conta sem privilégios de administrador.
- **O `.env` só é legível por Administradores, SYSTEM e LocalService.** Ele tem a senha do
  banco e a `JWT_SECRET_KEY`; numa máquina compartilhada, o padrão herdado deixaria
  qualquer usuário lê-lo.
- **Cada robô tem a sua chave**, numa variável de ambiente com o nome dele
  (`TORRE_API_KEY_<ROBO>`), na conta que roda a tarefa. A chave nunca fica em arquivo,
  muito menos numa pasta publicada por servidor web.
- **O backup fica numa pasta sem herança de permissões**: o dump contém todos os dados.

## 1. Banco de dados

1. Instale o **PostgreSQL 17** (instalador oficial), como serviço `postgresql-x64-17`.
2. Em `postgresql.conf`, deixe `listen_addresses = 'localhost'`.
3. Em `pg_hba.conf`, todas as linhas com `scram-sha-256`. **Nenhuma** linha com `trust`
   (o instalador às vezes deixa as de `replication` com `trust`).
4. Crie o usuário e o banco da aplicação (no `psql` como `postgres`):

   ```sql
   CREATE ROLE torre_app LOGIN PASSWORD '<senha forte, guardada num cofre>';
   CREATE DATABASE torre OWNER torre_app;
   ```

## 2. Código e dependências

```powershell
cd C:\automacoes\dev
git clone https://github.com/leopxz/torre-de-controle.git
cd torre-de-controle
py -3.14 -m pip install --user uv
py -3.14 -m uv sync --no-dev --locked --link-mode copy
```

> **Por que `--link-mode copy`:** por padrão, o `uv` cria *hardlinks* para o cache na pasta
> do usuário que instalou. Um hardlink é o mesmo arquivo nos dois lugares, **com as mesmas
> permissões**, e a conta `LocalService` não consegue lê-lo: o serviço cai com
> `PermissionError: [Errno 13]` ao importar as bibliotecas. Com cópias de verdade, cada
> arquivo herda as permissões da pasta do projeto.

## 3. Configuração (`.env`)

```powershell
Copy-Item .env.example .env
notepad .env
```

Preencha `DATABASE_URL` (porta 5432, usuário `torre_app`), `JWT_SECRET_KEY`,
`COOKIE_SECURE=false`, `PANEL_URL=http://127.0.0.1:8765` e, para alertas por e-mail,
`ALERT_CHANNEL=email` com `SMTP_HOST`, `ALERT_EMAIL_FROM` e `ALERT_EMAIL_TO`.

> Não use acentos nos valores: um `ç` salvo em ANSI quebra a leitura com `UnicodeDecodeError`.

Restrinja o arquivo (só Administradores, SYSTEM e LocalService, esta com leitura):

```powershell
icacls .env /inheritance:r /grant:r "*S-1-5-32-544:F" "*S-1-5-18:F" "*S-1-5-19:R"
```

Depois disso, comandos que leem o `.env` (`alembic`, `torre.cli`, editar no Notepad) só
funcionam num PowerShell **como administrador**.

## 4. Tabelas e primeiro acesso

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m torre.cli create-user
```

O comando pergunta o **tipo de acesso**: `1` (ou Enter) = administrador, que cadastra, edita
e gera chaves; `2` = somente leitura, que só vê o painel e consulta a API. Para trocar depois:
`.\.venv\Scripts\python.exe -m torre.cli set-role`.

Esqueceu a senha? `.\.venv\Scripts\python.exe -m torre.cli reset-password`.

## 5. Serviços do Windows (WinSW)

1. Baixe o **WinSW v2.12.0** (`WinSW-x64.exe`) e crie a pasta `C:\automacoes\torre-servicos`
   com a subpasta `logs`.
2. Copie o executável duas vezes, como `torre-api.exe` e `torre-vigia.exe`, e coloque ao lado
   os arquivos [`deploy/windows/torre-api.xml`](../deploy/windows/torre-api.xml) e
   [`deploy/windows/torre-vigia.xml`](../deploy/windows/torre-vigia.xml).
3. Instale, troque a conta para `LocalService` e dê as permissões:

   ```powershell
   cd C:\automacoes\torre-servicos
   .\torre-api.exe install
   .\torre-vigia.exe install
   foreach ($nome in "torre-api", "torre-vigia") {
       Get-CimInstance Win32_Service -Filter "Name='$nome'" |
           Invoke-CimMethod -MethodName Change -Arguments @{ StartName = "NT AUTHORITY\LocalService"; StartPassword = "" }
   }
   icacls C:\automacoes\dev\torre-de-controle /grant "*S-1-5-19:(OI)(CI)RX"
   icacls C:\automacoes\torre-servicos /grant "*S-1-5-19:(OI)(CI)RX"
   icacls C:\automacoes\torre-servicos\logs /grant "*S-1-5-19:(OI)(CI)M"
   Start-Service torre-api, torre-vigia
   Get-Service torre-* | Select-Object Name, Status, StartType
   ```

   Esperado: os dois `Running` e `Automatic`. O log do vigia
   (`logs\torre-vigia.err.log`) termina com `Vigia iniciado: uma rodada a cada 60 segundos.`

4. **Teste de recuperação.** Derrube a API pelo PID (nunca `Stop-Process -Name python`, que
   derrubaria outros robôs da máquina) e confira se o Windows a religa:

   ```powershell
   Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
     Where-Object CommandLine -like "*torre.main*" |
     Select-Object ProcessId, ParentProcessId, ExecutablePath
   Stop-Process -Id <PID do python.exe que está dentro do .venv> -Force
   Start-Sleep -Seconds 70
   Get-Service torre-api
   ```

   Quando o processo morre, o WinSW encerra o serviço com falha e o próprio Windows o reinicia
   (regras `onfailure` do XML): 10 s, 30 s e 60 s.

## 6. Backup diário

```powershell
New-Item -ItemType Directory C:\automacoes\torre-backups
icacls C:\automacoes\torre-backups /inheritance:r /grant:r "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-19:(OI)(CI)M"
notepad C:\automacoes\torre-backups\.pgpass     # uma linha: localhost:5432:torre:torre_app:<senha>
Copy-Item .\deploy\windows\backup-torre.ps1 C:\automacoes\torre-servicos\

$acao    = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "C:\automacoes\torre-servicos\backup-torre.ps1"'
$gatilho = New-ScheduledTaskTrigger -Daily -At 2:17am
$conta   = New-ScheduledTaskPrincipal -UserId "NT AUTHORITY\LOCALSERVICE" -LogonType ServiceAccount
$config  = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskPath "\Torre\" -TaskName "Torre - Backup diario" -Action $acao -Trigger $gatilho -Principal $conta -Settings $config
```

Teste na hora e confira se o dump pode ser lido (um backup nunca lido não é backup):

```powershell
Start-ScheduledTask -TaskPath "\Torre\" -TaskName "Torre - Backup diario"
Get-Content C:\automacoes\torre-backups\backup.log -Tail 1
$ultimo = Get-ChildItem C:\automacoes\torre-backups -Filter "torre_*.dump" | Sort-Object LastWriteTime | Select-Object -Last 1
& "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe" --list $ultimo.FullName | Select-String "TABLE DATA"
```

O backup fica no mesmo disco do banco: protege contra erro humano e corrupção, não contra a
perda da máquina. Copiar o dump do dia para outro local é o próximo passo natural.

## 7. Atualizar a Torre

Só quando houver código novo na `main`. Antes de uma atualização com migration, rode o backup.

```powershell
Start-ScheduledTask -TaskPath "\Torre\" -TaskName "Torre - Backup diario"
Stop-Service torre-api, torre-vigia
cd C:\automacoes\dev\torre-de-controle
git pull
py -3.14 -m uv sync --no-dev --locked --link-mode copy
.\.venv\Scripts\python.exe -m alembic upgrade head
Start-Service torre-api, torre-vigia
```

## 8. Ligar um robô na Torre

1. **Cadastre** a automação (Swagger em `http://127.0.0.1:8765/docs`, `POST /automations`).
   - `heartbeat_interval_min`: o intervalo **com folga**. Diário: `1500` (25 h). Semanal:
     `10140` (7 dias + 1 h). Nunca o valor exato: o agendador nunca começa no mesmo segundo.
   - **Janela de operação** (horário de Brasília): fora dela, o tempo não conta como atraso.
     O intervalo só corre dentro da janela.
     - `active_days`: os dias em que o robô roda, de `0` (segunda) a `6` (domingo).
       Segunda a sexta: `[0, 1, 2, 3, 4]`. Padrão: todos os dias.
     - `window_start` e `window_end`: o horário. `window_end` nulo = até a meia-noite.
       Padrão: o dia inteiro. A janela não atravessa a meia-noite.
     - Exemplo de um monitor que roda a cada 5 min, de segunda a sábado, das 07h à meia-noite:
       `heartbeat_interval_min: 15`, `active_days: [0, 1, 2, 3, 4, 5]`, `window_start: "07:00"`.
2. **Gere a chave** no painel (página da automação → Chaves) e guarde num cofre.
3. **Grave a chave** na conta que roda a tarefa, sem ela aparecer na tela nem no histórico
   (copie a chave do cofre só quando o comando pedir):

   ```powershell
   Read-Host "Copie a chave no cofre e aperte Enter"
   $chave = (Get-Clipboard | Out-String).Trim()
   # Regra exata: "torre_" + 43 caracteres = 49. Um caractere a mais ou a menos é recusado.
   if ($chave -match '^torre_[A-Za-z0-9_-]{43}$') {
       [Environment]::SetEnvironmentVariable("TORRE_API_KEY_MEUROBO", $chave, "User")
   } else {
       Write-Host "Nao parece uma chave da Torre (tamanho $($chave.Length), o certo e 49)."
   }
   Remove-Variable chave
   Set-Clipboard -Value " "
   [Environment]::SetEnvironmentVariable("TORRE_URL", "http://127.0.0.1:8765", "User")
   ```

4. **Copie** `clients/torre_client.py` para a pasta do robô (só usa a biblioteca padrão).
5. **Envolva a execução** no script do robô:

   ```python
   import os

   try:
       from torre_client import TorreClient, TorreRun
   except ImportError:  # o monitor nunca derruba o monitorado
       TorreClient = TorreRun = None


   def executar_agendado():
       if TorreRun is None:
           main()
           return
       cliente = TorreClient(api_key=os.environ.get("TORRE_API_KEY_MEUROBO"))
       with TorreRun(automation_id=7, client=cliente) as execucao:
           execucao.etapa = "lendo a fonte de dados"
           main()
   ```

   Três regras aprendidas na prática:
   - **Falha precisa virar exceção.** Um script que só registra o erro no log e termina
     normalmente aparece como **sucesso** na Torre (e no Agendador, com código 0).
   - **Não havia o que fazer é sucesso.** Um dia sem dados para enviar não é falha: o robô
     rodou e mostrou que está vivo.
   - **Execuções manuais de teste não devem ser registradas**, senão escondem uma execução
     agendada que não aconteceu.

6. **Teste pela tarefa agendada** (`Start-ScheduledTask`), e não só pelo terminal: é assim que
   se prova que a variável de ambiente chega ao script quando é o Windows que o dispara.

## Problemas conhecidos

| Sintoma | Causa | Solução |
| --- | --- | --- |
| Serviço para logo depois de iniciar; `.err.log` com `PermissionError: [Errno 13]` | Hardlinks do `uv` para o cache do usuário | Apague o `.venv` e rode `uv sync ... --link-mode copy` |
| `[Errno 10048]` ou outro sistema abre no endereço do painel | Porta já usada por outro sistema da máquina | Escolha uma porta livre (`Get-NetTCPConnection -State Listen`) e ajuste o XML e o `PANEL_URL` |
| `UnicodeDecodeError` ao ler o `.env` | Acento salvo em ANSI | Tire os acentos dos valores |
| Log com `Ã©` no lugar de `é` | `Get-Content` do PowerShell 5.1 lê UTF-8 sem BOM como ANSI | `Get-Content arquivo.log -Encoding UTF8` |
| `Read-Host -AsSecureString` grava vazio | Ctrl+V não funciona nesse prompt no Windows Server | Use o método da área de transferência (seção 8) |
| `git pull` com `detected dubious ownership` | Repositório de outro usuário num PowerShell como administrador | `git config --global --add safe.directory C:/automacoes/dev/torre-de-controle` |
| Comandos com `.env` dão `PermissionError` | O `.env` está restrito a administradores | Use um PowerShell como administrador |
