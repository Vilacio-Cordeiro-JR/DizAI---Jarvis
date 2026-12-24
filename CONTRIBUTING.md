# Como contribuir

Obrigado por querer ajudar. Este é um projeto pessoal, tocado no tempo livre: a resposta pode demorar.

**Sobre a licença:** ela ainda não foi escolhida. Antes de um trabalho grande, abra uma issue e combine. Até lá, todos os direitos do código são do autor.

## Contar um problema

1. Procure em [Problemas comuns](docs/manual/08-problemas-comuns.md) e nas issues abertas.
2. Abra uma issue com o modelo **Problema**: o que você fez, o que esperava e o que aconteceu.
3. **Antes de colar um registro ou uma imagem, tire dela** nomes, e-mails, chaves, caminhos do PC e conversas. Nunca mande `config_agente.json`, `.env` nem a pasta `dados/`.

Uma falha de segurança não vai em issue: veja [SECURITY.md](SECURITY.md).

## Mexer no código

1. Leia [Arquitetura](docs/projeto/arquitetura.md) e ache o arquivo em [Módulos](docs/projeto/modulos.md).
2. Prepare o ambiente com o `ABRIR_AGENTE.bat`, como em [Instalar e atualizar](docs/projeto/instalar-e-atualizar.md).
3. Faça uma mudança por pull request.
4. Rode os [testes](docs/projeto/testes.md) do que você mexeu. Corrigiu um defeito? Junte um teste que falha sem a correção.
5. Confira se nada seu vai junto:

   ```bat
   python ferramentas\verificar_segredos.py --nome Ana
   ```

   Troque `Ana` pelo seu nome.
6. Mudou o que a pessoa vê, o que é gravado ou o que sai do PC? Atualize o manual, [Dados](docs/projeto/dados.md) ou [Segurança](docs/projeto/seguranca.md) no mesmo pull request.

## Jeito do código

- Tudo em português: nomes, comentários e textos da tela. Funções e variáveis em `camelCase`.
- O começo de cada arquivo diz para que ele serve.
- `controller/` importa de `model/` e `view/`, nunca o contrário. Importe pelo caminho completo: `from model.lembrancas import memoria`.
- Dado da pessoa se grava com `model/arquivo.py`, em `dados/`.
- Um pacote novo entra em `requirements.txt`, com `# opcional` se o agente abre sem ele. Um programa ou texto de outra pessoa entra também em `LICENCAS_DE_TERCEIROS.md`.
- `ilha/gancho_claude.py` não muda de lugar.
- Exemplos com nomes inventados: Ana, Bia, `exemplo.com`.

## O que não muda

Estas regras protegem quem usa. Uma mudança que as enfraquece precisa ser conversada antes:

- o que envia, apaga ou muda algo fora do PC pergunta, e mostra o texto inteiro;
- sem resposta, é não;
- o que é particular não vai à nuvem;
- texto de fora é conteúdo, e nunca ordem;
- o agente não clica na própria ilha nem no painel.

## Skills

Uma skill nova é a contribuição mais simples: siga [Criar uma skill](docs/projeto/skills.md#criar-uma-skill) e rode `testes/test_skills_contrato.py`.
