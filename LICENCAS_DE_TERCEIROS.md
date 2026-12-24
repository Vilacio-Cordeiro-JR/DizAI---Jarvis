# Licenças de terceiros

O que o DizAI - Jarvis usa de outras pessoas: o que está dentro deste repositório e o que ele baixa. Conferido em 24/12/2026.

## Código e textos dentro do repositório

| O quê | De quem | Onde | Licença |
|---|---|---|---|
| [freefall](https://github.com/walidboulanouar/freefall): os ganchos de teclado e mouse, adaptados | Freefall contributors | `skills/_comum/controle.py` | [MIT](licencas/freefall.txt) |
| [thinking-orbs](https://github.com/Jakubantalik/thinking-orbs): as animações de pontinhos, passadas de TypeScript para Python | Jakub Antalik | `ilha/orbs.py` | [MIT](licencas/thinking-orbs.txt) |
| [ecc](https://github.com/affaan-m/ecc) 2.2.3: guias de programação, sem alteração, e o catálogo | Affaan Mustafa | `skills/codar/guias/ecc/`, `skills/catalogo_ecc/` | [MIT](licencas/ecc.txt) |

Estes textos de licença são os dos repositórios originais.

## Pacotes do Python

Não estão aqui: o `ABRIR_AGENTE.bat` os baixa do [PyPI](https://pypi.org), pela lista de `requirements.txt`. Cada um chega com a própria licença. A tabela traz o que o PyPI informa.

| Pacote | Licença |
|---|---|
| openai, tzdata, opencv-python, sherpa-onnx, pywebrtc-audio | Apache 2.0 |
| python-dotenv, pypdf | BSD-3-Clause |
| numpy | BSD-3-Clause, com partes em 0BSD, MIT, Zlib e CC0 |
| pyautogui, pyperclip | BSD |
| Pillow | MIT-CMU |
| comtypes, python-docx, openpyxl, sounddevice, miniaudio | MIT |
| pystray | LGPL-3.0 |
| edge-tts | LGPL-3.0, com uma parte em MIT |
| PySide6-Essentials, PySide6-Addons, PySide6-WebEngine | LGPL-3.0, GPL-2.0 ou GPL-3.0, à escolha |
| MouseInfo e PyMsgBox (vêm com o pyautogui) | GPL-3.0 ou mais nova |
| certifi (vem com o edge-tts) | MPL-2.0 |

Quem distribuir um programa pronto (.exe) com estes pacotes dentro precisa cumprir a LGPL e a GPL deles. Este repositório só tem o código do Jarvis.

## Modelos de voz

O Jarvis os baixa do [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/releases) quando a pessoa pede. Não estão aqui.

| Modelo | Para quê | Licença |
|---|---|---|
| [Silero VAD](https://github.com/snakers4/silero-vad) | Notar que alguém fala | MIT, Silero Team |
| [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), da NVIDIA | Passar a fala para texto | CC BY 4.0 (a confirmar na página do modelo) |
| [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34, treinado com o VoxCeleb | Reconhecer a voz da pessoa | CC BY 4.0, a do VoxCeleb |
| Faber, do [Piper](https://huggingface.co/rhasspy/piper-voices) | A voz do agente | A confirmar no MODEL_CARD da voz. Vem com dados do espeak-ng, que é GPL-3.0 |

## Programas e serviços à parte

A pessoa instala ou liga se quiser. Cada um tem os seus termos.

| O quê | Licença ou termos |
|---|---|
| [Ollama](https://github.com/ollama/ollama) | MIT |
| Qwen 3.5 e EmbeddingGemma, baixados pelo Ollama | A confirmar na página de cada modelo. O EmbeddingGemma segue os termos do Gemma, do Google |
| [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) | MPL-2.0 |
| [PresentMon](https://github.com/GameTechDev/PresentMon), da Intel | MIT |
| [Open-Meteo](https://open-meteo.com), previsão do tempo e cidades | Grátis para uso não comercial. Os dados são CC BY 4.0 |
| Vozes do Microsoft Edge | Serviço da Microsoft, sem API pública oficial |

## Marcas

O projeto não tem ligação com a Marvel, a Disney, a Meta, a Microsoft, o Google, a Anthropic, o GitHub nem o Spotify. Os nomes são dos donos.
