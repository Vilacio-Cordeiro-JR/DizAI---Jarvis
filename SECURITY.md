# Segurança

O modelo de ameaça, o que sai do PC, onde fica cada segredo e os limites conhecidos estão em [docs/projeto/seguranca.md](docs/projeto/seguranca.md). Leia antes: o que está em **Limites conhecidos** já se sabe.

## Avisar de uma falha

**Não abra uma issue pública.** Use a aba **Security** deste repositório e o botão **Report a vulnerability**. Se ele não aparecer, abra uma issue só com "quero avisar de uma falha de segurança", sem nenhum detalhe, e espere o contato.

Conte:

- o que alguém consegue fazer com a falha;
- os passos para repetir, com dados inventados;
- a versão, ou o commit;
- o Windows e o Python que você usa.

Não mande chaves, senhas, `config_agente.json`, `.env` nem a pasta `dados/`.

É um projeto pessoal, sem prazo garantido de resposta e sem recompensa.

## O que interessa mais

- Agir sem o cartão que devia aparecer, ou mostrar num cartão algo diferente do que será feito.
- Dado particular ou segredo indo para a nuvem ou para o repositório.
- Uma pessoa do servidor chegando à memória, às contas ou ao controle do PC de outra.
- Uma janela ou um gancho fazendo na ponte local mais do que o papel dele deixa.
- Texto de um site, e-mail ou arquivo que faça o agente obedecer.

## O que já se sabe que não protege

Um programa malicioso que já roda na sua conta do Windows, uma skill importada de quem você não confia e um comando que você aprovou. O porquê está em [O que ele não protege](docs/projeto/seguranca.md#o-que-ele-não-protege).

## Se uma chave sua vazou

1. Apague a chave no site do serviço e crie outra. Tirar o arquivo do repositório não basta: ela continua nos commits antigos.
2. No GitHub, apague o token em **Settings > Developer settings**.
3. No e-mail, apague a senha de app na sua conta.
4. Ponha a chave nova no painel e rode `ferramentas/verificar_segredos.py` antes de publicar de novo.

## Versões

Só a última versão da branch principal recebe correções.
