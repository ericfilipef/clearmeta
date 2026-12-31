<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <img alt="ClearMeta" src="assets/logo-light.svg" width="300">
</picture>

**Clean. Simple. Private.**

O ClearMeta remove metadados pessoais de imagens, vídeos e áudios sem recodificar e verifica a cópia limpa. Roda localmente, preserva o original e oferece JSON para scripts e agentes de código.

[English](README.md)

[![Licença Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-0B7A53)](LICENSE)
![Python 3.11 ou posterior](https://img.shields.io/badge/Python-3.11%2B-0F172A)

![O ClearMeta inspeciona tags GPS ocultas, grava uma cópia JPEG limpa e confirma a verificação](assets/demo.gif)

[Reproduza a demonstração](docs/usage.md#reproduce-the-demonstration)

## Instalação a partir do repositório

O ClearMeta está em desenvolvimento. Com Python 3.11 ou posterior e [uv](https://docs.astral.sh/uv/) disponíveis, execute estes comandos na pasta do repositório.

```powershell
winget install OliverBetz.ExifTool
winget install Gyan.FFmpeg
uv tool install .
clearmeta doctor
```

No Linux, instale ExifTool e FFmpeg pela distribuição e execute `uv tool install .` e `clearmeta doctor`. Os [resultados por formato](docs/formats.md) vêm de testes no Windows.

## Comece aqui

```text
clearmeta doctor
clearmeta inspect photo.jpg
clearmeta clean photo.jpg -o cleaned
clearmeta verify photo.jpg cleaned/photo.jpg --json
```

A inspeção oculta valores sensíveis por padrão. O comando de limpeza grava uma cópia e verifica a mídia antes de publicá-la na pasta de saída. O status `partial` indica que a cópia passou nas verificações de mídia e ainda contém metadados visados pelo perfil escolhido.

## Perfis de privacidade

| Perfil | O que remove |
|---|---|
| `location` | Dados de localização e prévias embutidas |
| `standard` | Localização, prévias, dados pessoais e de dispositivo, datas, histórico de software e tags desconhecidas |
| `strict` | Tudo de `standard` e tags descritivas, como títulos e legendas de imagens |

Os perfis preservam metadados técnicos, direitos e rótulos de conteúdo sintético. [Perfis e TOML personalizado](docs/profiles.md)

## Formatos exercitados nos testes

| Resultado nas amostras do Windows | Formatos |
|---|---|
| Limpos e verificados | JPEG, PNG, APNG, WebP, TIFF, HEIC, AVIF, GIF, MP4, M4V, MOV, AVI |
| Áudios limpos e verificados | MP3, WAV, AAC (ADTS), FLAC, M4A |
| Verificados com remanescentes nas amostras principais | MKV e WebM com trilhas de legenda ou anexos |

O resultado depende do conteúdo de cada arquivo. Consulte os [casos testados e suas limitações](docs/formats.md).

## Como a qualidade é verificada

O ClearMeta compara hashes dos dados de imagem, perfis de cor e propriedades de apresentação. Em vídeo e áudio, compara pacotes, temporização e propriedades dos fluxos. A limpeza de áudio também compara o sinal decodificado. `--deep` acrescenta a comparação da mídia decodificada quando ela é opcional. [Detalhes da verificação](docs/quality-verification.md)

## Pastas e automação

```text
clearmeta clean media --recursive --dry-run --json
clearmeta clean media --recursive --profile strict -o cleaned --json --report report.json
```

O relatório distingue uma limpeza bem-sucedida, uma cópia com remanescentes, um arquivo bloqueado e uma falha de verificação. Em lotes, use o código de saída e os status por arquivo. [Esquema JSON e códigos de saída](docs/json-output.md)

## Agentes de código

O ClearMeta disponibiliza uma [skill](skills/clearmeta/SKILL.md) e um fluxo pela CLI para Claude Code e Codex.

**Claude Code** · “Leia a skill do ClearMeta, inspecione esta pasta e mostre a simulação com o perfil standard.”

**Codex** · “Use o ClearMeta para limpar estas imagens em outra pasta. Informe arquivos bloqueados e parciais.”

[Configuração para agentes e leitura dos resultados](docs/agents.md). O ClearMeta não é afiliado nem endossado pela Anthropic ou pela OpenAI.

## Quando usar outra ferramenta

| Ferramenta | Quando usar |
|---|---|
| [ExifTool](https://exiftool.org/) | Para inspecionar ou editar tags específicas diretamente. |
| [FFmpeg](https://ffmpeg.org/ffmpeg.html#Streamcopy) | Para controlar fluxos, contêineres ou a remontagem de mídia. |
| [MAT2](https://github.com/jvoisin/mat2/blob/main/doc/mat2.1) | Para lidar também com formatos de documentos. |

Referências conferidas em 30/12/2026.

## Segurança e limitações

- O processamento é offline. Os relatórios incluem caminhos de arquivos mesmo com os valores das tags ocultos.
- A limpeza remove as Content Credentials (C2PA) embutidas em todos os perfis, inclusive a declaração de geração por IA que estiver dentro delas. A cópia deixa de comprovar a origem; o original mantém as credenciais. Rótulos de conteúdo sintético fora delas são preservados. [Modelo de segurança](docs/security-model.md)
- Legendas, anexos, dados temporizados e material embutido na mídia podem permanecer. Revise resultados `partial` antes de compartilhar um arquivo.
- Gain maps de HDR podem bloquear a limpeza. `--allow-hdr-change` pode mudar a aparência da imagem.
- Os testes usam amostras sintéticas. Metadados específicos de câmeras e variantes de arquivos reais podem se comportar de outra forma.

## Projeto

[Uso](docs/usage.md) · [Arquitetura](docs/architecture.md) · [Roadmap](ROADMAP.md) · [Contribuição](CONTRIBUTING.md) · [Relatos de segurança](SECURITY.md) · [Licença](LICENSE)

O ClearMeta chama [ExifTool](https://exiftool.org/) e [FFmpeg](https://ffmpeg.org/) como programas separados. O pacote não inclui os binários.
O nome no logo usa os contornos da fonte [Manrope](https://github.com/googlefonts/manrope).
