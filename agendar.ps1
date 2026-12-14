# Agenda o monitor para rodar sozinho no Agendador de Tarefas do Windows.
#   Agendar a cada 3 horas:   .\agendar.ps1
#   Outro intervalo:          .\agendar.ps1 -Horas 6
#   Remover o agendamento:    .\agendar.ps1 -Remover
# Roda sem abrir janela (pythonw) e apenas enquanto voce estiver logado,
# para as notificacoes aparecerem e o Google Drive (G:) estar disponivel.
param(
    [int]$Horas = 3,
    [switch]$Remover
)
$ErrorActionPreference = 'Stop'
$nome = 'Monitor de precos ML'

if ($Remover) {
    Unregister-ScheduledTask -TaskName $nome -Confirm:$false
    Write-Host "Agendamento '$nome' removido."
    return
}

$pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = & py -c "import sys, os; print(os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'))"
if (-not (Test-Path $pythonw)) { throw "pythonw.exe nao encontrado em $pythonw" }

$acao = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$pasta\monitor.py`"" -WorkingDirectory $pasta
$gatilho = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours $Horas)
$opcoes = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho -Settings $opcoes `
    -Description "Verifica precos do Mercado Livre a cada $Horas hora(s). Pasta: $pasta" -Force | Out-Null

Write-Host "Agendado: '$nome' a cada $Horas hora(s), comecando em 1 minuto."
Write-Host "Log das execucoes: $HOME\MonitorPrecosML\monitor.log"
