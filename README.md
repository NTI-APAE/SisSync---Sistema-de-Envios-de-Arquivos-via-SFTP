# Integrador de Exames SISNEO

Aplicacao Python em modo console para monitorar pastas locais de arquivos liberados, evitar duplicidade por SHA-256, registrar estados em SQLite e enviar arquivos para destino remoto. A V1 roda primeiro com transporte `local`, simulando o servidor, e ja deixa o transporte `sftp` preparado para o acesso real.

## Fluxo

```text
Arquivo liberado
    |
Detectado
    |
Aguardar estabilidade
    |
Calcular SHA-256
    |
Ja enviado?
    |-- Sim -> ignorar
    |-- Nao
         |
      Upload .part
         |
      SHA-256 remoto
         |
      Hash igual?
      |-- Nao -> remover .part + registrar erro
      |-- Sim
           |
        renomear para nome final
           |
        registrar SENT
```

## Arquitetura

- `main.py`: carrega configuracao, inicializa banco e executa o loop.
- `app/scanner.py`: varre as pastas configuradas.
- `app/stability_checker.py`: confirma que o arquivo parou de ser gravado.
- `app/hash_service.py`: calcula SHA-256 local.
- `app/database.py`: persiste arquivos, estados, tentativas e erros no SQLite.
- `app/transfer_service.py`: coordena estabilidade, duplicidade, upload `.part`, hash remoto e estado final.
- `app/sftp_client.py`: contem o transporte `LocalTransferClient` para simulacao e `SftpTransferClient` para SFTP real.

## Instalacao no Windows

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy config.example.yaml config.yaml
```

Para testar localmente, mantenha `transport: "local"` no `config.yaml`.

Crie as pastas simuladas:

```powershell
mkdir runtime\source\TSH
mkdir runtime\source\T4
mkdir runtime\source\PKU
mkdir runtime\source\17OH
mkdir runtime\source\IRT
mkdir runtime\source\TOXO
```

Coloque um arquivo em uma das pastas, por exemplo:

```powershell
Set-Content runtime\source\TSH\resultado123.A25 "conteudo de teste"
python main.py --once
```

O arquivo final sera criado em:

```text
runtime/remote/APAE/TSH/RETORNO/resultado123.A25
```

Para rodar continuamente:

```powershell
python main.py
```

Finalize com `Ctrl+C`.

## Configuracao SFTP real

Quando o acesso da Secretaria estiver disponivel:

1. Ajuste `transport: "sftp"`.
2. Configure `server.host`, `server.port`, `server.username` e `server.remote_root`.
3. Use senha por variavel de ambiente, por exemplo `${SISNEO_SFTP_PASSWORD}`.
4. Configure `known_hosts` e mantenha `missing_host_key_policy: "reject"` em producao.

Exemplo de variavel no PowerShell:

```powershell
$env:SISNEO_SFTP_PASSWORD = "senha-real"
```

## Banco e logs

O banco SQLite e criado automaticamente em `data/integrador.db`. Os logs ficam em `logs/integrador.log`.

Estados usados:

```text
DETECTED
WAITING_STABILITY
PENDING
SENDING
SENT
INTEGRITY_ERROR
TRANSFER_ERROR
```

## Testes

```powershell
pytest
```

Os testes cobrem SHA-256, duplicidade, nova versao de arquivo, estabilidade, caminho remoto seguro e comportamento com hashes iguais/diferentes.
