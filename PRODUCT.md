# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Desenvolvedores que já trabalham no terminal e querem ler documentação ou tirar uma dúvida sem trocar de janela.

## Product Purpose

O glance é um navegador de texto para o terminal que entende perguntas. Ele mostra páginas web como texto limpo e responde perguntas usando o Claude. Dá certo quando a pessoa lê ou resolve a dúvida e volta ao trabalho sem sair do terminal.

## Positioning

Ler e perguntar no mesmo lugar, com as mesmas teclas. A leitura e as perguntas têm o mesmo peso: nenhuma é complemento da outra.

## Operating Context

- Roda em tela cheia no terminal. O app é feito em Python com Textual. O valor `web` em Platform é a opção mais próxima do schema: a interface do produto não é HTML.
- Abre direto da linha de comando: `glance site.com`, `glance "? pergunta"`, `glance termos de busca`.
- Depende de duas ferramentas externas: `claude` para perguntas e `ddgr` para buscas no DuckDuckGo.

## Capabilities and Constraints

- Lê páginas com sumário lateral, imagens desenhadas no terminal e links seguidos por letras.
- Tem dois tipos de pergunta: `?` responde rápido e `??` pesquisa a fundo.
- Não executa JavaScript nem guarda cookies entre páginas. Para sites que exigem JavaScript, a tecla `J` abre a página via r.jina.ai, e a URL passa por esse serviço.
- Toda ação precisa ter uma tecla. O mouse nunca é obrigatório.
- Em aberto: o idioma da interface. Hoje os textos do app estão em português e a descrição do repositório no GitHub está em inglês. Manter o português não foi confirmado como compromisso.

## Brand Commitments

- Nome: glance, em minúsculas.
- Personalidade: curiosa e simpática. O mascote aparece bastante e o texto é leve, sem atrapalhar a leitura.
- Mascote: um rosto de olhos curiosos que reage ao estado do app, definido em `src/glance/face.py`. Os olhos são a base da marca e do logo.
- Logo oficial: uma janela de navegador inclinada, com olhos grandes que espiam na direção do nome em pixel. Aprovado em 26/12/2026, em `assets/logo/`. Usar `icon-small.svg` em 16 e 32 px; as versões `-light` e `-dark` são para fundo claro e escuro.

## Evidence on Hand

- O app funcionando, versão 0.1.0, em `src/glance/`.
- Não há README, capturas de tela, depoimentos, métricas de uso nem benchmarks. Não inventar nenhum deles.

## Product Principles

1. Manter a pessoa no terminal, do início ao fim da tarefa.
2. Tratar leitura e perguntas como partes iguais do mesmo fluxo.
3. Entregar só o conteúdo: sem JavaScript, cookies ou banners.
4. Fazer tudo funcionar pelo teclado.
5. Ter simpatia sem competir com o texto que a pessoa está lendo.
