# Kit do notebook: como mudar e publicar

O dono não é da área técnica e fala por voz, pelo celular. Responda em português simples e curto. A pessoa que usa o notebook só aperta **Atualizações** na central.

Este repositório é público. Nunca escreva aqui nome, senha, rede, endereço nem nada de quem usa o notebook.

## Máquina
Notebook de 2012: i3-3217U (2 núcleos, 1,8 GHz, sem AVX2), Intel HD 4000, 4 GB, HD comum, tela 1366x768, sem bateria (desliga se o cabo soltar). Linux Mint 27 Xfce (base Ubuntu 26.04), X11, Xfce 4.20.

## Regras
- Nada pode ficar rodando à toa nem baixar coisa sozinho. A central abre sob demanda e sai da memória. A única coisa que
  pergunta na internet sozinha é o `kit-conferir.desktop`, dois minutos depois de entrar. Ele só avisa. O `ao-passar.py`
  fica aberto, mas dormindo: só acorda quando o mouse entra na barra.
- Script nunca usa `rm`: o que sai vai para uma pasta de removidos. Todo instalador roda de novo sem estragar e tem `--desfazer`.
- Ajuste em `/etc` só em arquivo próprio (`.d/`), nunca editando arquivo de pacote: a atualização do Mint troca de volta.
- Não mexer em GRUB, fstab nem BIOS. No initramfs, só o `abertura/instalar-abertura.sh`, que o dono liberou: faz o pacote
  novo ao lado, confere e troca de uma vez, e não toca no do Linux anterior. Só pacotes oficiais. Pacote novo entra na lista `falta` do `montar-visual.sh`; numa atualização ele não é instalado sozinho.
- A barra é religada só por `posicao.religar()`. `xfce4-panel -r`, `--quit` e `Terminate(true)` às vezes deixam a pessoa sem barra.
- Cor e posição usam a trava `posicao.uma_por_vez()`.
- Texto na tela: curto, sem palavra técnica.
- A tela de senha (`tela.py`) nunca pode trancar ninguém do lado de fora: qualquer erro dela tem que encerrar o programa,
  e aí o `kit-tela` abre a `lightdm-gtk-greeter`. Não engula erro ali. Ela usa só o que o Mint já traz (ctypes no lugar do
  pacote gir1.2-lightdm-1), para uma atualização não depender de instalar pacote.

## O que não vale tentar (já foi medido)
zram junto com swap no HD, swappiness 10, `min_ttl_ms`, preload, `mitigations=off`, kernel alternativo, pacotes amd64v3, ClamAV ligado, OpenSnitch, lista grande no `/etc/hosts`.

## Onde fica cada coisa
- `central-rapida.py`: janela, cores, fotos. Páginas extras são arquivos ao lado com `NOME`, `DICA` e `pagina(central)`.
- `posicao.py`: único lugar que configura painéis. Painel 1, 3 e 4 = barra; 2 = dock.
- `seguranca.py`, `atualizar.py`, `abertura.py`: páginas extras. `ao-passar.py`: abre a central com o mouse em cima do botão.
- `abertura/`: a foto e a frase que aparecem ao ligar. Só entra se a pessoa pedir na central, com senha. A foto e a frase
  ficam em `~/.local/share/kit-abertura`, só no notebook: nunca ponha as de ninguém aqui.
- `tema.py`: gera em `~/.themes/Kit-...` o tema das janelas. As cores "Programas" e "Pastas" são variantes do Mint-Y.
  Limite conhecido: programa aberto como administrador não enxerga essa pasta e aparece no visual padrão do GTK.
- `tela-de-bloqueio/tela.py`: tela de entrada e de bloqueio. O `gtk.css` e o `lightdm-gtk-greeter.conf` são da de reserva.
- `desempenho/`, `tela-de-bloqueio/`, `seguranca/`, `atualizador/`: partes do sistema. Se um arquivo delas mudar, o notebook pede a senha para terminar.

## Mudança de configuração que já existe
`--atualizar` só acrescenta o que falta e respeita o que a pessoa mudou. Para mudar um valor que já existe, use `kit/migrar.sh`. Ele recebe o número da versão que estava montada e roda antes do `posicao.py --atualizar`:
```bash
#!/bin/bash
[ "$1" -lt 5 ] && xfconf-query -c xfce4-panel -p /plugins/plugin-1/menu-width -s 640
exit 0
```
Ele pode rodar mais de uma vez e também roda em quem pula versões. Mantenha os blocos antigos.

## Publicar
1. Mude em `kit/`. Não mexa no número da versão: o `publicar.py` cuida.
2. Se mexeu na tela de senha, `testes/tela-de-senha.sh` digita nela de verdade (leia o começo do arquivo). Teste também: `sudo testes/laboratorio.sh` monta o sistema de mentira (precisa de debootstrap, uns 10 minutos na primeira vez) e `sudo testes/conferir.sh` instala, atualiza, ataca, corta a luz e volta atrás. `testes/mouse-na-central.sh` confere a central abrindo com o mouse. Se mexeu em `abertura/`, teste numa máquina virtual que liga de verdade, cortando a luz no meio e logo depois da troca. Olhe as fotos em `testes/saida/`.
3. Assine: `python3 publicar.py --chave CAMINHO --novidade "O que ela vai notar"`. A novidade aparece na tela dela: escreva para ela.
   A chave secreta não fica aqui. Peça ao dono; ele sabe onde guardou. Nunca a copie para o repositório.
4. Mostre ao dono o que vai mudar e espere o ok dele antes do `git push`. O push na `main` já vale para o notebook, em até 5 minutos.
5. Diga a ele: "peça para ela abrir a central, Atualizações, Procurar de novo".

Se uma versão sair errada, publique outra com o conserto: número menor ou repetido é recusado. Quem usa também tem "Voltar para a versão de antes".

A chave foi trocada na versão 5 porque a primeira se perdeu; no notebook a troca foi feita à mão, em `/etc/kit-notebook/chave`.
Não troque `kit/chave` sem publicar antes uma versão assinada com a chave velha que leve a nova.
