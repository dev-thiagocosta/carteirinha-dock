# Carteirinha Dock v3

Dock translúcido escuro, no visual de referência: pílula flutuante embaixo,
cantos arredondados, painel que expande com animação. Detecta o print da
carteirinha por evento da área de transferência, mostra notificação, lê os
dados com OCR local e deixa a mensagem pronta para colar no WhatsApp.
Nada sai do computador.

## Instalar
1. Extraia o zip.
2. Dê dois cliques em **INSTALAR.bat**.
3. O instalador cuida de dependências, Tesseract, OCR em português,
   atalho na Área de Trabalho e abertura junto com o Windows. No final,
   o dock já abre.

## Usar
1. Recorte a carteirinha com **Win+Shift+S**.
2. O dock detecta, notifica e abre o painel preenchido.
3. Confira nome, seguradora, veículo e placa. Se estiver completo, a
   mensagem já está copiada: **Ctrl+V** no WhatsApp.
4. Arraste pelo topo para mover; redimensione pela alça do canto inferior
   direito; **Recolher** volta para a pílula.

## Tarefa ATLAS
No painel há os campos **Venc. 1ª parcela** e **Forma pgto.** (preenchidos
automaticamente se aparecerem no print; na carteirinha normalmente não
aparecem, então você digita/seleciona). O dock monta:

- Título: `ACOMP. 1ª PAGAMENTO - VENC. (dd/mm/aaaa)` — botão **Copiar título ATLAS**
- Comentário: forma de pagamento em maiúsculas, quebra de linha,
  `APÓLICE/CARTEIRINHA ENVIADOS AO CLIENTE` — botão **Copiar comentário ATLAS**
- Data limite sugerida: vencimento + 3 dias

Botão **Ler print** e atalho **Ctrl+Shift+M** são a leitura manual.
Print que não parece carteirinha (sem seguradora nem placa) gera só a
notificação, sem abrir o painel.

## Personalizar
- Texto da mensagem: `config.json` na pasta instalada
  (`%LOCALAPPDATA%\CarteirinhaDock`), ou via API (`PUT /config`).
  Variáveis: `{saudacao}`, `{nome}`, `{seguradora}`, `{veiculo}`, `{placa}`.
- API local e atualização: ver `API.md`.

## Limites honestos
- OCR local erra às vezes em carteirinha pequena/pixelada. Confira sempre.
- A translucidez é do próprio dock (sem desfoque do fundo como no macOS);
  o visual segue a referência dentro do que o Windows permite sem hacks.
