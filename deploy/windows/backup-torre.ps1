# Backup diario do banco da Torre de Controle.
# Executado por uma tarefa agendada com a conta LocalService (ver docs/implantacao-windows.md).
# A senha NAO fica aqui: o pg_dump le do arquivo apontado por PGPASSFILE,
# que fica dentro da pasta de backups, acessivel so a administradores e LocalService.
# Sem acentos de proposito: o PowerShell 5.1 le arquivos sem BOM como ANSI.

$PgDump  = "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe"
$Destino = "C:\automacoes\torre-backups"
$ManterDias = 14

$env:PGPASSFILE = Join-Path $Destino ".pgpass"

$Carimbo = Get-Date -Format "yyyy-MM-dd_HHmm"
$Arquivo = Join-Path $Destino "torre_$Carimbo.dump"
$Log     = Join-Path $Destino "backup.log"

function Registrar([string]$Texto) {
    Add-Content -Path $Log -Value "$(Get-Date -Format 's') $Texto"
}

try {
    # --format=custom: arquivo comprimido, restaurado com pg_restore.
    # --no-password: se a senha nao estiver no .pgpass, falha na hora em vez de ficar esperando.
    $Saida = & $PgDump --host=localhost --port=5432 --username=torre_app --dbname=torre `
        --format=custom --no-password --file=$Arquivo 2>&1 | Out-String

    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump terminou com codigo $LASTEXITCODE. $Saida"
    }

    $TamanhoKB = [math]::Round((Get-Item $Arquivo).Length / 1KB, 1)
    Registrar "OK $Arquivo ($TamanhoKB KB)"

    # Retencao: apaga so os dumps da Torre com mais de $ManterDias dias.
    Get-ChildItem -Path $Destino -Filter "torre_*.dump" |
        Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$ManterDias) } |
        ForEach-Object {
            Remove-Item $_.FullName -ErrorAction Stop
            Registrar "Removido (mais de $ManterDias dias): $($_.Name)"
        }
}
catch {
    Registrar "ERRO $($_.Exception.Message)"
    # Um dump pela metade nao serve para restaurar: apaga para nao enganar ninguem.
    if (Test-Path $Arquivo) { Remove-Item $Arquivo -ErrorAction SilentlyContinue }
    exit 1
}
