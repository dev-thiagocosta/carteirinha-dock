# API local do Carteirinha Dock

O dock escuta em `http://127.0.0.1:8765` — somente no próprio computador,
nada fica exposto para a rede. Rotas de leitura são abertas localmente;
rotas que alteram algo exigem o cabeçalho `X-API-Key` com o conteúdo de
`api-token.txt` (gerado na primeira abertura, na pasta do programa).

## Rotas

| Método | Rota | O que faz |
|---|---|---|
| GET | `/health` | `{"ok": true, "versao": "3.0.0"}` |
| GET | `/status` | expandido/processando, texto de status, últimos campos extraídos, último evento |
| GET | `/eventos` | histórico da sessão: print detectado, carteirinha pronta/parcial, erros, atualizações |
| POST | `/comando` | `{"acao": "expandir" \| "recolher" \| "ler" \| "copiar"}` |
| PUT | `/config` | `{"template": "..."}` altera o texto da mensagem na hora |
| POST | `/atualizacao/verificar` | consulta o manifesto de atualização e baixa pacote novo, se houver |

## Exemplos (PowerShell)

```powershell
Invoke-RestMethod http://127.0.0.1:8765/status
Invoke-RestMethod http://127.0.0.1:8765/eventos

$chave = Get-Content "$env:LOCALAPPDATA\CarteirinhaDock\api-token.txt"
Invoke-RestMethod -Method Post http://127.0.0.1:8765/comando `
  -Headers @{ "X-API-Key" = $chave } -ContentType "application/json" `
  -Body '{"acao":"expandir"}'
```

## Atualização (detectar mudança e alterar)

O dock sabe verificar um **manifesto de atualização**: um JSON hospedado
num endereço fixo, apontado por `update_url` no `config.json`:

```json
{
  "versao": "3.1.0",
  "zip_url": "https://.../carteirinha-dock-3.1.0.zip",
  "notas": "O que mudou"
}
```

Ao chamar `POST /atualizacao/verificar`, se a versão do manifesto for maior,
o pacote é baixado para a pasta `atualizacoes` e o dock avisa. A troca do
código é feita rodando o instalador do pacote novo com o dock fechado —
nunca com o programa aberto, para não corromper a instalação.

Para o Thigs alterar o programa "lá" (no manifesto), basta hospedar esse
JSON + zip num lugar estável (ex.: um repositório GitHub seu) e colocar a
URL em `update_url`. A partir daí, cada versão nova que o Thigs publicar
nesse endereço é detectada pelo dock.
