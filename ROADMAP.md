# ROADMAP

## Conferir

- [ ] Tabela 3 da NBR 11682:2009 (FS mínimo por nível de segurança): conferir os valores em `talude/entrada.py`
      (`FS_NBR11682`) contra a norma.
- [ ] PLAXIS 2D real: rodar `exemplos\exemplo_talude.json` com a senha do servidor de scripts e conferir
      Gravity loading (talude natural), desativação das faixas escavadas, lineload e a leitura dos nós da face.

## Próximos passos

- [ ] Superfícies não circulares também no cálculo manual (Janbu / Spencer com busca), para conferir a busca
      não circular do Slide.
- [ ] NA na situação inicial do corte (antes de escavar) no PLAXIS e fluxo (Groundwater flow).
- [ ] Sismo (coeficiente sísmico horizontal) e poropressão por r_u.
- [ ] Bermas com larguras diferentes e altura de trecho diferente por camada.
- [ ] Drenos sub-horizontais como alternativa (rebaixamento do NA), ainda sem contenção estrutural.
- [ ] Memória de geometrias específicas escolhidas na tela (como no app da cortina).
